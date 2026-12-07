"""GameSub4Deck 事件采集：读 worker 的 NDJSON 事件，落盘成 hud_state.json 供 HUD 使用。

worker 的 stdout 原本直接进 journal，这里作为管道末端：
  feeder | worker | event_tap.py
只保留 police / music / caption / resource_status 等 HUD 需要的事件，
其余（credit 等）丢弃，避免刷日志。
"""
import json
import os
import sys
import time

STATE_DIR = "/home/deck/gamesub"
STATE_FILE = os.path.join(STATE_DIR, "hud_state.json")

state = {
    "police": None,          # 最新 police status
    "police_at": 0.0,        # 收到时间（wall）
    "police_changed_at": 0.0,  # status 内容变化时间
    "music": None,
    "music_at": 0.0,
    "clear_reason": "",
    "clear_at": 0.0,
    "resource": None,
}
last_written = 0.0
last_police_sig = None


def write_state(force=False):
    global last_written
    now = time.time()
    if not force and now - last_written < 0.1:
        return
    last_written = now
    tmp = STATE_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
        os.replace(tmp, STATE_FILE)
    except OSError as exc:
        sys.stderr.write(f"event_tap write failed: {exc}\n")


def handle(event):
    global last_police_sig
    kind = event.get("event")
    now = time.time()
    if kind == "police":
        status = event.get("status")
        if status is None:
            # 音频间隙(gap/lost)不等于警情结束，保留上一份 status；
            # 只有 reset/quit/eof 这类真正的会话事件才清空。
            reason = event.get("reason") or ""
            if reason in ("reset", "quit", "eof"):
                state["police"] = None
                state["police_changed_at"] = now
            state["clear_reason"] = reason or "police_clear"
            state["clear_at"] = now
        else:
            sig = json.dumps(status, sort_keys=True, ensure_ascii=False)
            if sig != last_police_sig:
                last_police_sig = sig
                state["police_changed_at"] = now
            state["police"] = status
            state["police_at"] = now
        write_state()
    elif kind == "music":
        music = event.get("music")
        if music is None:
            state["music"] = None
        else:
            state["music"] = music
            state["music_at"] = now
        write_state()
    elif kind == "caption":
        reason = event.get("reason") or ""
        if reason in ("reset", "gap", "stale_pcm", "audio_format", "eof", "quit", "lost"):
            state["clear_reason"] = reason
            state["clear_at"] = now
            if reason in ("reset", "eof", "quit"):
                state["police"] = None
                state["music"] = None
            write_state()
    elif kind in ("resource_status", "resource_error", "ready"):
        state["resource"] = {k: event.get(k) for k in ("loaded", "loading", "issues", "channels", "message")}
        write_state()


def main():
    os.makedirs(STATE_DIR, exist_ok=True)
    write_state(force=True)
    for line in sys.stdin:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        handle(event)
        # 只把重要事件回显到 journal
        if event.get("event") in ("police", "music", "caption", "resource_status", "error"):
            sys.stdout.write(line + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
