#!/bin/sh
# PeaSyo 启动包装：让 Electron 带上 DevTools 端口（HUD 注入需要）。
# 用法：Steam 快捷方式 → 属性 → 目标 改为本脚本，启动选项留空。
APP=io.github.Geocld.PeaSyo4Desk
if [ "$#" -eq 0 ]; then
    exec /usr/bin/flatpak run --branch=stable --arch=x86_64 --command=run.sh "$APP" --remote-debugging-port=9223
fi
exec /usr/bin/flatpak "$@" --remote-debugging-port=9223
