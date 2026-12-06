# 安装与配置（Steam Deck / SteamOS 游戏模式）

## 0. 前置

- 已安装 Decky Loader。
- 已安装 PeaSyo（flatpak，`io.github.Geocld.PeaSyo4Desk`）。
- 已按 GameSub 官方说明取得资源包（**本仓库不附带**），解压到 `/home/deck/gamesub/GameSub`。

## 1. Python 环境

```bash
python3 -m venv /home/deck/gamesub/venv
/home/deck/gamesub/venv/bin/pip install numpy scipy soundfile sounddevice psutil srt webvtt-py zstandard numba
```

警察资源首次使用前需要展开（数分钟，需要 zstandard + numba）：

```bash
cd /home/deck/gamesub/GameSub
PYTHONPATH=app /home/deck/gamesub/venv/bin/python -m gamesub.prepare_resources .
```

看到 `prepare-ready.txt` 即完成。

## 2. 安装插件

把仓库内容放到 `/home/deck/homebrew/plugins/GameSub4Deck/`，然后：

```bash
sudo systemctl restart plugin_loader
```

QAM 里应出现「GameSub 字幕」。

## 3. 让 PeaSyo 带调试端口启动（关键）

HUD 需要 PeaSyo 的 DevTools 端口 9223。**不要**在 Steam 启动选项里写参数：

- 纯参数会被 Steam 插到 `flatpak` 子命令之前 → `error: Unknown option ...`，PeaSyo 闪退。
- `%command%` 在非 Steam 快捷方式上会展开为空 → `/bin/sh: ...: command not found`。

正确做法：把快捷方式的**目标**换成包装脚本。

```bash
cp tools/peasyo-cdp.sh /home/deck/gamesub/peasyo-cdp.sh
chmod +x /home/deck/gamesub/peasyo-cdp.sh
```

Steam → 库 → PeaSyo → 齿轮 → 属性：

- **目标**：`/home/deck/gamesub/peasyo-cdp.sh`
- **启动选项**：留空

然后重启 PeaSyo，确认端口：

```bash
ss -ltn | grep 9223
```

## 4. 启动字幕

QAM → GameSub 字幕 → 启动字幕。插件会：

1. 创建并启动两个 systemd 用户服务：
   - `gamesub-core.service`：`feeder.py | veyra-worker`
   - `gamesub-hud.service`：`hud_inject.py push`
2. 在 PeaSyo 页面注入 overlay 并持续推送字幕。

停止时先停服务再移除 overlay。

## 5. 常见问题

- **启动失败，提示没有调试端口**：回到第 3 步，确认快捷方式目标与 PeaSyo 是否重启过。
- **字幕时有时无**：PeaSyo 页面重渲染会删掉 overlay，push 循环会自动重装；如果持续异常，看 `journalctl --user -u gamesub-hud -f`。
- **没有声音识别**：确认串流有声音、`pactl list short sink-inputs` 里有 PeaSyo，且默认 sink 正确。
- **插件把游戏模式搞黑屏**：不要给插件加 `_root` 标志，也不要让它自己启动/重启 PeaSyo。

## 6. 卸载

```bash
systemctl --user disable --now gamesub-core.service gamesub-hud.service
rm -rf /home/deck/homebrew/plugins/GameSub4Deck
sudo systemctl restart plugin_loader
```
