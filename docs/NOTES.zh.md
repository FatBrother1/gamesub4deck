# GameSub4Deck 部署与坑

## 架构

```
PeaSyo 音频 → 默认 sink monitor → feeder.py（venv，48k→16k mono，VASR 帧）
  → GameSub worker（/home/deck/gamesub，radio/npc/music/police 四库）
  → 127.0.0.1:8765 /state → hud_inject.py（CDP push）→ PeaSyo 页面内 overlay
```

- 插件后端只做编排，numpy/scipy 都在 `/home/deck/gamesub/venv`。
- HUD 必须注入 PeaSyo 页面：Steam 游戏模式（gamescope）下第三方窗口叠不到全屏游戏上。

## 致命坑：绝不能让插件启动/重启 PeaSyo

PeaSyo 由 Steam 启动，插件若自己 `flatpak run` 一个带 `--remote-debugging-port`
的实例，会出现两个实例抢单实例锁，Steam 反复拉起 → 无限重启。
`_ensure_peasyo_debug()` 现在只做只读检测，缺端口时返回提示，绝不 kill/spawn。

调试端口的最终方案：**改快捷方式目标为包装脚本**，启动选项留空。
- 脚本 `/home/deck/gamesub/peasyo-cdp.sh`：无参数时自己拼
  `flatpak run --branch=stable --arch=x86_64 --command=run.sh io.github.Geocld.PeaSyo4Desk --remote-debugging-port=9223`。
- Steam 对非 Steam 快捷方式的 LaunchOptions 处理很坑：写纯参数会被插到 Exe 之后、
  app id 之前（flatpak 报 Unknown option）；写 `%command%` 在非 Steam 快捷方式上会展开为空
  （sh 报 command not found）。只有换 Exe 可靠。
- Steam 只有在 Exe 是 `/usr/bin/flatpak` 时才自动补 `run --branch...` 参数；换成脚本后
  必须自己拼，见上面的无参数分支。
插件 QAM 里有「复制启动参数」按钮：SteamOS 没有 xclip/xsel，`xclip_lite.py` 用 ctypes
直连 libX11 自持 CLIPBOARD（DISPLAY=:0），复制后到启动选项粘贴即可。

## 致命坑 2：Decky 里不能用 sys.executable 起脚本

Decky 后端的 `sys.executable` 是 **PluginLoader 本体**（PyInstaller）。用它去跑
`xclip_lite.py` / `hud_inject.py` 会再拉起一个 Decky Loader 实例；两个 Loader
同时注入 Steam UI，会把游戏模式会话搞崩（gamescope-session 失败、mangoapp 报
`X11: Failed to open display :0`，黑屏循环）。现在统一用 `/usr/bin/python3`。

## HUD 位置/字号

- 位置三档：0 底部（bottom 5%）、1 顶部（top 1.5%，贴屏幕最上沿）、2 **中下（top 46.8% / bottom 25.2%）**——
  这是 GameSub 原始设计，文字贴在约 75% 高度，不挡画面中央。**不要做成垂直居中**。
- 字号：小 2.2vh / 中 3.2vh / 大 4.4vh（1280×800 上约 16/23/32px）。
- overlay 带版本号 `OVERLAY_VERSION`，改样式时必须 +1，否则页面里旧代码不会更新。
- 注入进程用 `systemd-run --user --unit gamesub-hud` 常驻，插件重载/SSH 断开都不会掉。

## 启动/消失相关（2026-12-06 连续踩坑）

- `plugin.json` 的 `flags: ["_root"]` 会让插件后端以 **root** 运行，`systemctl --user`
  指向 root 的用户管理器 → 从 QAM 点启动必失败。已去掉 `_root`，后端必须是 deck。
- 不要用 `systemd-run` 起临时 unit：同名 unit 会报 “already loaded or has a fragment file”。
  现在写正式 unit 文件到 `~/.config/systemd/user/`，`daemon-reload` + `restart`。
- 采集+识别（gamesub-core）、HUD 注入（gamesub-hud）都跑 systemd 用户服务，
  SSH 断开、插件重载都不会掉。
- **PeaSyo 页面重渲染会删掉注入的 overlay**（元素没了但 `__gamesubOverlayVersion` 还在）。
  push 循环必须每轮检查 `document.getElementById('__gamesub_overlay')`，缺失就重装，
  只比版本号会漏。这是“字幕时有时无/切电台消失”的根因。

## 警频优先

警频识别不能只看 `source_kind == 'police'`：worker 会把同时命中的警频+音乐合并成
`source_kind='mixed'`（文本换行拼接）。必须查 `/state` 的 `channels`，取 `channel`
以 `police` 开头的条目，只用它的文本；没有 channels 时退回查 `audio_id`。

`POLICE_SILENCE_SECONDS = 60`：`source_kind == 'police'` 的字幕出现后一直显示，
其它来源（music/radio/npc）不能顶掉；每次新警频都会重置计时，**60 秒没有新警频**
才视为警情结束、让位给其它来源。用假 /state 时间线验证过：
警频 0-4s → 音乐 3-10s（被压制）→ 空 10-12s（保持）→ 警频二 12-16s → 音乐 16s+
（被压制到 19.2s）。

## 字幕闪烁

worker 在句子间隙会回到 SEARCHING 并清空 /state。HUD 侧加 **30 秒保持**（HOLD_SECONDS，实测间隙可达 16s）：
没有新字幕时继续显示上一条，超过 12 秒才清。实测 45 秒只有 0.5 秒空白。

## 2026-12-06 子代理审查修复（同类问题）

- 重装 overlay 后必须清 `window.__gamesubKey`，否则首帧被去重跳过 → 空白。
- `INSTALL_JS` 版本号改为模板注入，只改 `OVERLAY_VERSION` 一处。
- start 在 core 活着但 hud 死了时要补起 hud；失败时两个服务都要停。
- stop 顺序：先停 hud 服务，再用注入器 `remove` 删 overlay（带握手校验）。
- unit 加 StartLimitIntervalSec=300/Burst=5，避免崩溃无限重启。
- CDP 握手遇 EOF 要报错，不能死循环；evaluate 超时按连接失效处理并重连。
- 页面选择优先 URL 含 webStream 的 target，并按 target id 判断切换，换页清 hold。
- start/stop/restart 用 asyncio.Lock 串行化。
- `_kill_orphans` 用精确路径匹配，并等 8765 释放。
- unit 文件原子写 + 检查 daemon-reload + reset-failed 旧 transient。
- run-core.sh 加 pipefail；feeder 在 parec EOF 时非 0 退出。
- 前端 mount 时 get_caption 同步档位，切换 await 结果。

## 结构化 HUD（2026-12-07）

- `event_tap.py` 接在 worker stdout 末端，把 `police`/`music`/`caption`/`resource_status`
  事件落盘到 `/home/deck/gamesub/hud_state.json`（只回显重要事件到 journal）。
- `hud_inject.py` 每轮读 hud_state.json，payload 附带 `police`/`police_age`/`music`；
  overlay v7 新增两个面板：
  - 左上警情卡（top 9.5%，避开血量/耐力条）：状态（失去目视/目视中/搜索中）+ 事实年龄 + 调度播报（meaning_zh）+ 载具描述，边框失视红色实线。
  - 右侧歌词：歌名/歌手 + 上/中/下三行，当前句高亮，`instrumental` 显示“纯音乐”。
- 警情 90 秒无更新自动隐藏；歌词 20 秒无更新隐藏。
- **worker 在音频间隙会发 `police status=null`（reason=gap）**，不能当成警情结束；
  `event_tap` 只在 reset/quit/eof 时清空，其余保留上一份 status。

## 面板开关

`/home/deck/gamesub/panels.json`：`{"police": bool, "music": bool}`，QAM「面板」两个 ToggleField
读写（`get_panels` / `set_panels`）。hud_inject 每轮读取，关闭时 payload 不带对应数据，
面板立即隐藏。实测：police off → 卡 none/歌词 block；music off → 卡 block/歌词 none。

## 其它坑

- Decky 后端是 PyInstaller 的 Python，**没有 numpy/scipy**，所以 feeder 必须用 venv python。
- Decky 注入的 `LD_LIBRARY_PATH` 会让子进程加载错误库，起子进程前要清空。
- `app://` 页面 fetch `http://127.0.0.1:8765` 会被 CSP 拦，所以用 CDP push 而不是页面轮询。
- 插件目录属主偶尔变 root（`sudo` 操作后），`chown -R deck:deck` 才能写。
- 警察资源首次使用要跑 `python -m gamesub.prepare_resources .`（zstandard + numba，数分钟）。

## 12 项 HUD 功能（2026-12-07，v0.5.0）

设置统一落在 `/home/deck/gamesub/settings.json`（QAM「频道字幕 / 字幕语言与时间 / 警情显示」）：

```json
{"lang":0,"offset_ms":0,"npc_mode":"precision",
 "channels":{"radio":true,"npc":true,"music":true,"police":true},
 "panels":{"police":true,"music":true},
 "police_detail":true,"police_stack":true,"support":true}
```

- **警情状态条**：目视/通缉/搜索状态合并显示；失视红色实线、搜索橙色实线、其余灰色虚线；
  事实年龄用 `police_changed_at`。`wantedStyle.heat_unknown` 显示“通缉中（特征未知）”。
- **详情卡**：载具、最后位置、外观（A/B）、衣着（按 parts 的 description/type）、威胁、嫌疑、
  重点事件；`police_detail` 关闭时只留状态与调度播报。
- **支援/路障**：`deployments` 渲染成 chips（label/unit + 中文阶段），新单位出现时左上角
  红色 toast 2.5 秒；`support` 关闭时全部隐藏。
- **警频三路字幕栈**：`event_tap.py` 从 caption 事件的 `channels` 里只取 police 通道，
  按 `presentation_id` 去重，每条按“4~60 秒阅读时长”独立到期，最多保留 3 条；
  身份徽标 dispatcher=调度 / air_dispatch=空中 / officer=警员。
- **频道分层**：`filter_caption()` 按 channels 的 channel/source_kind 过滤；同一快照里
  radio/music 与 npc 同时存在时丢弃 npc；只有 npc 且 20 秒内有电台、或音乐面板正在显示时，
  整条让位。npc 字幕前缀“路人：”。
- **事件驱动清除**：`hud_state.clear_reason/clear_at` 为 reset/quit/eof 时立即丢 hold；
  gap/stale_pcm/audio_format 只保持 3 秒；lost（识别句子间隙）仍保持 30 秒防闪烁；
  警频字幕仍保持 90 秒。时间微调/NPC 模式变化时 worker 会清屏，HUD 同时丢弃旧 hold。
- **语言模式**：`lang` 0 中文优先（只中文，缺失时原文）/ 1 仅原文 / 2 双语。
- **时间微调**：feeder 每秒读 settings.json，变化时中途重发 CONFIG（offset ±5000ms）。
- **NPC 模式**：同一 CONFIG 携带 `npc_mode` + 递增 `npc_mode_revision`。
- **分频道开关**：radio/npc/music/police 即时生效；music 关闭同时隐藏歌词面板，
  police 关闭同时隐藏警情卡与字幕栈。
- **资源状态**：event_tap 收集 resource_status/resource_error/error；加载中显示黄色
  “字幕资源加载中…”，有 issue 显示红色“字幕资源异常：…”，正常时隐藏。

注意：overlay 样式或结构改动必须同步 +1 `OVERLAY_VERSION`（当前 13），否则页面里旧代码
不会更新（`INSTALL_JS` 命中版本号直接返回 already）。

## 2026-12-07 子代理审查修复（v0.5.1，overlay v17）

审查后修复的关键问题：

- **警情卡年龄**改用 `lastReport.updatedAt`（缺失才退回整份 JSON）；同一 `updatedAt`
  的译文/字段细化不再重置“刚刚”。`event_tap` 在 reset/quit/eof 时同步清
  `police_report_at`/`last_report_sig`，并强制写盘；stdin EOF 也清空 police/music。
- **警频栈排序**改为按到达时间 `at`，保留最新 3 条；不能按 `until` 排，否则长句会
  顶掉刚到的短句。每行保留 90–180 秒。
- **lastReport 兜底**只在卡片仍新鲜（≤60 秒）时显示，避免旧句永久挂在左侧。
- **顶部路由**：新增 `top_caption` 总开关和 `top_npc`（默认 false）。顶部只保留
  电台/播客；警情走左侧卡片+栈，歌词走右侧。hold 时会把所有设置字段回填，
  避免关开关后旧字幕继续显示 30 秒。
- **音乐 present/panel 分离**：关掉右侧歌词面板不再影响“音乐在场时路人让位”。
- **GAP 保持**按 `gap_since` 计算 3 秒，不再按最后一句时间；警频通道的 gap
  不再写全局 `clear_at`，不会误伤顶部电台 hold。
- **event_tap 写盘**：reset/quit/eof 强制写，10Hz 节流不会丢终止事件。
- **lyrics**：key 纳入 artist/instrumental/position/全部 cue；纯音乐无 cues 也显示
  “纯音乐”；位置行兼容 `displayLocation`。
- **settings/caption 原子写**；feeder/HUD 读到半截文件时沿用上一次有效值；
  feeder 的 parec OSError 返回 1，交给 systemd 重启。
- **run-core.sh** 每次启动用 `pactl get-default-sink` 重新解析 monitor，切换
  蓝牙/HDMI/扬声器后可自愈。
- systemd `StartLimitIntervalSec/Burst` 移到 `[Unit]`；`_inject_alive` 带 `_env()`；
  `_unload` 不再停服务（插件重载不断流，卸载/手动停止才停）。
- QAM 停止按钮同时检查 core/HUD；设置/启动/停止/重启加异常提示；版本显示 0.5.1。

## 顶部字幕防闪烁（v0.5.2，2026-12-07）

- **顶部电台字幕在歌曲/警情出现时不能立刻清掉**。之前 `had_text` 分支会在当前快照
  变成 music/police 时把 `last_payload` 置空，导致电台 DJ 说完一句、歌曲刚开始匹配，
  顶部字幕立刻消失，看起来“时而出现时而不出现”。现在顶部 hold 保留 30 秒，
  音乐/警情只分别更新右侧歌词和左侧卡片/栈。
- 顶部默认显示 **电台/播客 + 路人**（`top_npc: true`）；只想顶部只留电台，在 QAM
  关掉「顶部显示路人」。路人不显示时，自由探索里大量对话会完全没有字幕。
- 验证：mock 状态序列 radio → music → police → 空，顶部字幕始终保持 30 秒；
  实机合成渲染截图确认顶部为「电台: …」、左侧卡片/栈、右侧歌词同时正常。

## 警情窗口透明度（v0.5.3，2026-12-07，overlay v18）

- 设置项 `police_opacity`（0–100，默认 90），QAM「警情显示」里的 SliderField 百分比条，
  拖动时本地立即生效、300ms 防抖后落盘。
- 作用于三处警情窗口的背景 alpha：左上警情卡、左下警频字幕栈、左上支援/路障 toast。
  文字颜色/描边不随透明度变化，调到 0 时只剩文字。
- 实现：overlay 每帧读 `s.police_opacity`，写 `rgba(8,8,8,op)` / `rgba(198,40,40,op)`；
  key 里带上该值，拖动时立即重渲染。
- 实测 40% 与 90%：card/plate/toast 的 computed background 分别为 0.4 / 0.9。

## 警情显隐与时延修复（v0.5.4，2026-12-07）

子代理实机观测结论：overlay 无重装/无多进程/无 clear 事件；“时有时无”是 60 秒静默阈值
与真实警情间隔不匹配（警情事件间隔中位数 32 秒、p90 154 秒、29% 超过 60 秒），
加上字幕栈 90–180 秒 TTL，出现“卡先消失、栈后消失”的两段式。

- `POLICE_STATUS_MAX_AGE` 60 → **180 秒**；用 `police_changed_at` 作为活跃时钟
  （status 内容变化也算活跃），显示年龄仍按最后一条通报/字幕。
- `event_tap` 警频行新增/文字变化时 **强制写盘**，警情事件也强制写盘：
  之前 10Hz 节流会把新警频行推迟到下一次事件才落盘（实测延迟可达 8 秒），
  这就是“调度中心说了话没显示/更新不及时”的直接原因。
- 警频字幕栈保留条数 3 → **5**，按到达时间保留最新 5 条；减少连续播报被挤掉。
- 栈兜底 `lastReport` 在卡片仍新鲜时继续显示，卡与栈不再两段式消失。
- 实测：新警频行落盘延迟 0.0 秒；5 条栈实机渲染正常。

## 警频栈只显示最旧 3 条（v0.5.5，2026-12-07）

v0.5.4 把 `MAX_POLICE_LINES` 提到 5 后，`hud_inject.py` 仍用 `lines[:3]` 取**最旧**的
3 条，导致新播报被丢在栈外、卡片主行也停在“第 3 新”的句子上——表现就是“调度中心
一直说话但界面不更新”。改为 `lines[-POLICE_STACK_MAX:]`（取最新 5 条）后实机验证：
新警频行出现即进入栈底并更新卡片主行。

## 对照原版 HUD 视频调整（v0.5.6，2026-12-07）

对照 B 站官方演示（BV1fhCNzBEze 的警用电台 HUD 双布局演示）：原版状态卡在左上
（可选右下），由“状态事实是否新鲜”驱动——只要还有调度/状态更新就一直在；
最后一条通报 60 秒无更新才收起。字幕牌位于卡片下方，持续显示最近播报。

- 按用户要求把静默阈值从 180 秒改为 **90 秒**（原版为 60 秒；用户希望 90）。
- 保持“活跃时钟”包含 `police_changed_at`：调度连续说话时窗口不会消失；
  警情结束后最多 90 秒收起。

## 警频栈最新在上（v0.5.7，2026-12-07，overlay v19）

对照原版视频再修一处展示问题：栈里按到达时间升序渲染，最新一条在底部；左侧容器
`maxHeight:80vh; overflow:hidden`，当卡片较高、5 条都是长句时，**最新的那条会被
裁掉**，看起来就是“调度一直在说话但界面不更新”。现在渲染时反转顺序，最新一条
紧贴卡片下方，旧句往下排；实测 5 条长句全部可见（scrollHeight=clientHeight=430）。

另：卡片本身仍按 worker 的 police 事件实时更新（0.0 秒落盘）；没有新内容时说明
worker 没有识别到该句警频（指纹库覆盖），不是 HUD 丢更新。

## 警频栈恢复 3 条（v0.5.8，2026-12-07）

5 条堆叠会压到左下地图，`MAX_POLICE_LINES` 与 `POLICE_STACK_MAX` 改回 3；
保留最新 3 条、最新置顶。overlay 不变（v19）。

## 卡片静默 30 秒（v0.5.9，2026-12-07）

调度实时显示已正常；按用户要求 `POLICE_STATUS_MAX_AGE` 90 → **30 秒**：
最后一条警频/通报/状态更新后 30 秒收起卡片与兜底字幕栈。调度持续时仍常驻。

## 上游 2.2.5.2 兼容性核查（2026-12-11，未改代码）

核查了 `Veyra-LocalizationPlus-2.2.5.2` 升级包能否用在 Deck 上，详见
[VEYRA-2.2.5.2.zh.md](VEYRA-2.2.5.2.zh.md)。要点：

- 引擎 `app/gamesub` 可换，`web.py` / `__main__.py` / `config.py` / `engine.json`
  **逐字节相同** —— 本插件的事件解析和设置完全不受影响，无需改代码。
- 包的 `subtitle-update/` 字幕库增量基准对不上 Deck 现有库（0/15 匹配），**不能装**。
- 包里的 HUD 布局编辑器与 LUT 预设依赖 Veyra 自己的 Qt HUD 与视频管线，
  本插件走 CDP 注入 PeaSyo，用不上。
- 新引擎的 `update_manager.py` 在引擎内无任何 import，不会自行联网。
