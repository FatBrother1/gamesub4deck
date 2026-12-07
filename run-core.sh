#!/bin/bash
set -o pipefail
# GameSub 核心链路：feeder(采集) | worker(识别) —— 由 systemd 用户服务托管
MON="${1:-}"
# 每次启动重新解析当前默认输出，切换蓝牙/HDMI/扬声器后 systemd 重启能自愈
DEFAULT_SINK="$(timeout 2 pactl get-default-sink 2>/dev/null || true)"
if [ -n "$DEFAULT_SINK" ]; then
  MON="${DEFAULT_SINK}.monitor"
fi
if [ -z "$MON" ]; then
  echo "no monitor source (pactl get-default-sink failed and no arg)" >&2
  exit 2
fi
export PYTHONPATH=/home/deck/gamesub/GameSub/app
cd /home/deck/gamesub/GameSub || exit 1
/home/deck/gamesub/venv/bin/python /home/deck/homebrew/plugins/GameSub4Deck/feeder.py "$MON" \
  | /home/deck/gamesub/venv/bin/python -m gamesub --resources /home/deck/gamesub/GameSub/resources.json --language zh-Hans veyra-worker \
  | /usr/bin/python3 /home/deck/homebrew/plugins/GameSub4Deck/event_tap.py
