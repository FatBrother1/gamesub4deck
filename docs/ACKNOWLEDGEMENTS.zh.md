# 致谢 / Acknowledgements

GameSub4Deck 只是一个"胶水层"：采集串流音频、调用上游的离线识别引擎、把结果注入串流客户端。
真正困难的工作都在下面这些项目里。**本仓库不包含、也不再分发它们的代码或资源**。

## 识别与字幕

- **[GameSub / Veyra-NRVideo](https://github.com/Likely7/Veyra-NRVideo)**（作者 Likely7 / @likely2002）
  - 提供 `gamesub` worker（VASR 管道协议、OBS `/state` 接口）、离线音频指纹识别、电台/路人/音乐/警频资源库。
  - 许可证：**GPL-3.0**（见其仓库 `LICENSE`）。本项目以独立进程方式调用它，不链接、不打包。
  - 官方下载与校验：<https://github.com/Likely7/Veyra-NRVideo/releases>（请勿从仿冒站下载）。

- **[Veyra-LocalizationPlus](https://github.com/liusihang/Veyra-LocalizationPlus)**（作者 liusihang）
  - GameSub 的本地化增强分支：警频/电台/路人/歌曲模块、资源清单（`resources.json`）与 HUD 设计参考。
  - 本项目 README/文档中的资源结构说明来自该仓库；许可证跟随上游 Veyra/GameSub（GPL-3.0）。

- **[GTAVI-Radio-ZH](https://github.com/liusihang/GTAVI-Radio-ZH)**、**[OBS-RadioSub](https://github.com/liusihang/OBS-RadioSub)**
  - 电台字幕数据库与 OBS 版离线识别思路；GameSub 资源包的字幕数据来源之一。

- **audfprint**（Dan Ellis）
  - GameSub 的 landmark/STFT 指纹算法改编自 audfprint，其许可与声明见 GameSub 仓库 `THIRD_PARTY_NOTICES.md` 与 `vendor/LICENSE-audfprint`。

## 串流与平台

- **[PeaSyo4Desk](https://github.com/Geocld/PeaSyo4Desk)**（作者 Geocld）
  - PlayStation 串流客户端，本项目的 HUD 注入目标；`--remote-debugging-port` 注入方案依赖它的 Electron/Chromium 渲染进程。
  - 许可证见其仓库（Flathub 包 `io.github.Geocld.PeaSyo4Desk`）。

- **[Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader)**（SteamDeckHomebrew）
  - 插件运行时与 QAM 前端 API（`@decky/ui`、`@decky/api`）。许可证：GPL-3.0。

- **PipeWire / PulseAudio（`parec`）**
  - 采集默认输出 monitor 的音频；SteamOS 自带。

- **SteamOS / gamescope**
  - 游戏模式合成器；"第三方窗口无法叠加全屏游戏"的限制正是 HUD 采用 CDP 注入的原因。

## 特别说明

- 本项目与上述项目及 Sony、Rockstar Games 均无隶属关系，未获其背书。
- 所有第三方资源的获取、使用与再分发请遵循各自许可证与作者规定；本项目不附带任何游戏数据、字幕库或识别资源。
- 若你是上游作者并希望调整此处署名方式，请开 issue 联系。
