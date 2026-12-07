"""GameSub4Deck —— GTA6 电台/路人/警频中文实时字幕（PeaSyo 串流 HUD）。

后端职责：
  1. 用 venv python 启动 feeder.py（采集默认输出 monitor，转 VASR PCM 帧）；
  2. feeder 的 stdout 直接接 GameSub worker 的 stdin；
  3. worker 在 127.0.0.1:8765 提供 OBS 浏览器 HUD；
  4. 用无边框 Chromium --app 窗口把 HUD 叠在 PeaSyo 全屏画面上。

worker/feeder 都跑在 /home/deck/gamesub/venv 里，插件本身不依赖 numpy/scipy。
"""
import asyncio
import os
import json
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import decky

logger = decky.logger

HOME = "/home/deck"
GS = os.path.join(HOME, "gamesub")
PLUGIN_DIR = os.path.join(HOME, "homebrew", "plugins", "GameSub4Deck")
VENV_PY = os.path.join(GS, "venv", "bin", "python")
GAMESUB_ROOT = os.path.join(GS, "GameSub")
RESOURCES = os.path.join(GAMESUB_ROOT, "resources.json")
FEEDER = os.path.join(PLUGIN_DIR, "feeder.py")
PY = "/usr/bin/python3"  # Decky 的 sys.executable 是 PluginLoader 本体，不能用
INJECT = os.path.join(PLUGIN_DIR, "hud_inject.py")
CORE = os.path.join(PLUGIN_DIR, "run-core.sh")
CDP_PORT = 9223
LOG = os.path.join(GS, "plugin.log")
HUD_PORT = 8765
HUD_URL = f"http://127.0.0.1:{HUD_PORT}"
LANG = os.environ.get("GAMESUB_LANG", "zh-Hans")
DEFAULT_SINK = "alsa_output.pci-0000_04_00.5-platform-nau8821-max.HiFi__Speaker__sink"

MAGIC = 0x52534156
CAPTION_SIZE = 1
CAPTION_POSITION = 1

_state = {
    "worker": None,
    "feeder": None,
    "hud": None,
    "started_at": None,
    "last_error": "",
    "sink": "",
}


def _log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    try:
        logger.info(line)
    except Exception:  # noqa: BLE001
        pass
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def _env():
    env = os.environ.copy()
    env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin:" + env.get("PATH", "")
    env["XDG_RUNTIME_DIR"] = env.get("XDG_RUNTIME_DIR", "/run/user/1000")
    env["DBUS_SESSION_BUS_ADDRESS"] = env.get("DBUS_SESSION_BUS_ADDRESS", "unix:path=/run/user/1000/bus")
    env["DISPLAY"] = env.get("DISPLAY", ":0")
    env["PYTHONPATH"] = os.path.join(GAMESUB_ROOT, "app")
    env["GAMESUB_OBS_PORT"] = str(HUD_PORT)
    # Decky 是 PyInstaller 打包的，必须清掉它注入的 LD_LIBRARY_PATH
    env["LD_LIBRARY_PATH"] = ""
    env.pop("LD_PRELOAD", None)
    return env


def _pactl(*args):
    try:
        return subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _sink_monitor():
    sink = _pactl("get-default-sink") or DEFAULT_SINK
    return sink, sink + ".monitor"


def _alive(key):
    p = _state.get(key)
    return p is not None and p.poll() is None


def _kill(key):
    p = _state.get(key)
    if p is not None and p.poll() is None:
        try:
            os.killpg(os.getpgid(p.pid), signal.SIGTERM)
        except (OSError, ProcessLookupError):
            try:
                p.terminate()
            except OSError:
                pass
    _state[key] = None


def _port_busy(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
            return False
        except OSError:
            return True


def _write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def _kill_orphans():
    """清掉上一轮残留的 worker/feeder/push（它们会占着 8765 或抢 overlay）。"""
    for pat in (f"{VENV_PY} -m gamesub", f"{PLUGIN_DIR}/feeder.py",
                f"{PLUGIN_DIR}/hud_inject.py", f"{PLUGIN_DIR}/event_tap.py"):
        try:
            subprocess.run(["pkill", "-f", pat], capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
    deadline = time.time() + 6
    while time.time() < deadline and _port_busy(HUD_PORT):
        time.sleep(0.3)


UNIT_DIR = os.path.join(HOME, ".config", "systemd", "user")


def _write_unit(name, body):
    os.makedirs(UNIT_DIR, exist_ok=True)
    path = os.path.join(UNIT_DIR, name)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(body)
    os.replace(tmp, path)
    r = subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True,
                       text=True, timeout=15, env=_env())
    if r.returncode != 0:
        _log(f"daemon-reload failed: {r.stderr.strip()[:160]}")
    # 清掉同名 transient unit 残留，确保 restart 的是正式 unit
    subprocess.run(["systemctl", "--user", "reset-failed", name],
                   capture_output=True, timeout=10, env=_env())


def _start_worker(monitor):
    if not os.path.exists(VENV_PY):
        raise RuntimeError(f"未找到 GameSub venv: {VENV_PY}")
    if not os.path.exists(RESOURCES):
        raise RuntimeError(f"未找到 resources.json: {RESOURCES}")
    if not os.path.exists(CORE):
        raise RuntimeError(f"缺少 {CORE}")
    _write_unit("gamesub-core.service", f"""[Unit]
Description=GameSub recognition core
After=sound.target
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
Environment=PATH=/usr/bin:/bin:/usr/sbin:/sbin
ExecStart=/bin/bash {CORE} {monitor}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""")
    r = subprocess.run(["systemctl", "--user", "restart", "gamesub-core.service"],
                       capture_output=True, text=True, timeout=30, env=_env())
    if r.returncode != 0:
        raise RuntimeError(f"core 启动失败: {r.stderr.strip()[:200]}")
    _log(f"core service started, monitor={monitor}")


def _core_alive():
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", "gamesub-core.service"],
                           capture_output=True, text=True, timeout=5, env=_env())
        return r.stdout.strip() == "active"
    except (OSError, subprocess.SubprocessError):
        return False


def _start_hud():
    chrome = None
    for c in ("chromium", "chromium-browser", "google-chrome"):
        path = f"/usr/bin/{c}"
        if os.path.exists(path):
            chrome = path
            break
    if chrome:
        cmd = [chrome, f"--app={HUD_URL}", "--window-size=1280,720", "--window-position=0,0",
               "--kiosk", "--user-data-dir=/tmp/gamesub-hud-profile", "--no-first-run"]
    else:
        cmd = ["flatpak", "run", "org.chromium.Chromium", f"--app={HUD_URL}",
               "--window-size=1280,720", "--window-position=0,0", "--kiosk",
               "--user-data-dir=/tmp/gamesub-hud-profile", "--no-first-run"]
    env = _env()
    _log("start HUD: " + " ".join(cmd))
    _state["hud"] = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL, start_new_session=True)


def _peasyo_pid():
    try:
        out = subprocess.run(["pgrep", "-f", "^/app/main/peasyo4desk$"],
                             capture_output=True, text=True, timeout=5).stdout.split()
        return int(out[0]) if out else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _peasyo_debug_up():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout=3):
            return True
    except Exception:  # noqa: BLE001
        return False


def _ensure_peasyo_debug():
    """只检测，绝不杀/启动 PeaSyo。

    PeaSyo 是 Steam 启动的 Electron 应用，有单实例锁：插件自己再 flatpak run
    一个带 --remote-debugging-port 的实例，会让 Steam 的实例立即退出，Steam
    又把它拉起来，形成无限重启。调试端口只能由用户通过启动项开启。
    """
    if _peasyo_debug_up():
        return "ready"
    raise RuntimeError(
        "PeaSyo 未开启调试端口（9223）。请确认 Steam 快捷方式的目标是 "
        "/home/deck/gamesub/peasyo-cdp.sh（包装脚本），然后重启 PeaSyo。"
    )


def _inject_hud():
    """HUD 推送常驻服务（正式 unit，可反复 restart）。"""
    if not os.path.exists(INJECT):
        raise RuntimeError(f"缺少 {INJECT}")
    _write_unit("gamesub-hud.service", f"""[Unit]
Description=GameSub HUD injector
After=gamesub-core.service
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
Environment=GAMESUB_CDP_PORT={CDP_PORT}
Environment=GAMESUB_HUD_URL={HUD_URL}
ExecStart={PY} {INJECT} push
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
""")
    r = subprocess.run(["systemctl", "--user", "restart", "gamesub-hud.service"],
                       capture_output=True, text=True, timeout=30, env=_env())
    if r.returncode != 0:
        raise RuntimeError(f"hud 启动失败: {r.stderr.strip()[:200]}")
    _log("hud service started")


def _inject_alive():
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", "gamesub-hud.service"],
                           capture_output=True, text=True, timeout=5, env=_env())
        return r.stdout.strip() == "active"
    except (OSError, subprocess.SubprocessError):
        return False


def _remove_hud():
    """用注入器自带的 CDP 实现移除 overlay（带握手校验，失败重试一次）。"""
    if not os.path.exists(INJECT):
        return
    env = _env()
    env["GAMESUB_CDP_PORT"] = str(CDP_PORT)
    for _ in range(2):
        try:
            r = subprocess.run([PY, INJECT, "remove"], env=env, capture_output=True,
                               text=True, timeout=20)
            if "removed" in (r.stdout or "") or "already" in (r.stdout or ""):
                return
            _log(f"remove_hud: rc={r.returncode} out={r.stdout.strip()[:80]} err={r.stderr.strip()[:120]}")
        except (OSError, subprocess.SubprocessError) as exc:
            _log(f"remove_hud failed: {exc}")
        time.sleep(0.5)


class Plugin:
    _lock = asyncio.Lock()

    async def _main(self):
        _log("GameSub4Deck loaded")

    async def _unload(self):
        # 插件重载/更新不打断正在跑的字幕；只有用户点“停止”或卸载才停服务。
        _log("GameSub4Deck unloaded (services kept running)")

    async def _uninstall(self):
        await self.stop()

    async def status(self):
        sink, monitor = _sink_monitor()
        actual_sink = _state.get("sink") or monitor
        uptime = ""
        if _state.get("started_at"):
            s = int(time.time() - _state["started_at"])
            uptime = f"{s // 60}m{s % 60:02d}s"
        return {
            "running": _core_alive(),
            "worker": _core_alive(),
            "feeder": _core_alive(),
            "hud": _alive("hud"),
            "cdp": _peasyo_debug_up(),
            "inject": _inject_alive(),
            "sink": actual_sink,
            "uptime": uptime,
            "error": _state.get("last_error", ""),
            "resources": os.path.exists(RESOURCES),
            "venv": os.path.exists(VENV_PY),
        }

    async def start(self):
        async with Plugin._lock:
            return await self._start_locked()

    async def _start_locked(self):
        if _core_alive():
            if not _inject_alive():
                try:
                    _inject_hud()
                    return {"ok": True, "msg": "HUD 已补启动"}
                except Exception as exc:  # noqa: BLE001
                    return {"ok": False, "msg": f"core 在运行但 HUD 启动失败: {exc}"}
            return {"ok": True, "msg": "已在运行"}
        try:
            sink, monitor = _sink_monitor()
            _state["sink"] = monitor
            _state["last_error"] = ""
            mode = _ensure_peasyo_debug()   # 先检查，避免白起 worker
            _kill_orphans()
            _start_worker(monitor)
            _state["started_at"] = time.time()
            await asyncio.sleep(1.5)
            _inject_hud()
            _log(f"started, sink={monitor}, peasyo={mode}")
            return {"ok": True, "msg": f"已启动，采集 {monitor}"}
        except Exception as exc:  # noqa: BLE001
            _state["last_error"] = str(exc)
            for unit in ("gamesub-hud.service", "gamesub-core.service"):
                try:
                    subprocess.run(["systemctl", "--user", "stop", unit],
                                   capture_output=True, timeout=10, env=_env())
                except (OSError, subprocess.SubprocessError):
                    pass
            _state["started_at"] = None
            _log(f"start failed: {exc}")
            return {"ok": False, "msg": str(exc)}

    async def stop(self):
        async with Plugin._lock:
            return await self._stop_locked()

    async def _stop_locked(self):
        # 先停 push 服务，再删 overlay，避免删完又被装回来
        for unit in ("gamesub-hud.service", "gamesub-core.service"):
            try:
                subprocess.run(["systemctl", "--user", "stop", unit],
                               capture_output=True, timeout=10, env=_env())
            except (OSError, subprocess.SubprocessError):
                pass
        _remove_hud()
        _kill("hud")
        _state["started_at"] = None
        _log("stopped")
        return {"ok": True, "msg": "已停止"}

    async def restart(self):
        async with Plugin._lock:
            await self._stop_locked()
            await asyncio.sleep(0.8)
        return await self.start()

    async def set_caption(self, size: int = 1, position: int = 0):
        """字号/位置由 HUD 注入进程读取 caption.json 生效，无需重启 worker。"""
        global CAPTION_SIZE, CAPTION_POSITION
        try:
            CAPTION_SIZE, CAPTION_POSITION = int(size), int(position)
        except (TypeError, ValueError):
            return {"ok": False, "msg": "invalid caption size/position"}
        try:
            _write_json_atomic(os.path.join(GS, "caption.json"),
                               {"size": CAPTION_SIZE, "position": CAPTION_POSITION})
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "msg": str(exc)}

    async def get_settings(self):
        defaults = {
            "lang": 0,                 # 0 中文优先 / 1 仅原文 / 2 双语
            "offset_ms": 0,            # -5000..5000
            "npc_mode": "precision",   # precision / completion
            "channels": {"radio": True, "npc": True, "music": True, "police": True},
            "panels": {"police": True, "music": True},
            "police_detail": True,
            "police_stack": True,
            "support": True,
            "top_caption": True,       # 顶部字幕总开关
            "top_npc": True,           # 顶部是否显示路人（默认显示；关掉则只剩电台/播客）
            "police_opacity": 90,      # 警情卡/警频栈/支援提示的背景不透明度 %
        }
        try:
            with open(os.path.join(GS, "settings.json"), encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        if not isinstance(d, dict):
            d = {}
        out = dict(defaults)
        out.update({k: v for k, v in d.items() if k in defaults})
        for key in ("channels", "panels"):
            merged = dict(defaults[key])
            if isinstance(d.get(key), dict):
                merged.update({k: bool(v) for k, v in d[key].items() if k in merged})
            out[key] = merged
        try:
            out["lang"] = int(out.get("lang", 0)) % 3
        except (TypeError, ValueError):
            out["lang"] = 0
        try:
            out["offset_ms"] = max(-5000, min(5000, int(out.get("offset_ms", 0))))
        except (TypeError, ValueError):
            out["offset_ms"] = 0
        if out.get("npc_mode") not in ("precision", "completion"):
            out["npc_mode"] = "precision"
        for key in ("police_detail", "police_stack", "support", "top_caption", "top_npc"):
            out[key] = bool(out.get(key))
        try:
            out["police_opacity"] = max(0, min(100, int(out.get("police_opacity", 90))))
        except (TypeError, ValueError):
            out["police_opacity"] = 90
        return out

    async def update_settings(self, patch=None):
        if not isinstance(patch, dict):
            return {"ok": False, "msg": "patch must be an object"}
        return await self.set_settings(**patch)

    async def set_settings(self, **kw):
        cur = await self.get_settings()
        for k, v in kw.items():
            if k in ("channels", "panels") and isinstance(v, dict):
                cur[k].update({kk: bool(vv) for kk, vv in v.items() if kk in cur[k]})
            elif k in cur:
                cur[k] = v
        try:
            cur["lang"] = int(cur.get("lang", 0)) % 3
        except (TypeError, ValueError):
            cur["lang"] = 0
        try:
            cur["offset_ms"] = max(-5000, min(5000, int(cur.get("offset_ms", 0))))
        except (TypeError, ValueError):
            cur["offset_ms"] = 0
        if cur.get("npc_mode") not in ("precision", "completion"):
            cur["npc_mode"] = "precision"
        try:
            _write_json_atomic(os.path.join(GS, "settings.json"), cur)
            return {"ok": True, "settings": cur}
        except OSError as exc:
            return {"ok": False, "msg": str(exc)}

    async def get_panels(self):
        return (await self.get_settings())["panels"]

    async def set_panels(self, police: bool = True, music: bool = True):
        r = await self.set_settings(panels={"police": bool(police), "music": bool(music)})
        if r.get("ok"):
            try:
                with open(os.path.join(GS, "panels.json"), "w", encoding="utf-8") as f:
                    json.dump({"police": bool(police), "music": bool(music)}, f)
            except OSError:
                pass
        return r

    async def get_caption(self):
        try:
            with open(os.path.join(GS, "caption.json"), encoding="utf-8") as f:
                d = json.load(f)
            return {"size": int(d.get("size", 1)), "position": int(d.get("position", 1))}
        except (OSError, ValueError, TypeError):
            return {"size": CAPTION_SIZE, "position": CAPTION_POSITION}

    async def hud_url(self):
        return {"url": HUD_URL, "port": HUD_PORT}
