"""GameSub4Deck HUD bridge: push GameSub /state into the PeaSyo renderer via CDP.

Why push instead of the page polling /state itself:
  PeaSyo renders from app://, so fetch() to http://127.0.0.1:8765 is blocked by
  CSP/CORS. The plugin runs outside that origin, so it reads /state itself and
  pushes the caption into the page with Runtime.evaluate.

Usage:
  hud_inject.py install   # install overlay + start push loop (blocking)
  hud_inject.py remove    # remove overlay
"""
import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.request

PORT = int(os.environ.get("GAMESUB_CDP_PORT", "9223"))
HUD = os.environ.get("GAMESUB_HUD_URL", "http://127.0.0.1:8765").rstrip("/")
PUSH_INTERVAL = 0.1
HOLD_SECONDS = 30.0
POLICE_SILENCE_SECONDS = 60.0  # 警频一直显示，直到 60 秒没有新警频（视为警情结束）
CAPTION_FILE = "/home/deck/gamesub/caption.json"
OVERLAY_VERSION = 9

INSTALL_JS_TEMPLATE = r"""
(() => {
  const V = __V__;
  if (window.__gamesubOverlayVersion === V && document.getElementById('__gamesub_overlay')) return 'already';
  const stale = document.getElementById('__gamesub_overlay');
  if (stale) stale.remove();
  window.__gamesubOverlayInstalled = true;
  window.__gamesubOverlayVersion = V;
  window.__gamesubKey = null;

  const root = document.createElement('div');
  root.id = '__gamesub_overlay';
  Object.assign(root.style, {
    position: 'fixed', left: '0', top: '0', width: '100vw', height: '100vh',
    pointerEvents: 'none', zIndex: '2147483647', overflow: 'hidden',
    fontFamily: "'Microsoft YaHei','PingFang SC',sans-serif",
  });

  // ---------- 字幕 ----------
  const main = document.createElement('div');
  Object.assign(main.style, {
    position: 'absolute', left: '10%', right: '10%', bottom: '5%',
    display: 'flex', flexDirection: 'column', alignItems: 'center',
    justifyContent: 'flex-end', textAlign: 'center', whiteSpace: 'pre-line',
    overflowWrap: 'anywhere', fontSize: 'min(2.5vh,1.40625vw)', lineHeight: '1.2',
    WebkitTextStroke: '.09em #141414', paintOrder: 'stroke fill',
    textShadow: '.045em .045em .045em #141414', color: '#fafafa',
  });
  const block = document.createElement('div');
  block.style.cssText = 'width:100%;box-sizing:border-box;padding:.15em';
  const line1 = document.createElement('div');
  const prefix = document.createElement('span');
  prefix.style.color = '#f38dbd';
  const zh = document.createElement('span');
  const en = document.createElement('small');
  Object.assign(en.style, { display: 'block', fontSize: '.82em', color: '#e5e5e5', marginTop: '.2em' });
  line1.appendChild(prefix); line1.appendChild(zh);
  block.appendChild(line1); block.appendChild(en);
  main.appendChild(block);

  // ---------- 警情卡（左上） ----------
  const police = document.createElement('div');
  police.id = '__gamesub_police';
  Object.assign(police.style, {
    position: 'absolute', left: '2%', top: '9.5%', width: '300px', padding: '10px 12px',
    background: 'rgba(0,0,0,.42)', border: '2px solid #ff5252', borderRadius: '8px',
    color: '#eee', fontSize: '13px', lineHeight: '1.4', display: 'none', textAlign: 'left',
  });
  const pHead = document.createElement('div');
  pHead.style.cssText = 'display:flex;justify-content:space-between;align-items:baseline;gap:8px';
  const pTitle = document.createElement('span');
  pTitle.style.cssText = 'font-weight:700;font-size:15px;color:#fff';
  const pAge = document.createElement('span');
  pAge.style.cssText = 'opacity:.7;font-size:12px;white-space:nowrap';
  pHead.appendChild(pTitle); pHead.appendChild(pAge);
  const pDispatch = document.createElement('div');
  pDispatch.style.cssText = 'margin-top:6px;color:#ffd9d9;font-size:13px';
  const pDetail = document.createElement('div');
  pDetail.style.cssText = 'margin-top:4px;opacity:.85;font-size:12px';
  police.appendChild(pHead); police.appendChild(pDispatch); police.appendChild(pDetail);

  // ---------- 歌词（右侧） ----------
  const music = document.createElement('div');
  music.id = '__gamesub_music';
  Object.assign(music.style, {
    position: 'absolute', right: '2%', top: '22%', width: '22%', textAlign: 'right',
    color: '#fff', display: 'none', textShadow: '0 1px 3px rgba(0,0,0,.85)',
  });
  const mTitle = document.createElement('div');
  mTitle.style.cssText = 'font-size:15px;font-weight:600;opacity:.92';
  const mArtist = document.createElement('div');
  mArtist.style.cssText = 'font-size:12px;opacity:.65;margin-bottom:10px';
  const mPrev = document.createElement('div');
  mPrev.style.cssText = 'font-size:13px;opacity:.45;margin:2px 0';
  const mCur = document.createElement('div');
  mCur.style.cssText = 'font-size:16px;font-weight:600;margin:4px 0';
  const mNext = document.createElement('div');
  mNext.style.cssText = 'font-size:13px;opacity:.45;margin:2px 0';
  music.appendChild(mTitle); music.appendChild(mArtist);
  music.appendChild(mPrev); music.appendChild(mCur); music.appendChild(mNext);

  root.appendChild(main); root.appendChild(police); root.appendChild(music);
  (document.body || document.documentElement).appendChild(root);

  const fit = () => {
    block.style.fontSize = '';
    const h = main.clientHeight, nominal = parseFloat(getComputedStyle(main).fontSize);
    let ratio = 1;
    while (h && ratio > .4 && block.scrollHeight > h) {
      ratio *= Math.min(.9, h / block.scrollHeight);
      block.style.fontSize = nominal * ratio + 'px';
    }
  };

  const POLICE_STATE = {
    lost: '失去目视', visual_lost: '失去目视', visual: '目视中', tracking: '目视中',
    searching: '搜索中', search: '搜索中', reported: '已接到报案', suspected: '疑似发现',
    wanted: '通缉中', wanted_lost: '失去目标', unknown: '警情',
  };
  const fmtAge = (sec) => {
    if (sec == null || isNaN(sec)) return '';
    sec = Math.max(0, Math.round(sec));
    if (sec < 5) return '刚刚';
    if (sec < 60) return sec + '秒前';
    return Math.round(sec / 60) + '分钟前';
  };

  window.__gamesubRender = (s) => {
    s = s || {};
    const primary = s.translated_text || s.source_text || '';
    const secondary = (s.translated_text && s.translated_text !== s.source_text) ? (s.source_text || '') : '';
    const label = primary ? (s.source_kind === 'radio' ? (s.radio_label || '电台: ')
      : s.source_kind === 'podcast' ? (s.podcast_label || '播客: ') : '') : '';
    const p = s.police || null;
    const m = s.music || null;
    const mCurText = m && (m.cues || []).length ? String(m.current_index) + '|' + (m.cues[0].translation || '') : '';
    const key = JSON.stringify([s.caption_size, s.caption_position, primary, secondary, label,
      p ? [p.visual && p.visual.state, p.wantedStyle && p.wantedStyle.state, p.lastReport && (p.lastReport.meaning_zh || p.lastReport.utterance_en), Math.round(s.police_age || 0) / 5] : null,
      m ? [m.title, m.current_index, mCurText] : null]);
    if (key === window.__gamesubKey) return;
    window.__gamesubKey = key;

    // 字幕
    const size = s.caption_size ?? 1, pos = s.caption_position ?? 0;
    main.style.fontSize = size === 0 ? 'min(2.2vh,1.25vw)' : size === 2 ? 'min(4.4vh,2.5vw)' : 'min(3.2vh,1.8vw)';
    if (pos === 1) { main.style.top = '1.5%'; main.style.bottom = '70%'; main.style.justifyContent = 'flex-start'; }
    else if (pos === 2) { main.style.top = '46.8%'; main.style.bottom = '25.2%'; main.style.justifyContent = 'flex-end'; }
    else { main.style.top = ''; main.style.bottom = '5%'; main.style.justifyContent = 'flex-end'; }
    zh.textContent = primary; en.textContent = secondary; prefix.textContent = label;
    fit();

    // 警情卡
    if (p) {
      const v = p.visual || {}, w = p.wantedStyle || {};
      const raw = v.state || w.state || '';
      pTitle.textContent = POLICE_STATE[raw] || raw || '警情';
      pAge.textContent = fmtAge(s.police_age);
      const rep = p.lastReport || {};
      pDispatch.textContent = rep.meaning_zh || rep.utterance_en || '';
      pDetail.textContent = (p.mobility && p.mobility.description) || '';
      police.style.display = 'block';
      const lost = String(raw).indexOf('lost') >= 0;
      police.style.borderColor = lost ? '#ff5252' : '#c9c9c9';
      police.style.borderStyle = lost ? 'solid' : 'dashed';
    } else {
      police.style.display = 'none';
    }

    // 歌词
    if (m && (m.cues || []).length) {
      const cues = (m.cues || []).slice().sort((a, b) => a.index - b.index);
      let cur = cues.findIndex((c) => c.index === m.current_index);
      if (cur < 0) {
        const psec = Number(m.position_seconds || 0);
        cur = cues.findIndex((c) => psec >= (c.start_seconds || 0) && psec < (c.end_seconds || 1e9));
        if (cur < 0) cur = 0;
      }
      const txt = (c) => c ? String(c.translation || c.original || '').trim() : '';
      mTitle.textContent = m.title || '';
      mArtist.textContent = m.artist || '';
      mPrev.textContent = txt(cues[cur - 1]);
      mCur.textContent = m.instrumental ? '纯音乐' : txt(cues[cur]);
      mNext.textContent = txt(cues[cur + 1]);
      music.style.display = 'block';
    } else {
      music.style.display = 'none';
    }
  };
  new ResizeObserver(fit).observe(main);
  return 'installed';
})()
"""

INSTALL_JS = INSTALL_JS_TEMPLATE.replace("__V__", str(OVERLAY_VERSION))

REMOVE_JS = ("(()=>{const e=document.getElementById('__gamesub_overlay');"
             "if(e)e.remove();window.__gamesubOverlayInstalled=false;"
             "window.__gamesubRender=null;window.__gamesubKey=null;return 'removed'})()")


def pick_page(port=PORT):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as r:
        pages = [t for t in json.load(r) if t.get("type") == "page"]
    if not pages:
        raise RuntimeError("no page target")
    # 优先串流页，避免注入到隐藏窗口
    for t in pages:
        if "webStream" in (t.get("url") or ""):
            return t
    return pages[0]


class CDP:
    def __init__(self, port=PORT):
        self.target = pick_page(port)
        u = self.target["webSocketDebuggerUrl"].split("://", 1)[1]
        hostport, path = u.split("/", 1)
        path = "/" + path
        host, p = hostport.split(":")
        self.sock = socket.create_connection((host, int(p)), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                           f"Sec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise EOFError("devtools closed during handshake")
            buf += chunk
        if b" 101 " not in buf.split(b"\r\n", 1)[0]:
            raise RuntimeError("devtools handshake failed")
        self.pend = buf.split(b"\r\n\r\n", 1)[1]
        self.mid = 0

    def _send(self, obj):
        p = json.dumps(obj).encode()
        m = os.urandom(4)
        n = len(p)
        h = bytes([0x81])
        if n < 126:
            h += bytes([0x80 | n])
        elif n < 65536:
            h += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            h += bytes([0x80 | 127]) + struct.pack(">Q", n)
        self.sock.sendall(h + m + bytes(p[i] ^ m[i % 4] for i in range(n)))

    def _rx(self, n):
        b = b""
        while len(b) < n:
            if self.pend:
                t = self.pend[: n - len(b)]
                self.pend = self.pend[len(t):]
                b += t
                if len(b) == n:
                    return b
            c = self.sock.recv(n - len(b))
            if not c:
                raise EOFError
            b += c
        return b

    def _recv(self):
        b0, b1 = self._rx(2)
        ln = b1 & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", self._rx(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", self._rx(8))[0]
        mask = self._rx(4) if (b1 >> 7) & 1 else None
        d = self._rx(ln)
        if mask:
            d = bytes(d[i] ^ mask[i % 4] for i in range(ln))
        return b0 & 0x0F, d

    def evaluate(self, expr, timeout=5.0):
        self.mid += 1
        mid = self.mid
        self._send({"id": mid, "method": "Runtime.evaluate",
                    "params": {"expression": expr, "returnByValue": True}})
        t0 = time.time()
        self.sock.settimeout(timeout)
        while time.time() - t0 < timeout:
            try:
                op, d = self._recv()
            except socket.timeout:
                break
            if op != 1:
                continue
            j = json.loads(d)
            if j.get("id") == mid:
                return j.get("result", {}).get("result", {}).get("value")
        return None

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def read_state():
    try:
        with urllib.request.urlopen(f"{HUD}/state", timeout=1) as r:
            return json.load(r)
    except Exception:  # noqa: BLE001
        return {}


def install():
    c = CDP()
    print(c.evaluate(INSTALL_JS))
    c.close()


def remove():
    c = CDP()
    print(c.evaluate(REMOVE_JS))
    c.close()


HUD_STATE_FILE = "/home/deck/gamesub/hud_state.json"
PANELS_FILE = "/home/deck/gamesub/panels.json"


def read_panels():
    try:
        with open(PANELS_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return bool(d.get("police", True)), bool(d.get("music", True))
    except (OSError, ValueError):
        return True, True


def read_hud_state():
    try:
        with open(HUD_STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _police_only(state):
    """如果这条字幕里有警频通道，只保留警频文本；否则返回 None。

    worker 会把同时匹配的警频+音乐合并成 source_kind='mixed'，文本用换行拼接，
    所以不能只看 source_kind，要查 channels / audio_id。
    """
    channels = state.get("channels") or []
    police = []
    for ch in channels:
        if not isinstance(ch, dict):
            continue
        cid = str(ch.get("channel") or "")
        kind = str(ch.get("source_kind") or "")
        if cid.startswith("police") or kind == "police":
            police.append(ch)
    if not police:
        # 兜底：没有 channels 时看 audio_id
        audio_id = str(state.get("audio_id") or "")
        if '"police' not in audio_id and state.get("source_kind") != "police":
            return None
    trans = [str(c.get("translated_text") or c.get("translation") or "").strip() for c in police]
    src = [str(c.get("source_text") or c.get("source") or "").strip() for c in police]
    trans = [t for t in trans if t]
    src = [t for t in src if t]
    if not trans and not src:
        return None
    out = dict(state)
    out["translated_text"] = "\n".join(trans)
    out["source_text"] = "\n".join(src)
    out["source_kind"] = "police"
    return out


def push_loop():
    """Keep overlay installed on whatever page PeaSyo shows, and push captions."""
    cdp = None
    last_target_id = None
    last_payload = None
    last_text_at = 0.0
    police_payload = None
    police_until = 0.0
    while True:
        try:
            if cdp is None:
                cdp = CDP()
                last_target_id = cdp.target.get("id")
                last_payload = None          # 新连接不沿用旧字幕
                cdp.evaluate(INSTALL_JS)

            # 目标页变化（跳转/新窗口）→ 重连并按需重装
            cur = pick_page(PORT)
            if cur.get("id") != last_target_id:
                cdp.close()
                cdp = CDP()
                last_target_id = cdp.target.get("id")
                last_payload = None
                cdp.evaluate(INSTALL_JS)

            state = read_state()
            # 插件选择的字号/位置
            try:
                with open(CAPTION_FILE, encoding="utf-8") as f:
                    cap = json.load(f)
                state["caption_size"] = int(cap.get("size", state.get("caption_size", 1)))
                state["caption_position"] = int(cap.get("position", state.get("caption_position", 1)))
            except (OSError, ValueError, TypeError):
                pass
            # 警频优先：警频出现后一直显示，直到 60 秒没有新警频才让位
            now = time.monotonic()
            police_state = _police_only(state)
            has_text = bool(state.get("translated_text") or state.get("source_text"))
            if police_state is not None:
                state = police_state
                police_payload = dict(state)
                police_until = now + POLICE_SILENCE_SECONDS
            elif police_payload is not None and now < police_until and has_text:
                keep = dict(police_payload)
                keep["caption_size"] = state.get("caption_size", keep.get("caption_size", 1))
                keep["caption_position"] = state.get("caption_position", keep.get("caption_position", 1))
                state = keep

            # 句子间隙保持上一条，避免闪烁
            if state.get("translated_text") or state.get("source_text"):
                last_payload = dict(state)
                last_text_at = time.monotonic()
            elif last_payload is not None and time.monotonic() - last_text_at < HOLD_SECONDS:
                hold = dict(last_payload)
                hold["caption_size"] = state.get("caption_size", hold.get("caption_size", 1))
                hold["caption_position"] = state.get("caption_position", hold.get("caption_position", 1))
                state = hold

            # 结构化面板数据（警情卡 / 歌词）
            show_police, show_music = read_panels()
            hs = read_hud_state()
            police = hs.get("police") if show_police else None
            if police is not None:
                age = time.time() - float(hs.get("police_at") or 0)
                if age > 90:
                    police = None
                else:
                    state["police"] = police
                    state["police_age"] = max(0.0, time.time() - float(hs.get("police_changed_at") or 0))
            music = hs.get("music") if show_music else None
            if music is not None and time.time() - float(hs.get("music_at") or 0) < 20:
                state["music"] = music

            payload = json.dumps(state, ensure_ascii=False)
            # None = 超时/连接异常，交给外层重连；False = 元素缺失，重装
            present = cdp.evaluate("!!document.getElementById('__gamesub_overlay')")
            if present is None:
                raise RuntimeError("cdp evaluate timeout")
            if present is False:
                cdp.evaluate(INSTALL_JS)
            cdp.evaluate(f"window.__gamesubRender && window.__gamesubRender({payload})")
        except (OSError, EOFError, RuntimeError, ValueError, KeyError, TypeError, struct.error):
            try:
                if cdp:
                    cdp.close()
            except Exception:  # noqa: BLE001
                pass
            cdp = None
            time.sleep(1.0)
        time.sleep(PUSH_INTERVAL)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "install"
    if cmd == "install":
        install()
    elif cmd == "remove":
        remove()
    elif cmd == "push":
        push_loop()
    else:
        print(f"unknown command: {cmd}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
