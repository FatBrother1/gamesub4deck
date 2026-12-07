"""GameSub4Deck HUD bridge: push GameSub /state into the PeaSyo renderer via CDP.

Why push instead of the page polling /state itself:
  PeaSyo renders from app://, so fetch() to http://127.0.0.1:8765 is blocked by
  CSP/CORS. The plugin runs outside that origin, so it reads /state itself and
  pushes the caption into the page with Runtime.evaluate.

Usage:
  hud_inject.py install   # install overlay + start push loop (blocking)
  hud_inject.py remove    # remove overlay
"""
import base64
import json
import os
import socket
import struct
import sys
import time
import urllib.request

PORT = int(os.environ.get("GAMESUB_CDP_PORT", "9223"))
HUD = os.environ.get("GAMESUB_HUD_URL", "http://127.0.0.1:8765").rstrip("/")
PUSH_INTERVAL = 0.1
HOLD_SECONDS = 30.0
POLICE_SILENCE_SECONDS = 60.0  # 警频一直显示，直到 60 秒没有新警频（视为警情结束）
POLICE_HOLD_SECONDS = 90.0   # 警频字幕在句子间隙最多保持 90 秒
GAP_HOLD_SECONDS = 3.0       # 明确收到 GAP/格式变化后只保持 3 秒
POLICE_STATUS_MAX_AGE = 90.0
POLICE_STACK_MAX = 3       # 与 event_tap.MAX_POLICE_LINES 一致；5 条会挡地图
CAPTION_FILE = "/home/deck/gamesub/caption.json"
PANELS_FILE = "/home/deck/gamesub/panels.json"
SETTINGS_FILE = "/home/deck/gamesub/settings.json"
HUD_STATE_FILE = "/home/deck/gamesub/hud_state.json"
OVERLAY_VERSION = 19

SETTINGS_DEFAULTS = {
    "lang": 0,
    "offset_ms": 0,
    "npc_mode": "precision",
    "channels": {"radio": True, "npc": True, "music": True, "police": True},
    "panels": {"police": True, "music": True},
    "police_detail": True,
    "police_stack": True,
    "support": True,
    "top_caption": True,
    "top_npc": True,
    "police_opacity": 90,
}

INSTALL_JS_TEMPLATE = r"""
(() => {
  const V = __V__;
  if (window.__gamesubOverlayVersion === V && document.getElementById('__gamesub_overlay')) return 'already';
  const stale = document.getElementById('__gamesub_overlay');
  if (stale) stale.remove();
  window.__gamesubOverlayInstalled = true;
  window.__gamesubOverlayVersion = V;
  window.__gamesubKey = null;
  window.__gamesubDepSig = null;

  const root = document.createElement('div');
  root.id = '__gamesub_overlay';
  Object.assign(root.style, {
    position: 'fixed', left: '0', top: '0', width: '100vw', height: '100vh',
    pointerEvents: 'none', zIndex: '2147483647', overflow: 'hidden',
    fontFamily: "'Microsoft YaHei','PingFang SC',sans-serif",
  });

  // ---------- 字幕 ----------
  const main = document.createElement('div');
  Object.assign(main.style, {
    position: 'absolute', left: '10%', right: '10%', bottom: '5%',
    display: 'flex', flexDirection: 'column', alignItems: 'center',
    justifyContent: 'flex-end', textAlign: 'center', whiteSpace: 'pre-line',
    overflowWrap: 'anywhere', fontSize: 'min(2.5vh,1.40625vw)', lineHeight: '1.2',
    WebkitTextStroke: '.09em #141414', paintOrder: 'stroke fill',
    textShadow: '.045em .045em .045em #141414', color: '#fafafa',
  });
  const block = document.createElement('div');
  block.style.cssText = 'width:100%;box-sizing:border-box;padding:.15em';
  const line1 = document.createElement('div');
  const prefix = document.createElement('span');
  prefix.style.color = '#f38dbd';
  const zh = document.createElement('span');
  const en = document.createElement('small');
  Object.assign(en.style, { display: 'block', fontSize: '.82em', color: '#e5e5e5', marginTop: '.2em' });
  line1.appendChild(prefix); line1.appendChild(zh);
  block.appendChild(line1); block.appendChild(en);
  main.appendChild(block);

  // ---------- 左侧：警情卡 + 警频字幕栈 ----------
  const left = document.createElement('div');
  left.id = '__gamesub_police_wrap';
  Object.assign(left.style, {
    position: 'absolute', left: '2%', top: '9.5%', width: '300px',
    display: 'flex', flexDirection: 'column', gap: '6px',
    maxHeight: '80vh', overflow: 'hidden', textAlign: 'left',
  });

  const toast = document.createElement('div');
  toast.id = '__gamesub_toast';
  Object.assign(toast.style, {
    display: 'none', background: 'rgba(198,40,40,.88)', color: '#fff',
    padding: '4px 8px', borderRadius: '6px', fontSize: '12px', lineHeight: '1.35',
    boxShadow: '0 1px 4px rgba(0,0,0,.5)',
  });

  const police = document.createElement('div');
  police.id = '__gamesub_police';
  Object.assign(police.style, {
    width: '100%', boxSizing: 'border-box', padding: '10px 12px',
    background: 'rgba(8,8,8,.92)', border: '2px solid #ff5252', borderRadius: '8px',
    color: '#eee', fontSize: '13px', lineHeight: '1.4', display: 'none',
  });
  const pHead = document.createElement('div');
  pHead.style.cssText = 'display:flex;justify-content:space-between;align-items:baseline;gap:8px';
  const pTitle = document.createElement('span');
  pTitle.style.cssText = 'font-weight:700;font-size:15px;color:#fff';
  const pAge = document.createElement('span');
  pAge.style.cssText = 'opacity:.7;font-size:12px;white-space:nowrap';
  pHead.appendChild(pTitle); pHead.appendChild(pAge);
  const pStatus = document.createElement('div');
  pStatus.style.cssText = 'margin-top:2px;opacity:.72;font-size:11.5px';
  const pDispatch = document.createElement('div');
  pDispatch.style.cssText = 'margin-top:6px;color:#ffd9d9;font-size:13px';
  const pRows = document.createElement('div');
  pRows.style.cssText = 'margin-top:4px';
  const pChips = document.createElement('div');
  pChips.style.cssText = 'margin-top:6px;display:flex;flex-wrap:wrap;gap:4px';
  police.appendChild(pHead); police.appendChild(pStatus); police.appendChild(pDispatch);
  police.appendChild(pRows); police.appendChild(pChips);

  const stack = document.createElement('div');
  stack.id = '__gamesub_police_stack';
  Object.assign(stack.style, {
    display: 'none', flexDirection: 'column', gap: '4px',
  });

  left.appendChild(toast); left.appendChild(police); left.appendChild(stack);

  // ---------- 歌词（右侧） ----------
  const music = document.createElement('div');
  music.id = '__gamesub_music';
  Object.assign(music.style, {
    position: 'absolute', right: '2%', top: '22%', width: '22%', textAlign: 'right',
    color: '#fff', display: 'none', textShadow: '0 1px 3px rgba(0,0,0,.85)',
  });
  const mTitle = document.createElement('div');
  mTitle.style.cssText = 'font-size:15px;font-weight:600;opacity:.92';
  const mArtist = document.createElement('div');
  mArtist.style.cssText = 'font-size:12px;opacity:.65;margin-bottom:10px';
  const mPrev = document.createElement('div');
  mPrev.style.cssText = 'font-size:13px;opacity:.45;margin:2px 0';
  const mCur = document.createElement('div');
  mCur.style.cssText = 'font-size:16px;font-weight:600;margin:4px 0';
  const mNext = document.createElement('div');
  mNext.style.cssText = 'font-size:13px;opacity:.45;margin:2px 0';
  music.appendChild(mTitle); music.appendChild(mArtist);
  music.appendChild(mPrev); music.appendChild(mCur); music.appendChild(mNext);

  // ---------- 资源状态 ----------
  const resource = document.createElement('div');
  resource.id = '__gamesub_resource';
  Object.assign(resource.style, {
    position: 'absolute', right: '2%', bottom: '2%', display: 'none',
    padding: '4px 8px', borderRadius: '6px', background: 'rgba(0,0,0,.55)',
    color: '#ffe082', fontSize: '12px', lineHeight: '1.3', maxWidth: '46vw',
  });

  root.appendChild(main); root.appendChild(left); root.appendChild(music);
  root.appendChild(resource);
  (document.body || document.documentElement).appendChild(root);

  const fit = () => {
    block.style.fontSize = '';
    const h = main.clientHeight, nominal = parseFloat(getComputedStyle(main).fontSize);
    let ratio = 1;
    while (h && ratio > .4 && block.scrollHeight > h) {
      ratio *= Math.min(.9, h / block.scrollHeight);
      block.style.fontSize = nominal * ratio + 'px';
    }
  };

  const POLICE_STATE = {
    lost: '失去目视', visual_lost: '失去目视', visual: '目视中', tracking: '目视中',
    regained: '恢复目视', searching: '搜索中', search: '搜索中', reported: '已接到报案',
    suspected: '疑似发现', wanted: '通缉中', wanted_lost: '失去目标', unknown: '警情',
  };
  const WANTED_STATE = {
    reported: '已接报', responding: '响应中', pursuit: '追捕中', visual_lost: '失去目视',
    heat: '通缉中', heat_known: '通缉中', heat_unknown: '通缉中（特征未知）',
    inactive: '已平息',
  };
  const SEARCH_STATE = {
    active: '搜索中', ordered: '已下令搜索', requested: '请求搜索', standdown: '搜索结束',
  };
  const THREAT_STATE = { suspected: '疑似', confirmed: '确认' };
  const SUSPECT_STATE = { identified: '已确认身份', multiple: '多名嫌疑人', split: '分头逃窜' };
  const DEPLOY_STAGE = {
    requested: '已请求', ordered: '已下令', authorized: '已批准', dispatched: '已调派',
    en_route: '在途', arriving: '即将到场', on_scene: '已到场', expected: '预计到场',
    withdrawing: '撤离中', withdrawn: '已撤离', unavailable: '不可用',
    returning: '返航', refueling: '加油', deploying: '部署中', reported: '通报',
  };
  const ROLE = { dispatcher: ['调度', '#ffd180'], air_dispatch: ['空中', '#80deea'], officer: ['警员', '#90caf9'] };
  const fmtAge = (sec) => {
    if (sec == null || isNaN(sec)) return '';
    sec = Math.max(0, Math.round(sec));
    if (sec < 5) return '刚刚';
    if (sec < 60) return sec + '秒前';
    return Math.round(sec / 60) + '分钟前';
  };
  const txt = (v) => (v == null ? '' : String(v).trim());
  const first = (...vals) => {
    for (const v of vals) { const t = txt(v); if (t) return t; }
    return '';
  };
  const addRow = (label, value) => {
    if (!value) return;
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;gap:6px;font-size:12px;margin-top:2px;line-height:1.35';
    const k = document.createElement('span');
    k.textContent = label;
    k.style.cssText = 'opacity:.6;flex:0 0 3.6em;white-space:nowrap';
    const v = document.createElement('span');
    v.textContent = value;
    v.style.cssText = 'flex:1;min-width:0;word-break:break-word';
    row.appendChild(k); row.appendChild(v);
    pRows.appendChild(row);
  };

  let toastTimer = null;
  const showToast = (text) => {
    toast.textContent = text;
    toast.style.display = 'block';
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.style.display = 'none'; }, 2500);
  };

  window.__gamesubRender = (s) => {
    s = s || {};
    const lang = Number(s.lang || 0);
    const tr = txt(s.translated_text), src = txt(s.source_text);
    const hasBoth = tr && src && tr !== src;
    let primary, secondary;
    if (lang === 1) { primary = src || tr; secondary = ''; }
    else if (lang === 2) { primary = tr || src; secondary = hasBoth ? src : ''; }
    else { primary = tr || src; secondary = ''; }
    const kind = s.source_kind || '';
    const label = primary ? (
      kind === 'radio' ? (s.radio_label || '电台: ')
      : kind === 'podcast' ? (s.podcast_label || '播客: ')
      : kind === 'npc' ? '路人：'
      : kind === 'police' ? '警频：' : '') : '';
    const p = s.police || null;
    const m = s.music || null;
    const opPct = Math.max(0, Math.min(100, Number(s.police_opacity ?? 90))) / 100;
    toast.style.background = 'rgba(198,40,40,' + opPct + ')';
    const lines = Array.isArray(s.policeStack) ? s.policeStack : [];
    const res = s.resource || null;
    const resMsg = res && (res.issues || []).length
      ? '字幕资源异常：' + txt((res.issues[0] || {}).message || (res.issues[0] || {}).channel || '未知')
      : res && res.loading ? '字幕资源加载中…'
      : res && res.loaded === false ? '字幕资源未加载' : '';
    const key = JSON.stringify([s.caption_size, s.caption_position, lang, primary, secondary, label, s.top_caption,
      p ? [p, s.police_detail, s.support, Math.round(s.police_age || 0), s.police_latest, s.police_opacity] : null,
      lines.map((x) => [x.zh, x.en, x.role]),
      m ? [m.title, m.artist, m.instrumental, m.current_index, m.position_seconds,
           (m.cues || []).map((c) => [c.index, c.translation, c.original])] : null, resMsg]);
    if (key === window.__gamesubKey) return;

    // 字幕（顶部总开关）
    main.style.display = s.top_caption === false ? 'none' : 'flex';
    const size = s.caption_size ?? 1, pos = s.caption_position ?? 0;
    main.style.fontSize = size === 0 ? 'min(2.2vh,1.25vw)' : size === 2 ? 'min(4.4vh,2.5vw)' : 'min(3.2vh,1.8vw)';
    if (pos === 1) { main.style.top = '1.5%'; main.style.bottom = '70%'; main.style.justifyContent = 'flex-start'; }
    else if (pos === 2) { main.style.top = '46.8%'; main.style.bottom = '25.2%'; main.style.justifyContent = 'flex-end'; }
    else { main.style.top = ''; main.style.bottom = '5%'; main.style.justifyContent = 'flex-end'; }
    zh.textContent = primary; en.textContent = secondary; prefix.textContent = label;
    prefix.style.color = kind === 'npc' ? '#aed581' : kind === 'police' ? '#ff8a80' : '#f38dbd';
    fit();

    // 警情卡
    if (p) {
      const v = p.visual || {}, w = p.wantedStyle || {}, wp = p.wantedPhase || {}, se = p.search || {};
      const raw = v.state || w.state || wp.state || '';
      pTitle.textContent = POLICE_STATE[raw] || WANTED_STATE[raw] || SEARCH_STATE[se.state] || raw || '警情';
      pAge.textContent = fmtAge(s.police_age);
      const extra = [];
      if (v.state && (w.state || wp.state)) extra.push(WANTED_STATE[w.state] || WANTED_STATE[wp.state] || '');
      if (se.state) extra.push(SEARCH_STATE[se.state] || '');
      if (w.traitsKnown === false) extra.push('特征未知');
      pStatus.textContent = extra.filter(Boolean).join(' · ');
      pStatus.style.display = pStatus.textContent ? 'block' : 'none';

      const rep = p.lastReport || {};
      const latest = s.police_latest || null;
      pDispatch.textContent = latest
        ? first(latest.zh, latest.en)
        : first(rep.meaning_zh, rep.utterance_en);
      pDispatch.style.display = pDispatch.textContent ? 'block' : 'none';

      pRows.innerHTML = '';
      if (s.police_detail !== false) {
        const mob = p.mobility || {};
        addRow('载具', first(mob.description, [mob.colorLabel, mob.vehicleClass, mob.model].filter(Boolean).join(' ')));
        const loc = p.displayLocation || p.location || {};
        addRow('位置', loc.place);
        const looks = [];
        if ((p.appearance || {}).description) looks.push(p.appearance.description);
        for (const person of p.appearances || []) {
          if (person && person.description) {
            const tag = person.subjectId === 'suspect_b' ? 'B：' : person.subjectId === 'suspect_a' ? 'A：' : '';
            looks.push(tag + person.description);
          }
        }
        addRow('外观', looks.join('；'));
        const clothes = [];
        for (const person of p.clothing || []) {
          const parts = [];
          for (const part of Object.values(person.parts || {})) {
            const t = first(part.description, part.type);
            if (t) parts.push(t);
          }
          if (parts.length) {
            const tag = person.subjectId === 'suspect_b' ? 'B：' : person.subjectId === 'suspect_a' ? 'A：' : '';
            clothes.push(tag + parts.join('，'));
          }
        }
        addRow('衣着', clothes.join('；'));
        const threat = p.threat || {};
        addRow('威胁', first(threat.description, threat.label, threat.level,
          THREAT_STATE[threat.certainty] || ''));
        const sus = p.suspects || {};
        if (sus.state) addRow('嫌疑', (SUSPECT_STATE[sus.state] || sus.state) + (sus.count ? '（' + sus.count + '）' : ''));
        const major = p.majorEvent || {};
        addRow('重点', first(major.label, major.description));
      }
      pRows.style.display = pRows.childElementCount ? 'block' : 'none';

      // 支援/路障 chips（独立短时显示；新单位 2.5 秒提示）
      pChips.innerHTML = '';
      const chips = [];
      if (s.support !== false) {
        for (const dep of p.deployments || []) {
          const stage = DEPLOY_STAGE[dep.stage] || txt(dep.stage);
          const text = first(dep.label, dep.unit, '单位');
          const key = text + '|' + stage + '|' + txt(dep.updatedAt);
          chips.push({ key, text, stage });
        }
        const notice = p.deploymentNotice;
        if (notice && !chips.some((c) => c.text === first(notice.label, notice.unit, '单位'))) {
          chips.push({ key: 'notice|' + first(notice.label, notice.unit, '单位'),
                       text: first(notice.label, notice.unit, '单位'), stage: DEPLOY_STAGE[notice.stage] || '' });
        }
      }
      for (const chip of chips) {
        const el = document.createElement('span');
        el.textContent = chip.text + (chip.stage ? ' · ' + chip.stage : '');
        el.style.cssText = 'font-size:11.5px;padding:2px 6px;border-radius:4px;' +
          'background:rgba(198,40,40,.30);border:1px solid rgba(255,138,128,.65);white-space:nowrap';
        pChips.appendChild(el);
      }
      pChips.style.display = chips.length ? 'flex' : 'none';
      const depSig = JSON.stringify(chips.map((c) => c.key));
      if (window.__gamesubDepSig !== null && depSig !== window.__gamesubDepSig && chips.length) {
        let prev = [];
        try { prev = JSON.parse(window.__gamesubDepSig || '[]'); } catch (e) { prev = []; }
        const fresh = chips.find((c) => !prev.includes(c.key));
        if (fresh) showToast('支援：' + fresh.text + (fresh.stage ? ' ' + fresh.stage : ''));
      }
      window.__gamesubDepSig = depSig;

      police.style.display = 'block';
      police.style.background = 'rgba(8,8,8,' + opPct + ')';
      const lost = String(raw).indexOf('lost') >= 0;
      const searching = se.state === 'active' || se.state === 'ordered' || raw === 'searching';
      police.style.borderColor = lost ? '#ff5252' : searching ? '#ffb74d' : '#c9c9c9';
      police.style.borderStyle = lost ? 'solid' : searching ? 'solid' : 'dashed';
    } else {
      police.style.display = 'none';
      window.__gamesubDepSig = null;
    }

    // 警频字幕栈（最多 5 条，最新在上；到期由 Python 侧维护）
    stack.innerHTML = '';
    if (s.police_stack !== false && lines.length) {
      for (const item of lines.slice().reverse()) {
        const plate = document.createElement('div');
        plate.style.cssText = 'background:rgba(8,8,8,' + opPct + ');border-left:3px solid #ff8a80;' +
          'border-radius:4px;padding:4px 8px;color:#fff;font-size:12.5px;line-height:1.35;' +
          'text-shadow:0 1px 2px rgba(0,0,0,.8)';
        const role = ROLE[item.role] || ['警频', '#ff8a80'];
        const head = document.createElement('div');
        head.style.cssText = 'font-size:10.5px;opacity:.9;color:' + role[1] + ';margin-bottom:1px';
        head.textContent = role[0];
        const body = document.createElement('div');
        body.textContent = txt(item.zh) || txt(item.en);
        plate.appendChild(head); plate.appendChild(body);
        if (item.zh && item.en && item.en !== item.zh) {
          const sub = document.createElement('div');
          sub.style.cssText = 'font-size:11px;opacity:.65;margin-top:1px';
          sub.textContent = item.en;
          plate.appendChild(sub);
        }
        stack.appendChild(plate);
      }
      stack.style.display = 'flex';
    } else {
      stack.style.display = 'none';
    }

    // 歌词
    if (m && ((m.cues || []).length || m.instrumental)) {
      const cues = (m.cues || []).slice().sort((a, b) => a.index - b.index);
      let cur = cues.findIndex((c) => c.index === m.current_index);
      if (cur < 0) {
        const psec = Number(m.position_seconds || 0);
        cur = cues.findIndex((c) => psec >= (c.start_seconds || 0) && psec < (c.end_seconds || 1e9));
        if (cur < 0) cur = 0;
      }
      const cueText = (c) => c ? txt(c.translation || c.original) : '';
      mTitle.textContent = m.title || '';
      mArtist.textContent = m.artist || '';
      mPrev.textContent = cueText(cues[cur - 1]);
      mCur.textContent = m.instrumental ? '纯音乐' : cueText(cues[cur]);
      mNext.textContent = cueText(cues[cur + 1]);
      music.style.display = 'block';
    } else {
      music.style.display = 'none';
    }

    // 资源状态
    if (resMsg) {
      resource.textContent = resMsg;
      resource.style.display = 'block';
      resource.style.color = res && (res.issues || []).length ? '#ff8a80' : '#ffe082';
    } else {
      resource.style.display = 'none';
    }
    window.__gamesubKey = key;
  };
  new ResizeObserver(fit).observe(main);
  return 'installed';
})()
"""

INSTALL_JS = INSTALL_JS_TEMPLATE.replace("__V__", str(OVERLAY_VERSION))

REMOVE_JS = ("(()=>{const e=document.getElementById('__gamesub_overlay');"
             "if(e)e.remove();window.__gamesubOverlayInstalled=false;"
             "window.__gamesubRender=null;window.__gamesubKey=null;"
             "window.__gamesubDepSig=null;return 'removed'})()")


def pick_page(port=PORT):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5) as r:
        pages = [t for t in json.load(r) if t.get("type") == "page"]
    if not pages:
        raise RuntimeError("no page target")
    # 优先串流页，避免注入到隐藏窗口
    for t in pages:
        if "webStream" in (t.get("url") or ""):
            return t
    return pages[0]


class CDP:
    def __init__(self, port=PORT):
        self.target = pick_page(port)
        u = self.target["webSocketDebuggerUrl"].split("://", 1)[1]
        hostport, path = u.split("/", 1)
        path = "/" + path
        host, p = hostport.split(":")
        self.sock = socket.create_connection((host, int(p)), timeout=5)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET {path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\n"
                           f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                           f"Sec-WebSocket-Version: 13\r\n\r\n").encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise EOFError("devtools closed during handshake")
            buf += chunk
        if b" 101 " not in buf.split(b"\r\n", 1)[0]:
            raise RuntimeError("devtools handshake failed")
        self.pend = buf.split(b"\r\n\r\n", 1)[1]
        self.mid = 0

    def _send(self, obj):
        p = json.dumps(obj).encode()
        m = os.urandom(4)
        n = len(p)
        h = bytes([0x81])
        if n < 126:
            h += bytes([0x80 | n])
        elif n < 65536:
            h += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            h += bytes([0x80 | 127]) + struct.pack(">Q", n)
        self.sock.sendall(h + m + bytes(p[i] ^ m[i % 4] for i in range(n)))

    def _rx(self, n):
        b = b""
        while len(b) < n:
            if self.pend:
                t = self.pend[: n - len(b)]
                self.pend = self.pend[len(t):]
                b += t
                if len(b) == n:
                    return b
            c = self.sock.recv(n - len(b))
            if not c:
                raise EOFError
            b += c
        return b

    def _recv(self):
        b0, b1 = self._rx(2)
        ln = b1 & 0x7F
        if ln == 126:
            ln = struct.unpack(">H", self._rx(2))[0]
        elif ln == 127:
            ln = struct.unpack(">Q", self._rx(8))[0]
        mask = self._rx(4) if (b1 >> 7) & 1 else None
        d = self._rx(ln)
        if mask:
            d = bytes(d[i] ^ mask[i % 4] for i in range(ln))
        return b0 & 0x0F, d

    def evaluate(self, expr, timeout=5.0):
        self.mid += 1
        mid = self.mid
        self._send({"id": mid, "method": "Runtime.evaluate",
                    "params": {"expression": expr, "returnByValue": True}})
        t0 = time.time()
        self.sock.settimeout(timeout)
        while time.time() - t0 < timeout:
            try:
                op, d = self._recv()
            except socket.timeout:
                break
            if op != 1:
                continue
            j = json.loads(d)
            if j.get("id") == mid:
                return j.get("result", {}).get("result", {}).get("value")
        return None

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def read_state():
    try:
        with urllib.request.urlopen(f"{HUD}/state", timeout=1) as r:
            return json.load(r)
    except Exception:  # noqa: BLE001
        return {}


def install():
    c = CDP()
    print(c.evaluate(INSTALL_JS))
    c.close()


def remove():
    c = CDP()
    print(c.evaluate(REMOVE_JS))
    c.close()


def read_hud_state():
    try:
        with open(HUD_STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


_last_settings = None


def read_settings():
    global _last_settings
    d = {}
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            raise ValueError("settings must be an object")
    except (OSError, ValueError, TypeError):
        if _last_settings is not None:
            return dict(_last_settings)
        d = {}
    if "panels" not in d:
        try:
            with open(PANELS_FILE, encoding="utf-8") as f:
                d["panels"] = json.load(f)
        except (OSError, ValueError, TypeError):
            pass
    out = dict(SETTINGS_DEFAULTS)
    out.update({k: v for k, v in d.items() if k in SETTINGS_DEFAULTS})
    for key in ("channels", "panels"):
        merged = dict(SETTINGS_DEFAULTS[key])
        if isinstance(d.get(key), dict):
            merged.update({k: bool(v) for k, v in d[key].items() if k in merged})
        out[key] = merged
    try:
        out["lang"] = int(out.get("lang", 0)) % 3
    except (TypeError, ValueError):
        out["lang"] = 0
    try:
        out["offset_ms"] = max(-5000, min(5000, int(out.get("offset_ms", 0))))
    except (TypeError, ValueError):
        out["offset_ms"] = 0
    if out.get("npc_mode") not in ("precision", "completion"):
        out["npc_mode"] = "precision"
    for key in ("police_detail", "police_stack", "support", "top_caption", "top_npc"):
        out[key] = bool(out.get(key))
    try:
        out["police_opacity"] = max(0, min(100, int(out.get("police_opacity", 90))))
    except (TypeError, ValueError):
        out["police_opacity"] = 90
    _last_settings = out
    return out


def read_caption():
    try:
        with open(CAPTION_FILE, encoding="utf-8") as f:
            cap = json.load(f)
        if not isinstance(cap, dict):
            raise ValueError("caption must be an object")
        return int(cap.get("size", 1)), int(cap.get("position", 1))
    except (OSError, ValueError, TypeError, AttributeError):
        return 1, 1


def _kind(value):
    s = str(value or "").lower()
    if s.startswith("police"):
        return "police"
    if s.startswith("radio") or s.startswith("podcast"):
        return "radio"
    if s.startswith("npc"):
        return "npc"
    if s.startswith("music"):
        return "music"
    return ""


def _display_kind(value):
    s = str(value or "").lower()
    if s.startswith("podcast"):
        return "podcast"
    return _kind(value)


def _clear_caption(state):
    out = dict(state)
    out["translated_text"] = ""
    out["source_text"] = ""
    out["source_kind"] = ""
    out["channels"] = []
    return out


def filter_caption(state, channels_cfg, music_active, radio_recent):
    """按频道开关过滤字幕；电台/音乐在场时路人让位。"""
    channels = state.get("channels") or []
    if channels:
        kept = []
        for ch in channels:
            if not isinstance(ch, dict):
                continue
            kind = _kind(ch.get("channel")) or _kind(ch.get("source_kind"))
            dkind = _display_kind(ch.get("channel")) or _display_kind(ch.get("source_kind"))
            if kind and not channels_cfg.get(kind, True):
                continue
            kept.append((ch, kind, dkind))
        if not kept:
            return _clear_caption(state), set()
        kinds = {k for _, k, _ in kept if k}
        if "npc" in kinds and ("radio" in kinds or "music" in kinds):
            kept = [(ch, k, dk) for ch, k, dk in kept if k != "npc"]
            kinds.discard("npc")
        if kinds == {"npc"} and (music_active or radio_recent):
            return _clear_caption(state), set()
        if not kept:
            return _clear_caption(state), set()
        dkinds = {dk for _, _, dk in kept if dk}
        zh = "\n".join(t for ch, _, _ in kept
                       for t in [str(ch.get("translated_text") or ch.get("translation") or "").strip()] if t)
        src = "\n".join(t for ch, _, _ in kept
                        for t in [str(ch.get("source_text") or ch.get("source") or "").strip()] if t)
        out = dict(state)
        out["translated_text"] = zh
        out["source_text"] = src
        out["source_kind"] = next(iter(dkinds)) if len(dkinds) == 1 else ("mixed" if dkinds else "")
        out["channels"] = [ch for ch, _, _ in kept]
        return out, kinds

    kind = _kind(state.get("source_kind"))
    if kind and not channels_cfg.get(kind, True):
        return _clear_caption(state), set()
    if kind == "npc" and (music_active or radio_recent):
        return _clear_caption(state), set()
    return state, ({kind} if kind else set())


def filter_top(state, top_caption, top_npc):
    """顶部只保留电台/播客（可选路人）；警情走左侧、歌词走右侧。"""
    if not top_caption:
        return _clear_caption(state), set()
    channels = state.get("channels") or []
    if channels:
        kept = []
        for ch in channels:
            if not isinstance(ch, dict):
                continue
            kind = _kind(ch.get("channel")) or _kind(ch.get("source_kind"))
            dkind = _display_kind(ch.get("channel")) or _display_kind(ch.get("source_kind"))
            if kind == "radio" or (kind == "npc" and top_npc):
                kept.append((ch, kind, dkind))
        if not kept:
            return _clear_caption(state), set()
        kinds = {k for _, k, _ in kept if k}
        dkinds = {dk for _, _, dk in kept if dk}
        zh = "\n".join(t for ch, _, _ in kept
                       for t in [str(ch.get("translated_text") or ch.get("translation") or "").strip()] if t)
        src = "\n".join(t for ch, _, _ in kept
                        for t in [str(ch.get("source_text") or ch.get("source") or "").strip()] if t)
        out = dict(state)
        out["translated_text"] = zh
        out["source_text"] = src
        out["source_kind"] = next(iter(dkinds)) if len(dkinds) == 1 else ("mixed" if dkinds else "")
        out["channels"] = [ch for ch, _, _ in kept]
        return out, kinds
    kind = _kind(state.get("source_kind"))
    if kind == "radio" or (kind == "npc" and top_npc):
        return state, {kind}
    return _clear_caption(state), set()


def _police_only(state):
    """如果这条字幕里有警频通道，只保留警频文本；否则返回 None。

    worker 会把同时匹配的警频+音乐合并成 source_kind='mixed'，文本用换行拼接，
    所以不能只看 source_kind，要查 channels / audio_id。
    """
    channels = state.get("channels") or []
    police = []
    for ch in channels:
        if not isinstance(ch, dict):
            continue
        cid = str(ch.get("channel") or "")
        kind = str(ch.get("source_kind") or "")
        if cid.startswith("police") or kind == "police":
            police.append(ch)
    if not police:
        # 兜底：没有 channels 时看 audio_id
        audio_id = str(state.get("audio_id") or "")
        if '"police' not in audio_id and state.get("source_kind") != "police":
            return None
    trans = [str(c.get("translated_text") or c.get("translation") or "").strip() for c in police]
    src = [str(c.get("source_text") or c.get("source") or "").strip() for c in police]
    trans = [t for t in trans if t]
    src = [t for t in src if t]
    if not trans and not src:
        return None
    out = dict(state)
    out["translated_text"] = "\n".join(trans)
    out["source_text"] = "\n".join(src)
    out["source_kind"] = "police"
    out["channels"] = police
    return out


def push_loop():
    """Keep overlay installed on whatever page PeaSyo shows, and push captions."""
    cdp = None
    last_target_id = None
    last_payload = None
    last_text_at = 0.0
    police_payload = None
    police_until = 0.0
    last_clear_at = 0.0
    gap_since = 0.0
    last_radio_at = 0.0
    last_offset = None
    last_npc_mode = None
    while True:
        try:
            if cdp is None:
                cdp = CDP()
                last_target_id = cdp.target.get("id")
                last_payload = None          # 新连接不沿用旧字幕
                cdp.evaluate(INSTALL_JS)

            # 目标页变化（跳转/新窗口）→ 重连并按需重装
            cur = pick_page(PORT)
            if cur.get("id") != last_target_id:
                cdp.close()
                cdp = CDP()
                last_target_id = cdp.target.get("id")
                last_payload = None
                cdp.evaluate(INSTALL_JS)

            settings = read_settings()
            chans = settings["channels"]
            now = time.monotonic()
            # 时间微调 / NPC 模式变化会让 worker 清空当前句，HUD 不能继续 hold 旧句
            if last_offset is None:
                last_offset, last_npc_mode = settings["offset_ms"], settings["npc_mode"]
            elif (settings["offset_ms"] != last_offset
                  or settings["npc_mode"] != last_npc_mode):
                last_offset, last_npc_mode = settings["offset_ms"], settings["npc_mode"]
                last_payload = None
                last_text_at = 0.0

            state = read_state()
            size, pos = read_caption()
            state["caption_size"] = size
            state["caption_position"] = pos
            state["lang"] = settings["lang"]
            state["police_detail"] = settings["police_detail"]
            state["police_stack"] = settings["police_stack"]
            state["support"] = settings["support"]
            state["top_caption"] = settings["top_caption"]
            state["top_npc"] = settings["top_npc"]
            state["police_opacity"] = settings["police_opacity"]

            hs = read_hud_state()
            # 事件驱动清除：RESET/QUIT/EOF 立即丢弃保持；GAP/格式变化只保留 3 秒
            clear_at = float(hs.get("clear_at") or 0)
            reason = str(hs.get("clear_reason") or "")
            if clear_at > last_clear_at:
                last_clear_at = clear_at
                if reason in ("reset", "quit", "eof"):
                    last_payload = None
                    police_payload = None
                    police_until = 0.0
                    last_text_at = 0.0
                    gap_since = 0.0
                elif reason in ("gap", "stale_pcm", "audio_format"):
                    gap_since = now

            # 音乐：present 用于判断路人让位；panel 控制右侧歌词是否显示
            music_present = hs.get("music") if chans["music"] else None
            if isinstance(music_present, dict) and music_present.get("visible") is False:
                music_present = None
            if music_present is not None and time.time() - float(hs.get("music_at") or 0) > 20:
                music_present = None
            music_panel = music_present if settings["panels"]["music"] else None
            if music_panel is not None:
                state["music"] = music_panel

            # 频道开关 + 路人让位
            radio_recent = bool(last_radio_at and now - last_radio_at < 20)
            state, kinds = filter_caption(state, chans, music_present is not None, radio_recent)
            has_text = bool(state.get("translated_text") or state.get("source_text"))
            if has_text and "radio" in kinds:
                last_radio_at = now

            # 顶部只保留电台/播客（可选路人）；警情在左侧，歌词在右侧
            state, top_kinds = filter_top(state, settings["top_caption"], settings["top_npc"])
            has_text = bool(state.get("translated_text") or state.get("source_text"))

            # 句子间隙保持上一条，避免闪烁；RESET/GAP 由上面的 clear 事件精确截断。
            # 注意：警情/歌词出现在当前快照时不能清掉电台 hold——警情走左侧、
            # 歌词走右侧，顶部电台上一句应继续保留到 30 秒，否则一进歌曲/警情
            # 顶部字幕就立刻消失，看起来“时有时无”。
            if has_text:
                last_payload = dict(state)
                last_text_at = now
                gap_since = 0.0
            elif last_payload is not None:
                # 保持中的那条如果已被用户关掉频道，或路人该让位，就立即丢弃
                lp_kind = _kind(last_payload.get("source_kind"))
                if lp_kind not in ("radio", "npc"):
                    last_payload = None
                elif lp_kind and not chans.get(lp_kind, True):
                    last_payload = None
                elif lp_kind == "npc" and not settings["top_npc"]:
                    last_payload = None
                elif lp_kind == "npc" and (music_present is not None or radio_recent):
                    last_payload = None
            if not has_text and last_payload is not None:
                if not settings["top_caption"]:
                    last_payload = None
                elif (now - last_text_at < HOLD_SECONDS
                      and (not gap_since or now - gap_since < GAP_HOLD_SECONDS)):
                    hold = dict(last_payload)
                    hold["caption_size"] = state.get("caption_size", hold.get("caption_size", 1))
                    hold["caption_position"] = state.get("caption_position", hold.get("caption_position", 1))
                    hold["lang"] = settings["lang"]
                    # hold 不能冻结设置开关，否则关顶部/详情/支援在 30 秒内不生效
                    for key in ("top_caption", "top_npc", "police_detail",
                                "police_stack", "support"):
                        hold[key] = settings[key]
                    state = hold

            # 警情卡/警频栈：先算“最新信息时间”，再决定卡片是否新鲜
            now_wall = time.time()
            report_at = float(hs.get("police_report_at") or 0)
            changed_at = float(hs.get("police_changed_at") or 0)
            latest_at = report_at
            for item in hs.get("police_lines") or []:
                if not isinstance(item, dict):
                    continue
                if float(item.get("until") or 0) > now_wall and item.get("at"):
                    latest_at = max(latest_at, float(item["at"]))
            # “X秒前”按最后一条通报/字幕算；存活判断还要算上任意 status 更新
            # （部署、威胁、翻译细化等更新不会改 lastReport.updatedAt）。
            police_age = max(0.0, now_wall - latest_at)
            activity_at = max(latest_at, changed_at)
            raw_police = hs.get("police") or {}
            police_fresh = bool(raw_police) and (now_wall - activity_at) <= POLICE_STATUS_MAX_AGE

            police = raw_police if (chans["police"] and settings["panels"]["police"]
                                    and police_fresh) else None
            if police:
                state["police"] = police
                state["police_age"] = police_age

            # 警频三路字幕栈（event_tap 已按到达时间维护，最多 3 条）
            if chans["police"]:
                lines = hs.get("police_lines") or []
                stack = []
                for item in lines[-POLICE_STACK_MAX:]:
                    if not isinstance(item, dict):
                        continue
                    ttl = float(item.get("until") or 0) - now_wall
                    if ttl <= 0:
                        continue
                    stack.append({"zh": item.get("zh") or "", "en": item.get("en") or "",
                                  "role": item.get("role") or "", "ttl": round(ttl, 1),
                                  "age": max(0.0, now_wall - float(item.get("at") or now_wall))})
                # 有些警情 status 更新没有对应的 caption 事件（例如部署/计划类通报），
                # 此时用 lastReport 兜底；只在卡片仍新鲜时兜底，避免永久挂旧句。
                if not stack and police_fresh:
                    rep = raw_police.get("lastReport") or {}
                    zh = str(rep.get("meaning_zh") or "").strip()
                    en = str(rep.get("utterance_en") or "").strip()
                    if zh or en:
                        stack.append({"zh": zh, "en": en,
                                      "role": rep.get("speaker_role") or "", "ttl": 0,
                                      "age": police_age})
                if stack:
                    if settings["police_stack"]:
                        state["policeStack"] = stack
                    latest = stack[-1]
                    # 卡片主行取“最新信息”：字幕行和 status.lastReport 谁更新用谁
                    rep = raw_police.get("lastReport") or {}
                    line_at = now_wall - float(latest.get("age") or 0)
                    if report_at > line_at:
                        zh = str(rep.get("meaning_zh") or "").strip()
                        en = str(rep.get("utterance_en") or "").strip()
                        if zh or en:
                            latest = {"zh": zh, "en": en,
                                      "role": rep.get("speaker_role") or ""}
                    state["police_latest"] = {"zh": latest.get("zh") or "",
                                              "en": latest.get("en") or "",
                                              "role": latest.get("role") or ""}

            # 资源状态
            res = hs.get("resource")
            if isinstance(res, dict):
                state["resource"] = res

            payload = json.dumps(state, ensure_ascii=False)
            # None = 超时/连接异常，交给外层重连；False = 元素缺失，重装
            present = cdp.evaluate("!!document.getElementById('__gamesub_overlay')")
            if present is None:
                raise RuntimeError("cdp evaluate timeout")
            if present is False:
                cdp.evaluate(INSTALL_JS)
            cdp.evaluate(f"window.__gamesubRender && window.__gamesubRender({payload})")
        except (OSError, EOFError, RuntimeError, ValueError, KeyError, TypeError,
                NameError, AttributeError, IndexError, struct.error):
            try:
                if cdp:
                    cdp.close()
            except Exception:  # noqa: BLE001
                pass
            cdp = None
            time.sleep(1.0)
        time.sleep(PUSH_INTERVAL)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "install"
    if cmd == "install":
        install()
    elif cmd == "remove":
        remove()
    elif cmd == "push":
        push_loop()
    else:
        print(f"unknown command: {cmd}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
