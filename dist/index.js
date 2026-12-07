const manifest = {"name":"GameSub4Deck"};
const API_VERSION = 3;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) {
    throw new Error('[@decky/api]: Failed to connect to the loader as as the loader API was not initialized. This is likely a bug in Decky Loader.');
}
let api;
try {
    api = internalAPIConnection.connect(API_VERSION, manifest.name);
}
catch {
    api = internalAPIConnection.connect(1, manifest.name);
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version 1. Some features may not work.`);
}
if (api._version != API_VERSION) {
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version ${api._version}. Some features may not work.`);
}
const callable = api.callable;

var DefaultContext = {
  color: undefined,
  size: undefined,
  className: undefined,
  style: undefined,
  attr: undefined
};
var IconContext = SP_REACT.createContext && /*#__PURE__*/SP_REACT.createContext(DefaultContext);

var _excluded = ["attr", "size", "title"];
function _objectWithoutProperties(e, t) { if (null == e) return {}; var o, r, i = _objectWithoutPropertiesLoose(e, t); if (Object.getOwnPropertySymbols) { var n = Object.getOwnPropertySymbols(e); for (r = 0; r < n.length; r++) o = n[r], -1 === t.indexOf(o) && {}.propertyIsEnumerable.call(e, o) && (i[o] = e[o]); } return i; }
function _objectWithoutPropertiesLoose(r, e) { if (null == r) return {}; var t = {}; for (var n in r) if ({}.hasOwnProperty.call(r, n)) { if (-1 !== e.indexOf(n)) continue; t[n] = r[n]; } return t; }
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
function ownKeys(e, r) { var t = Object.keys(e); if (Object.getOwnPropertySymbols) { var o = Object.getOwnPropertySymbols(e); r && (o = o.filter(function (r) { return Object.getOwnPropertyDescriptor(e, r).enumerable; })), t.push.apply(t, o); } return t; }
function _objectSpread(e) { for (var r = 1; r < arguments.length; r++) { var t = null != arguments[r] ? arguments[r] : {}; r % 2 ? ownKeys(Object(t), true).forEach(function (r) { _defineProperty(e, r, t[r]); }) : Object.getOwnPropertyDescriptors ? Object.defineProperties(e, Object.getOwnPropertyDescriptors(t)) : ownKeys(Object(t)).forEach(function (r) { Object.defineProperty(e, r, Object.getOwnPropertyDescriptor(t, r)); }); } return e; }
function _defineProperty(e, r, t) { return (r = _toPropertyKey(r)) in e ? Object.defineProperty(e, r, { value: t, enumerable: true, configurable: true, writable: true }) : e[r] = t, e; }
function _toPropertyKey(t) { var i = _toPrimitive(t, "string"); return "symbol" == typeof i ? i : i + ""; }
function _toPrimitive(t, r) { if ("object" != typeof t || !t) return t; var e = t[Symbol.toPrimitive]; if (void 0 !== e) { var i = e.call(t, r); if ("object" != typeof i) return i; throw new TypeError("@@toPrimitive must return a primitive value."); } return ("string" === r ? String : Number)(t); }
function Tree2Element(tree) {
  return tree && tree.map((node, i) => /*#__PURE__*/SP_REACT.createElement(node.tag, _objectSpread({
    key: i
  }, node.attr), Tree2Element(node.child)));
}
function GenIcon(data) {
  return props => /*#__PURE__*/SP_REACT.createElement(IconBase, _extends({
    attr: _objectSpread({}, data.attr)
  }, props), Tree2Element(data.child));
}
function IconBase(props) {
  var elem = conf => {
    var attr = props.attr,
      size = props.size,
      title = props.title,
      svgProps = _objectWithoutProperties(props, _excluded);
    var computedSize = size || conf.size || "1em";
    var className;
    if (conf.className) className = conf.className;
    if (props.className) className = (className ? className + " " : "") + props.className;
    return /*#__PURE__*/SP_REACT.createElement("svg", _extends({
      stroke: "currentColor",
      fill: "currentColor",
      strokeWidth: "0"
    }, conf.attr, attr, svgProps, {
      className: className,
      style: _objectSpread(_objectSpread({
        color: props.color || conf.color
      }, conf.style), props.style),
      height: computedSize,
      width: computedSize,
      xmlns: "http://www.w3.org/2000/svg"
    }), title && /*#__PURE__*/SP_REACT.createElement("title", null, title), props.children);
  };
  return IconContext !== undefined ? /*#__PURE__*/SP_REACT.createElement(IconContext.Consumer, null, conf => elem(conf)) : elem(DefaultContext);
}

// THIS FILE IS AUTO GENERATED
function FaClosedCaptioning (props) {
  return GenIcon({"attr":{"viewBox":"0 0 512 512"},"child":[{"tag":"path","attr":{"d":"M464 64H48C21.5 64 0 85.5 0 112v288c0 26.5 21.5 48 48 48h416c26.5 0 48-21.5 48-48V112c0-26.5-21.5-48-48-48zM218.1 287.7c2.8-2.5 7.1-2.1 9.2.9l19.5 27.7c1.7 2.4 1.5 5.6-.5 7.7-53.6 56.8-172.8 32.1-172.8-67.9 0-97.3 121.7-119.5 172.5-70.1 2.1 2 2.5 3.2 1 5.7l-17.5 30.5c-1.9 3.1-6.2 4-9.1 1.7-40.8-32-94.6-14.9-94.6 31.2.1 48 51.1 70.5 92.3 32.6zm190.4 0c2.8-2.5 7.1-2.1 9.2.9l19.5 27.7c1.7 2.4 1.5 5.6-.5 7.7-53.5 56.9-172.7 32.1-172.7-67.9 0-97.3 121.7-119.5 172.5-70.1 2.1 2 2.5 3.2 1 5.7L420 222.2c-1.9 3.1-6.2 4-9.1 1.7-40.8-32-94.6-14.9-94.6 31.2 0 48 51 70.5 92.2 32.6z"},"child":[]}]})(props);
}

const getStatus = callable("status");
const doStart = callable("start");
const doStop = callable("stop");
const doRestart = callable("restart");
const setCaption = callable("set_caption");
const getCaption = callable("get_caption");
const getPanels = callable("get_panels");
const setPanels = callable("set_panels");
function Row({ label, value, color }) {
    return (SP_REACT.createElement("div", { style: { display: "flex", justifyContent: "space-between", fontSize: "12px", padding: "2px 0", gap: "8px" } },
        SP_REACT.createElement("span", { style: { opacity: 0.7, flexShrink: 0 } }, label),
        SP_REACT.createElement("span", { style: { fontWeight: 600, color: color ?? "#dcdedf", textAlign: "right", wordBreak: "break-all", minWidth: 0 } }, value)));
}
function Content() {
    const [st, setSt] = SP_REACT.useState(null);
    const [msg, setMsg] = SP_REACT.useState("");
    const [size, setSize] = SP_REACT.useState(1);
    const [pos, setPos] = SP_REACT.useState(1);
    const [policeOn, setPoliceOn] = SP_REACT.useState(true);
    const [musicOn, setMusicOn] = SP_REACT.useState(true);
    const refresh = async () => {
        try {
            setSt(await getStatus());
        }
        catch (e) {
            setMsg("读取状态失败: " + (e?.message ?? e));
        }
    };
    SP_REACT.useEffect(() => {
        refresh();
        getPanels().then((r) => {
            if (r) {
                setPoliceOn(r.police !== false);
                setMusicOn(r.music !== false);
            }
        }).catch(() => { });
        getCaption().then((r) => {
            if (r) {
                setSize(r.size ?? 1);
                setPos(r.position ?? 1);
            }
        }).catch(() => { });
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
    return (SP_REACT.createElement(SP_REACT.Fragment, null,
        SP_REACT.createElement(DFL.PanelSection, { title: "GameSub \u5B57\u5E55" },
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(Row, { label: "\u72B6\u6001", value: st?.running ? "运行中" : "已停止", color: st?.running ? "#4caf50" : "#9e9e9e" })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(Row, { label: "PeaSyo \u7AEF\u53E3", value: st?.cdp ? "已开启" : "未开启", color: st?.cdp ? "#4caf50" : "#ff9800" })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(Row, { label: "HUD", value: st?.inject ? "运行中" : "未运行", color: st?.inject ? "#4caf50" : "#9e9e9e" })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(Row, { label: "\u91C7\u96C6", value: st?.sink ?? "—" })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(Row, { label: "\u8FD0\u884C\u65F6\u957F", value: st?.uptime || "—" })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(Row, { label: "\u8D44\u6E90/\u73AF\u5883", value: st?.resources && st?.venv ? "就绪" : "缺失", color: st?.resources && st?.venv ? "#4caf50" : "#f44336" })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(DFL.ButtonItem, { layout: "below", onClick: onStart, disabled: !!st?.running && !!st?.inject }, "\u542F\u52A8\u5B57\u5E55")),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(DFL.ButtonItem, { layout: "below", onClick: onStop, disabled: !st?.running }, "\u505C\u6B62\u5B57\u5E55")),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(DFL.ButtonItem, { layout: "below", onClick: onRestart }, "\u91CD\u542F"))),
        SP_REACT.createElement(DFL.PanelSection, { title: "\u9762\u677F" },
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(DFL.ToggleField, { label: "\u8B66\u60C5\u5361\uFF08\u5DE6\u4E0A\uFF09", description: "\u8B66\u65B9\u72B6\u6001\u3001\u4E8B\u5B9E\u5E74\u9F84\u3001\u8C03\u5EA6\u64AD\u62A5\u3001\u8F7D\u5177", checked: policeOn, onChange: async (v) => {
                        setPoliceOn(v);
                        const r = await setPanels(v, musicOn);
                        if (!r?.ok) {
                            setPoliceOn(!v);
                            setMsg(r?.msg ?? "切换失败");
                        }
                    } })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(DFL.ToggleField, { label: "\u6EDA\u52A8\u6B4C\u8BCD\uFF08\u53F3\u4FA7\uFF09", description: "\u6B4C\u540D/\u6B4C\u624B + \u4E0A/\u4E2D/\u4E0B\u4E09\u884C\u6B4C\u8BCD", checked: musicOn, onChange: async (v) => {
                        setMusicOn(v);
                        const r = await setPanels(policeOn, v);
                        if (!r?.ok) {
                            setMusicOn(!v);
                            setMsg(r?.msg ?? "切换失败");
                        }
                    } }))),
        SP_REACT.createElement(DFL.PanelSection, { title: "\u5B57\u5E55\u6837\u5F0F" },
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(Row, { label: "\u5B57\u53F7", value: ["小", "中", "大"][size] ?? "中" })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(DFL.ButtonItem, { layout: "below", onClick: async () => { const n = (size + 1) % 3; const r = await setCaption(n, pos); if (r?.ok)
                        setSize(n);
                    else
                        setMsg(r?.msg ?? "切换失败"); } }, "\u5207\u6362\u5B57\u53F7")),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(Row, { label: "\u4F4D\u7F6E", value: ["底部", "顶部", "中下"][pos] ?? "底部" })),
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement(DFL.ButtonItem, { layout: "below", onClick: async () => { const n = (pos + 1) % 3; const r = await setCaption(size, n); if (r?.ok)
                        setPos(n);
                    else
                        setMsg(r?.msg ?? "切换失败"); } }, "\u5207\u6362\u4F4D\u7F6E"))),
        st?.error && (SP_REACT.createElement(DFL.PanelSection, null,
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement("div", { style: { color: "#ffb74d", fontSize: "11px", width: "100%", wordBreak: "break-all" } }, st.error)))),
        msg && (SP_REACT.createElement(DFL.PanelSection, null,
            SP_REACT.createElement(DFL.PanelSectionRow, null,
                SP_REACT.createElement("div", { style: { color: "#81d4fa", fontSize: "11px", width: "100%", wordBreak: "break-all" } }, msg))))));
}
var index = DFL.definePlugin(() => ({
    title: SP_REACT.createElement("div", { className: DFL.staticClasses.Title }, "GameSub \u5B57\u5E55"),
    content: SP_REACT.createElement(Content, null),
    icon: SP_REACT.createElement(FaClosedCaptioning, null),
    onDismount() { },
}));

export { index as default };
//# sourceMappingURL=index.js.map
