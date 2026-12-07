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
MAX_POLICE_LINES = 5

state = {
    "police": None,            # 最新 police status
    "police_at": 0.0,          # 收到时间（wall）
    "police_changed_at": 0.0,  # status 内容变化时间
    "police_report_at": 0.0,   # 最后一条真正的新通报时间（wall）
    "police_lines": [],        # 最近的警频字幕（最多 3 条，各自独立到期）
    "music": None,
    "music_at": 0.0,
    "clear_reason": "",
    "clear_at": 0.0,
    "resource": None,
}
last_written = 0.0
last_police_sig = None
last_report_sig = None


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


def _police_entries(event):
    """从 caption 事件里取出警频字幕（合并字幕只保留 police 通道）。

    返回 [(key, zh, en, role)]。key 用 presentation_id / audio_id，
    同一播报的重复快照不会新增条目。
    """
    out = []
    for ch in event.get("channels") or []:
        if not isinstance(ch, dict):
            continue
        cid = str(ch.get("channel") or "")
        if not (cid.startswith("police") or str(ch.get("source_kind") or "") == "police"):
            continue
        zh = str(ch.get("translated_text") or ch.get("translation") or "").strip()
        en = str(ch.get("source_text") or ch.get("source") or "").strip()
        if not (zh or en):
            continue
        key = str(ch.get("presentation_id") or ch.get("audio_id") or (zh + "|" + en))
        out.append((key, zh, en, str(event.get("speaker_role") or ch.get("speaker_role") or "")))
    if out:
        return out
    kind = str(event.get("source_kind") or "")
    audio_id = str(event.get("audio_id") or "")
    if kind == "police" or '"police' in audio_id:
        zh = str(event.get("translation") or event.get("translated_text") or "").strip()
        en = str(event.get("source") or event.get("source_text") or "").strip()
        if zh or en:
            key = str(event.get("presentation_id") or audio_id or (zh + "|" + en))
            out.append((key, zh, en, str(event.get("speaker_role") or "")))
    return out


def _reading_seconds(zh, en):
    # 左侧警频栈是“最近播报”面板，不像主字幕那样只停留阅读时长；
    # 至少保留 90 秒，覆盖警情卡的 60 秒存活期，避免两段警频之间左侧整块消失。
    return min(180.0, max(90.0, 2.5 + len(zh or en) / 4.0))


def remember_police_lines(event):
    """更新警频行，返回 (是否还有未过期行, 是否有新增或文字更新)。

    第二条用于强制落盘：新警频出现时不能被 10Hz 节流推迟，
    否则左侧字幕要等下一次事件才刷新（实测可延迟数秒）。
    """
    now = time.time()
    lines = state["police_lines"]
    changed = False
    for key, zh, en, role in _police_entries(event):
        found = next((x for x in lines if x.get("key") == key), None)
        if found is None:
            lines.append({"key": key, "zh": zh, "en": en, "role": role, "at": now,
                          "until": now + _reading_seconds(zh, en)})
            changed = True
        else:
            # 同一播报的重复快照：更新文字，但不无限续期
            if found.get("zh") != zh or found.get("en") != en:
                changed = True
            found.update(zh=zh, en=en)
            if role and found.get("role") != role:
                found["role"] = role
                changed = True
    lines[:] = [x for x in lines if now < float(x.get("until") or 0)]
    # 按“到达时间”排序/保留最新 N 条；不能按 until 排，否则长句会顶掉刚到的短句。
    lines.sort(key=lambda x: x.get("at", 0))
    del lines[:-MAX_POLICE_LINES]
    return bool(lines), changed


def handle(event):
    global last_police_sig, last_report_sig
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
                state["police_report_at"] = 0.0
                state["police_lines"] = []
                state["clear_reason"] = reason
                state["clear_at"] = now
                last_report_sig = None
                last_police_sig = None
                write_state(force=True)
            # gap/stale 只属于警频通道，不能写全局 clear_at 去截断顶部电台 hold
        else:
            sig = json.dumps(status, sort_keys=True, ensure_ascii=False)
            if sig != last_police_sig:
                last_police_sig = sig
                state["police_changed_at"] = now
            state["police"] = status
            state["police_at"] = now
            # 只有真正的新通报（lastReport.updatedAt 变化）才刷新卡片年龄；
            # 同一 updatedAt 的译文/字段细化不重置“刚刚”。
            report = status.get("lastReport") or {}
            stamp = report.get("updatedAt")
            sig = stamp if stamp is not None else (
                json.dumps(report, sort_keys=True, ensure_ascii=False) if report else None)
            if sig is not None and sig != last_report_sig:
                last_report_sig = sig
                state["police_report_at"] = now
            elif not state.get("police_report_at"):
                state["police_report_at"] = now
            # 警情事件稀疏，强制落盘，避免最后一次被 10Hz 节流吞掉
            write_state(force=True)
    elif kind == "music":
        music = event.get("music")
        if isinstance(music, dict) and music.get("visible") is False:
            music = None
        if music is None:
            state["music"] = None
        else:
            state["music"] = music
            state["music_at"] = now
        write_state()
    elif kind == "caption":
        reason = event.get("reason") or ""
        terminal = reason in ("reset", "eof", "quit")
        if reason in ("reset", "gap", "stale_pcm", "audio_format", "eof", "quit", "lost"):
            state["clear_reason"] = reason
            state["clear_at"] = now
        if terminal:
            state["police"] = None
            state["music"] = None
            state["police_lines"] = []
            state["police_report_at"] = 0.0
            state["police_changed_at"] = now
            last_report_sig = None
            last_police_sig = None
        has_lines, changed = (False, False)
        if not terminal:
            has_lines, changed = remember_police_lines(event)
        if changed:
            # 新警频行立即落盘，不等下一次写节流窗口
            write_state(force=True)
        elif has_lines:
            write_state()
        elif reason in ("reset", "gap", "stale_pcm", "audio_format", "eof", "quit", "lost"):
            write_state(force=terminal)
    elif kind in ("resource_status", "resource_error", "ready"):
        if kind == "resource_status":
            state["resource"] = {k: event.get(k) for k in
                                 ("loaded", "loading", "issues", "channels", "message")}
        elif kind == "resource_error":
            res = state.get("resource") or {}
            issues = list(res.get("issues") or [])
            issues.append({"channel": event.get("channel"), "message": event.get("message")})
            res.update(loaded=res.get("loaded"), loading=False, issues=issues[-10:],
                       message=event.get("message") or res.get("message"))
            state["resource"] = res
        else:  # ready：至少 worker 起来了
            res = state.get("resource") or {}
            res.setdefault("loaded", True)
            res.setdefault("loading", False)
            state["resource"] = res
        write_state()
    elif kind == "error":
        state["resource"] = {"loaded": False, "loading": False,
                             "issues": [{"channel": "", "message": event.get("message") or "worker error"}]}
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
    # worker 退出/管道断开：清空警情与歌词，避免 HUD 继续显示旧状态
    state["police"] = None
    state["music"] = None
    state["police_lines"] = []
    state["police_report_at"] = 0.0
    state["clear_reason"] = "eof"
    state["clear_at"] = time.time()
    write_state(force=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
