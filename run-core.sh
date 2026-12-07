#!/bin/bash
set -o pipefail
# GameSub 核心链路：feeder(采集) | worker(识别) —— 由 systemd 用户服务托管
MON="$1"
export PYTHONPATH=/home/deck/gamesub/GameSub/app
cd /home/deck/gamesub/GameSub || exit 1
/home/deck/gamesub/venv/bin/python /home/deck/homebrew/plugins/GameSub4Deck/feeder.py "$MON" \
  | /home/deck/gamesub/venv/bin/python -m gamesub --resources /home/deck/gamesub/GameSub/resources.json --language zh-Hans veyra-worker \
  | /usr/bin/python3 /home/deck/homebrew/plugins/GameSub4Deck/event_tap.py
