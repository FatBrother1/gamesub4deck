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


def send(kind, playout_us, payload=b""):
    sys.stdout.buffer.write(HDR.pack(MAGIC, kind, EPOCH, playout_us, len(payload), 0) + payload)
    sys.stdout.buffer.flush()


def main():
    sink = sys.argv[1] if len(sys.argv) > 1 else ""
    if not sink:
        sys.stderr.write("usage: feeder.py <monitor-source>\n")
        return 2
    cfg = {
        "protocol": 2, "sample_rate": RATE, "channels": 1, "channel_mask": 4,
        "sample_format": "f32le", "offset_ms": 0, "npc_mode": "precision",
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
            send(3, int(time.monotonic_ns() // 1000), y.astype("<f4").tobytes())
    except (BrokenPipeError, OSError):
        pass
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
