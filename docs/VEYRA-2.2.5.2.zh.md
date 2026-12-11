# Veyra LocalizationPlus 2.2.5.2 兼容性核查

> 核查日期：2026-12-11。对象：B 站 `BV1TLCzzmENj` 视频附带的
> `Veyra-LocalizationPlus-2.2.5.2-官方2.2.5四库版升级包.zip`（夸克分享，66.8 MB）。
> 核查环境：SteamOS / Steam Deck，已装 `official-RadioSub 2.2.5` 四库版资源。

## 包里有什么

```
program/
  AMD/  NVIDIA/            采集卡版便携包（Veyra.exe + payload），Deck 用不上
  */delta-manifest.json    352 个文件的清单：official-RadioSub 2.2.5 → LocalizationPlus
  */payload/GameSub/       引擎：app/gamesub、libs、ui、engine.json
subtitle-update/           警频字幕库增量（15 个文件）+ reset-audio 效果音库
update.py / Apply.cmd      Windows 上的应用与回滚脚本
```

## 结论

| 项目 | 结果 |
|---|---|
| 引擎代码（`app/gamesub`）在 Deck 上可用 | **可以**，但需实测 |
| 事件接口（`web.py`） | **逐字节相同**，GameSub4Deck 插件零适配 |
| 入口与配置（`__main__.py` / `config.py` / `engine.json`） | **逐字节相同** |
| 8 个新模块在 Python 3.14 下编译 | 通过 |
| 第三方依赖（numpy/scipy/numba/psutil/soundfile/srt/zstandard） | 全部已在 venv |
| Windows 专用 `msvcrt` | 都有 `sys.platform == 'win32'` 保护 |
| 警用元数据库 `PRAGMA user_version` | 要求 3，Deck 为 3 |
| 统一曲库 identity | 要求 `police-unified-source-variants-v1`，Deck 一致 |
| **字幕库增量（`subtitle-update/`）** | **0/15 文件匹配，不能装** |
| HUD 布局编辑器 / LUT 预设 | 依赖 Veyra 自己的 Qt HUD 与视频管线，本插件用不上 |

## 引擎更新内容（已对照代码核实，非转述简介）

新增模块：

- `media_balance.py` — 立体声一致性校验，比较指纹命中峰值的左右声道差，
  用于过滤车外混入的电台/音乐（简介里说的「离车外部电台/音乐过滤」）。
  单声道采集时退化为不启用，不会误杀。
- `police_semantics.py` / `police_candidates.py` / `police_residual.py` /
  `police_scope_recipes.py` — 警情语义与候选筛选细化。
- `unified_catalog.py` — 统一曲库视图。
- `police_reset_audio.py` — 可选效果音库，需要在 `resources.json` 里加
  `police_reset_audio` 字段才加载；缺字段或无此文件时自动跳过。
- `update_manager.py` — 自动更新器，**引擎内没有任何 import**，不会自行联网。

改动最大的文件：`veyra_worker.py`（668 → 804 行）。

内存相关的可见改动：警情字幕栈按上限裁剪（`del self.visible[self.limit:]`）。
简介里「识别占用 -68.6%」无法在不跑长会话的情况下复现，方向可信，但别当承诺。

军用 / 空中字幕：`ROLES` 映射新旧一致（`dispatch_heli → air_dispatch` 早就在），
所以这部分是数据侧的徽标与呈现，不是新代码能力。

## 部署建议（尚未执行）

只替换 `GameSub/app/gamesub/` 与 `GameSub/app/gamesub/vendor/`，不要动：

- `libs/`（Windows 打包的依赖，Deck 用 venv）
- `ui/`（本插件不渲染 Veyra 的 QML HUD）
- `engine.json`（内容相同）
- `police/`（字幕库增量的基准不匹配）

部署前整份备份 `GameSub/app`。换引擎需要重启 `gamesub-core`，
字幕会断十几秒，**不涉及 PeaSyo**，串流不受影响。

## 字幕库增量为什么不能用

`subtitle-update/delta.json` 声明基准为 `2.2.5-official-radio-sub-20261209`，
15 个文件（`unified.*` + `police-metadata.sqlite` 等）的 base 尺寸与 sha256
在 Deck 上逐个比对为 0 匹配 —— Deck 上的是另一套构建。
安装器会按 base 校验拒绝执行；即使绕过校验，也会得到一套与现有目录不配套的库。
**现有字幕库保持不动即可**，本次更新不含新库内容。
