"""GameSub4Deck PCM feeder: capture default sink monitor -> VASR frames on stdout.

Run with the GameSub venv python (needs numpy/scipy). Worker stdin is this
process' stdout, so the whole audio path stays in one interpreter.
"""
import json
import struct
import subprocess
import sys
import time
from math import gcd

import numpy as np
from scipy.signal import resample_poly

MAGIC = 0x52534156
HDR = struct.Struct("<IIQqII")
RATE = 16000
SRC_RATE = 48000
SRC_CH = 2
FRAME_SECONDS = 0.25
EPOCH = 1
SETTINGS_FILE = "/home/deck/gamesub/settings.json"


_last_settings = (0, "precision")


def load_settings():
    global _last_settings
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            raise ValueError("settings must be an object")
        off = int(d.get("offset_ms", 0))
        mode = d.get("npc_mode", "precision")
    except (OSError, ValueError, TypeError):
        # 读到半截/临时不可读时沿用上一次有效值，避免把 offset 归零、模式切回 precision
        return _last_settings
    off = max(-5000, min(5000, off))
    if mode not in ("precision", "completion"):
        mode = "precision"
    _last_settings = (off, mode)
    return off, mode


def send(kind, playout_us, payload=b""):
    sys.stdout.buffer.write(HDR.pack(MAGIC, kind, EPOCH, playout_us, len(payload), 0) + payload)
    sys.stdout.buffer.flush()


def main():
    sink = sys.argv[1] if len(sys.argv) > 1 else ""
    if not sink:
        sys.stderr.write("usage: feeder.py <monitor-source>\n")
        return 2
    offset_ms, npc_mode = load_settings()
    npc_revision = 0
    cfg = {
        "protocol": 2, "sample_rate": RATE, "channels": 1, "channel_mask": 4,
        "sample_format": "f32le", "offset_ms": offset_ms, "npc_mode": npc_mode,
        "npc_mode_revision": npc_revision,
        "caption_size": 1, "caption_position": 0,
    }
    send(1, 0, json.dumps(cfg).encode())
    parec = subprocess.Popen(
        ["parec", f"--device={sink}", "--format=s16le", f"--rate={SRC_RATE}",
         f"--channels={SRC_CH}", "--latency-msec=40"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    )
    chunk = int(SRC_RATE * FRAME_SECONDS) * SRC_CH * 2
    g = gcd(SRC_RATE, RATE)
    up, down = RATE // g, SRC_RATE // g
    last_cfg_check = time.monotonic()
    try:
        while True:
            raw = parec.stdout.read(chunk)
            if not raw:
                # parec 退出（设备切换/默认 sink 消失）→ 非 0 退出，让 systemd 重启
                sys.stderr.write("parec EOF\n")
                return 1
            if len(raw) % (SRC_CH * 2):
                raw = raw[: len(raw) - len(raw) % (SRC_CH * 2)]
            y = np.frombuffer(raw, dtype="<i2").astype("float32") / 32768.0
            y = y.reshape(-1, SRC_CH).mean(axis=1)
            if SRC_RATE != RATE:
                y = resample_poly(y, up, down).astype("float32")
            # 设置变更（时间微调 / NPC 模式）→ 中途重发 CONFIG，无需重启管道
            now = time.monotonic()
            if now - last_cfg_check >= 1.0:
                last_cfg_check = now
                new_off, new_mode = load_settings()
                if new_off != offset_ms or new_mode != npc_mode:
                    if new_mode != npc_mode:
                        npc_revision += 1
                    offset_ms, npc_mode = new_off, new_mode
                    cfg.update(offset_ms=offset_ms, npc_mode=npc_mode,
                               npc_mode_revision=npc_revision)
                    send(1, 0, json.dumps(cfg).encode())
            send(3, int(time.monotonic_ns() // 1000), y.astype("<f4").tobytes())
    except BrokenPipeError:
        pass
    except OSError:
        sys.stderr.write("parec/pipe OSError\n")
        return 1
    finally:
        try:
            parec.terminate()
        except OSError:
            pass
        try:
            send(4, 0)
        except (BrokenPipeError, OSError, ValueError):
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
