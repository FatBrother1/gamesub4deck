import {
  definePlugin,
  PanelSection,
  PanelSectionRow,
  ButtonItem,
  ToggleField,
  staticClasses,
} from "@decky/ui";
import { callable } from "@decky/api";
import { FaClosedCaptioning } from "react-icons/fa";
import React, { useEffect, useState } from "react";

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

const getStatus = callable<[], Status>("status");
const doStart = callable<[], { ok: boolean; msg: string }>("start");
const doStop = callable<[], { ok: boolean; msg: string }>("stop");
const doRestart = callable<[], { ok: boolean; msg: string }>("restart");
const setCaption = callable<[number, number], { ok: boolean; msg?: string }>("set_caption");
const getCaption = callable<[], { size: number; position: number }>("get_caption");
const getPanels = callable<[], { police: boolean; music: boolean }>("get_panels");
const setPanels = callable<[boolean, boolean], { ok: boolean; msg?: string }>("set_panels");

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
  const [policeOn, setPoliceOn] = useState(true);
  const [musicOn, setMusicOn] = useState(true);

  const refresh = async () => {
    try {
      setSt(await getStatus());
    } catch (e: any) {
      setMsg("读取状态失败: " + (e?.message ?? e));
    }
  };

  useEffect(() => {
    refresh();
    getPanels().then((r) => {
      if (r) { setPoliceOn(r.police !== false); setMusicOn(r.music !== false); }
    }).catch(() => {});
    getCaption().then((r) => {
      if (r) { setSize(r.size ?? 1); setPos(r.position ?? 1); }
    }).catch(() => {});
    const t = setInterval(refresh, 3000);
    return () => clearInterval(t);
  }, []);


  const onStart = async () => {
    const r = await doStart();
    setMsg(r?.msg ?? "");
    refresh();
  };
  const onStop = async () => {
    const r = await doStop();
    setMsg(r?.msg ?? "");
    refresh();
  };
  const onRestart = async () => {
    const r = await doRestart();
    setMsg(r?.msg ?? "");
    refresh();
  };

  return (
    <>
      <PanelSection title="GameSub 字幕">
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
          <ButtonItem layout="below" onClick={onStop} disabled={!st?.running}>停止字幕</ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onRestart}>重启</ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="面板">
        <PanelSectionRow>
          <ToggleField
            label="警情卡（左上）"
            description="警方状态、事实年龄、调度播报、载具"
            checked={policeOn}
            onChange={async (v: boolean) => {
              setPoliceOn(v);
              const r = await setPanels(v, musicOn);
              if (!r?.ok) { setPoliceOn(!v); setMsg(r?.msg ?? "切换失败"); }
            }}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="滚动歌词（右侧）"
            description="歌名/歌手 + 上/中/下三行歌词"
            checked={musicOn}
            onChange={async (v: boolean) => {
              setMusicOn(v);
              const r = await setPanels(policeOn, v);
              if (!r?.ok) { setMusicOn(!v); setMsg(r?.msg ?? "切换失败"); }
            }}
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
