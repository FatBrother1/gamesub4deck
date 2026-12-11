# GameSub4Deck

在 Steam Deck 的 **PeaSyo** PS5 串流画面上叠加 **GTA6 电台 / 路人 / 警频中文实时字幕**的 Decky Loader 插件。

字幕来自 [GameSub](https://github.com/Likely7/Veyra-NRVideo)（Veyra 的离线音频指纹识别组件）：本地离线匹配，不联网、不占用 GPU、不做实时机翻。本仓库只包含**插件本身**（采集 → 喂给 GameSub worker → 通过 CDP 把字幕注入 PeaSyo 页面），**不包含任何游戏数据、字幕库或音频资源**。

> 本项目与 Sony、Rockstar Games、PeaSyo、GameSub/Veyra 均无隶属关系。仅限个人使用，请自行遵守所在地区的法律与各软件的使用条款。

## 它做什么

```
PeaSyo 串流音频
  → PipeWire 默认输出 monitor（feeder.py 采集，48kHz → 16kHz mono，VASR 帧）
  → GameSub worker（radio / npc / music / police 四个离线指纹库）
  → http://127.0.0.1:8765/state
  → hud_inject.py 通过 Chrome DevTools Protocol 把字幕 push 进 PeaSyo 页面
  → 页面内一个透明 overlay 渲染（中/英双语、可调字号与位置）
```

- **不改游戏、不改 PS5**：字幕只依赖串流出来的音频。
- **HUD 为什么注入页面**：Steam 游戏模式（gamescope）下第三方窗口无法叠在全屏游戏上，只有注入 PeaSyo 自己的渲染进程才可靠。
- **警频优先**：警频出现后持续显示，其它来源（音乐/电台/路人）不会顶掉，直到 60 秒没有新警频。
- **防闪烁**：句子间隙保持上一条字幕，避免闪烁。

## 功能

- 顶部字幕总开关；顶部只显示电台 / 播客（路人可选），警情在左、歌词在右
- 电台 / 播客、路人 NPC、音乐歌词、警用电台四类字幕独立开关
- 字幕语言三档：中文优先 / 仅原文 / 双语；时间微调 ±5 秒；NPC 精确 / 补全模式
- 左上警情卡：目视/通缉/搜索状态、事实年龄、调度播报、载具、位置、外观、衣着、威胁、嫌疑
- 支援 / 路障动态 chips，新单位出现时短时提示
- 警频三路字幕栈（调度 / 空中 / 警员身份徽标，各自独立到期）
- 右侧滚动歌词：歌名 / 歌手 + 上中下三行
- 资源加载 / 错误状态提示
- 三档位置：底部 / 顶部（贴屏幕上沿）/ 中下
- 三档字号：小 / 中 / 大
- 设置持久化（重启插件、重启 Deck 后保持）
- QAM 内启动 / 停止 / 重启
- 采集与识别跑在 systemd 用户服务里，插件重载、SSH 断开都不中断

## 依赖

| 组件 | 说明 |
|---|---|
| Steam Deck（SteamOS，游戏模式） | 开发与验证环境 |
| [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) | 插件运行时 |
| [PeaSyo](https://github.com/Geocld/PeaSyo4Desk)（flatpak） | PS5 串流客户端 |
| [GameSub 资源包](https://github.com/Likely7/Veyra-NRVideo/releases) | 识别 worker + 指纹库，**需自行获取**，本仓库不附带 |
| Python 3 + numpy / scipy / soundfile / sounddevice / zstandard / numba | 装在 `/home/deck/gamesub/venv` |

## 安装

见 [docs/INSTALL.zh.md](docs/INSTALL.zh.md)（中文，含 PeaSyo 调试端口的正确配置方式）。

上游引擎更新到 LocalizationPlus 2.2.5.2 时，先看 [docs/VEYRA-2.2.5.2.zh.md](docs/VEYRA-2.2.5.2.zh.md)：
那里记录了哪些部分可以用在 Deck/本插件上、哪些不能（字幕库增量与本环境不匹配）。

简版：

1. 按 GameSub 官方说明准备资源包，解压到 `/home/deck/gamesub/GameSub`，并创建 venv 安装依赖。
2. 把本仓库放进 `/home/deck/homebrew/plugins/GameSub4Deck`（或把 Release 里的 zip 解压到该目录）。
3. 重启 Decky Loader（`sudo systemctl restart plugin_loader`）。
4. 让 PeaSyo 带 `--remote-debugging-port=9223` 启动：把 Steam 快捷方式的**目标**改成 `peasyo-cdp.sh` 包装脚本（见安装文档，启动选项留空）。
5. 启动 PeaSyo 并进入串流，QAM → GameSub 字幕 → 启动字幕。

## 目录

```
main.py          Decky 插件后端（编排 systemd 服务、设置读写）
feeder.py        PipeWire monitor → VASR PCM 帧
hud_inject.py    CDP 注入 + 字幕 push 循环
run-core.sh      feeder | worker 管道（gamesub-core.service）
src/index.tsx    QAM 前端
dist/index.js    构建产物
tools/           辅助脚本（xclip_lite.py：无 xclip 环境的 X11 剪贴板）
docs/            安装文档、踩坑记录、上游版本兼容性核查
```

## 构建前端

```bash
npm install
npm run build   # 输出 dist/index.js
```

## 已知限制

- 依赖 PeaSyo 的调试端口；PeaSyo 更新后如果注入失效，检查 9223 是否仍在监听。
- 字幕库的识别准确率取决于 GameSub 资源包的版本。
- 本项目不附带任何第三方资源，GameSub 资源包的获取与使用请遵循其作者的规定。

## 致谢

本项目建立在以下上游工作之上（本仓库不包含、不再分发它们的代码或资源）：

- **[GameSub / Veyra-NRVideo](https://github.com/Likely7/Veyra-NRVideo)**（Likely7）— 离线音频指纹识别 worker 与资源库，GPL-3.0
- **[Veyra-LocalizationPlus](https://github.com/liusihang/Veyra-LocalizationPlus)**（liusihang）— GameSub 本地化分支：警频/电台/路人/歌曲模块与资源清单
- **[PeaSyo4Desk](https://github.com/Geocld/PeaSyo4Desk)**（Geocld）— PS5 串流客户端，HUD 注入目标
- **[Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader)** — 插件运行时，GPL-3.0
- **audfprint**（Dan Ellis）— GameSub 指纹算法来源
- **PipeWire / gamescope / SteamOS** — 音频采集与游戏模式合成

完整说明见 [docs/ACKNOWLEDGEMENTS.zh.md](docs/ACKNOWLEDGEMENTS.zh.md)。

## License

MIT（仅覆盖本仓库代码）。GameSub / PeaSyo / GTA6 相关内容归各自权利人所有。
