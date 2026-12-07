import {
  definePlugin,
  PanelSection,
  PanelSectionRow,
  ButtonItem,
  ToggleField,
  SliderField,
  staticClasses,
} from "@decky/ui";
import { callable } from "@decky/api";
import { FaClosedCaptioning } from "react-icons/fa";
import React, { useEffect, useRef, useState } from "react";

type Status = {
  running: boolean;
  worker: boolean;
  hud: boolean;
  sink: string;
  uptime: string;
  error: string;
  resources: boolean;
  venv: boolean;
  cdp: boolean;
  inject: boolean;
};

type Channels = { radio: boolean; npc: boolean; music: boolean; police: boolean };
type Panels = { police: boolean; music: boolean };
type Settings = {
  lang: number;
  offset_ms: number;
  npc_mode: "precision" | "completion" | string;
  channels: Channels;
  panels: Panels;
  police_detail: boolean;
  police_stack: boolean;
  support: boolean;
  top_caption: boolean;
  top_npc: boolean;
  police_opacity: number;
};

const DEFAULTS: Settings = {
  lang: 0,
  offset_ms: 0,
  npc_mode: "precision",
  channels: { radio: true, npc: true, music: true, police: true },
  panels: { police: true, music: true },
  police_detail: true,
  police_stack: true,
  support: true,
  top_caption: true,
  top_npc: true,
  police_opacity: 90,
};

const getStatus = callable<[], Status>("status");
const doStart = callable<[], { ok: boolean; msg: string }>("start");
const doStop = callable<[], { ok: boolean; msg: string }>("stop");
const doRestart = callable<[], { ok: boolean; msg: string }>("restart");
const setCaption = callable<[number, number], { ok: boolean; msg?: string }>("set_caption");
const getCaption = callable<[], { size: number; position: number }>("get_caption");
const getSettings = callable<[], Settings>("get_settings");
const updateSettings = callable<[Partial<Settings>], { ok: boolean; msg?: string; settings?: Settings }>("update_settings");

function Row({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px", padding: "2px 0", gap: "8px" }}>
      <span style={{ opacity: 0.7, flexShrink: 0 }}>{label}</span>
      <span style={{ fontWeight: 600, color: color ?? "#dcdedf", textAlign: "right", wordBreak: "break-all", minWidth: 0 }}>
        {value}
      </span>
    </div>
  );
}

function Content() {
  const [st, setSt] = useState<Status | null>(null);
  const [msg, setMsg] = useState("");
  const [size, setSize] = useState(1);
  const [pos, setPos] = useState(1);
  const [cfg, setCfg] = useState<Settings>(DEFAULTS);

  const refresh = async () => {
    try {
      setSt(await getStatus());
    } catch (e: any) {
      setMsg("读取状态失败: " + (e?.message ?? e));
    }
  };

  useEffect(() => {
    refresh();
    getSettings().then((r) => {
      if (r) {
        setCfg({
          ...DEFAULTS,
          ...r,
          channels: { ...DEFAULTS.channels, ...(r.channels ?? {}) },
          panels: { ...DEFAULTS.panels, ...(r.panels ?? {}) },
        });
      }
    }).catch(() => {});
    getCaption().then((r) => {
      if (r) { setSize(r.size ?? 1); setPos(r.position ?? 1); }
    }).catch(() => {});
    const t = setInterval(refresh, 3000);
    return () => clearInterval(t);
  }, []);

  const patch = async (p: Partial<Settings>) => {
    setCfg((c) => ({
      ...c,
      ...p,
      channels: { ...c.channels, ...(p.channels ?? {}) },
      panels: { ...c.panels, ...(p.panels ?? {}) },
    }));
    try {
      const r = await updateSettings(p);
      if (r?.ok && r.settings) {
        setCfg({
          ...DEFAULTS,
          ...r.settings,
          channels: { ...DEFAULTS.channels, ...(r.settings.channels ?? {}) },
          panels: { ...DEFAULTS.panels, ...(r.settings.panels ?? {}) },
        });
      } else if (!r?.ok) {
        setMsg(r?.msg ?? "设置保存失败");
      }
    } catch (e: any) {
      setMsg("设置保存失败: " + (e?.message ?? e));
    }
  };

  const onStart = async () => {
    try {
      const r = await doStart();
      setMsg(r?.msg ?? "");
    } catch (e: any) {
      setMsg("启动失败: " + (e?.message ?? e));
    }
    refresh();
  };
  const onStop = async () => {
    try {
      const r = await doStop();
      setMsg(r?.msg ?? "");
    } catch (e: any) {
      setMsg("停止失败: " + (e?.message ?? e));
    }
    refresh();
  };
  const onRestart = async () => {
    try {
      const r = await doRestart();
      setMsg(r?.msg ?? "");
    } catch (e: any) {
      setMsg("重启失败: " + (e?.message ?? e));
    }
    refresh();
  };

  const opTimer = useRef<any>(null);
  const patchOpacity = (v: number) => {
    setCfg((c) => ({ ...c, police_opacity: v }));
    if (opTimer.current) clearTimeout(opTimer.current);
    opTimer.current = setTimeout(() => patch({ police_opacity: v }), 300);
  };

  const offset = cfg.offset_ms || 0;
  const offsetText = offset === 0 ? "0" : (offset > 0 ? "+" : "") + (offset / 1000).toFixed(1) + "s";

  return (
    <>
      <PanelSection title="GameSub 字幕">
        <PanelSectionRow>
          <Row label="插件版本" value="0.5.5" />
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="状态" value={st?.running ? "运行中" : "已停止"} color={st?.running ? "#4caf50" : "#9e9e9e"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="PeaSyo 端口" value={st?.cdp ? "已开启" : "未开启"} color={st?.cdp ? "#4caf50" : "#ff9800"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="HUD" value={st?.inject ? "运行中" : "未运行"} color={st?.inject ? "#4caf50" : "#9e9e9e"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="采集" value={st?.sink ?? "—"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="运行时长" value={st?.uptime || "—"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="资源/环境" value={st?.resources && st?.venv ? "就绪" : "缺失"} color={st?.resources && st?.venv ? "#4caf50" : "#f44336"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onStart} disabled={!!st?.running && !!st?.inject}>启动字幕</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onStop} disabled={!st?.running && !st?.inject}>停止字幕</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onRestart}>重启</ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="频道字幕">
        <PanelSectionRow>
          <ToggleField
            label="电台 / 播客"
            checked={cfg.channels.radio}
            onChange={(v: boolean) => patch({ channels: { ...cfg.channels, radio: v } })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="路人 NPC"
            description="电台或音乐在场时自动让位"
            checked={cfg.channels.npc}
            onChange={(v: boolean) => patch({ channels: { ...cfg.channels, npc: v } })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="音乐歌词"
            checked={cfg.channels.music}
            onChange={(v: boolean) => patch({ channels: { ...cfg.channels, music: v } })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="警用电台"
            checked={cfg.channels.police}
            onChange={(v: boolean) => patch({ channels: { ...cfg.channels, police: v } })}
          />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="顶部字幕">
        <PanelSectionRow>
          <ToggleField
            label="顶部字幕"
            description="关闭后顶部完全不显示字幕"
            checked={cfg.top_caption}
            onChange={(v: boolean) => patch({ top_caption: v })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="顶部显示路人"
            description="默认显示；关闭后顶部只显示电台/播客，警情在左、歌词在右"
            checked={cfg.top_npc}
            onChange={(v: boolean) => patch({ top_npc: v })}
          />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="字幕语言与时间">
        <PanelSectionRow>
          <Row label="语言" value={["中文优先", "仅原文", "双语"][cfg.lang] ?? "中文优先"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => patch({ lang: (cfg.lang + 1) % 3 })}
          >
            切换语言模式
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="时间微调" value={offsetText} color={offset === 0 ? "#dcdedf" : "#81d4fa"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => patch({ offset_ms: Math.min(5000, offset + 100) })}
          >
            提前 0.1 秒
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => patch({ offset_ms: Math.max(-5000, offset - 100) })}
          >
            延后 0.1 秒
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => patch({ offset_ms: 0 })}>
            复位时间微调
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="NPC 模式" value={cfg.npc_mode === "completion" ? "补全模式" : "精确匹配"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() => patch({ npc_mode: cfg.npc_mode === "completion" ? "precision" : "completion" })}
          >
            切换 NPC 模式
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="警情显示">
        <PanelSectionRow>
          <SliderField
            label="警情窗口透明度"
            description="警情卡、警频字幕栈、支援提示的背景"
            value={cfg.police_opacity}
            min={0}
            max={100}
            step={5}
            showValue
            valueSuffix="%"
            onChange={patchOpacity}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="详细信息"
            description="载具、位置、外观、衣着、威胁、嫌疑"
            checked={cfg.police_detail}
            onChange={(v: boolean) => patch({ police_detail: v })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="支援 / 路障"
            description="调派、到场、路障等动态标识"
            checked={cfg.support}
            onChange={(v: boolean) => patch({ support: v })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="警频三路字幕栈"
            description="同时显示最近 3 条警频，各自到期"
            checked={cfg.police_stack}
            onChange={(v: boolean) => patch({ police_stack: v })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="警情卡（左上）"
            description="状态、事实年龄、调度播报"
            checked={cfg.panels.police}
            onChange={(v: boolean) => patch({ panels: { ...cfg.panels, police: v } })}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="滚动歌词（右侧）"
            description="歌名/歌手 + 上/中/下三行歌词"
            checked={cfg.panels.music}
            onChange={(v: boolean) => patch({ panels: { ...cfg.panels, music: v } })}
          />
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="字幕样式">
        <PanelSectionRow>
          <Row label="字号" value={["小", "中", "大"][size] ?? "中"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={async () => { const n = (size + 1) % 3; const r = await setCaption(n, pos); if (r?.ok) setSize(n); else setMsg(r?.msg ?? "切换失败"); }}>
            切换字号
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <Row label="位置" value={["底部", "顶部", "中下"][pos] ?? "底部"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={async () => { const n = (pos + 1) % 3; const r = await setCaption(size, n); if (r?.ok) setPos(n); else setMsg(r?.msg ?? "切换失败"); }}>
            切换位置
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      {st?.error && (
        <PanelSection>
          <PanelSectionRow>
            <div style={{ color: "#ffb74d", fontSize: "11px", width: "100%", wordBreak: "break-all" }}>{st.error}</div>
          </PanelSectionRow>
        </PanelSection>
      )}
      {msg && (
        <PanelSection>
          <PanelSectionRow>
            <div style={{ color: "#81d4fa", fontSize: "11px", width: "100%", wordBreak: "break-all" }}>{msg}</div>
          </PanelSectionRow>
        </PanelSection>
      )}
    </>
  );
}

export default definePlugin(() => ({
  title: <div className={staticClasses.Title}>GameSub 字幕</div>,
  content: <Content />,
  icon: <FaClosedCaptioning />,
  onDismount() {},
}));
