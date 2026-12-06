"""Minimal X11 clipboard owner (no xclip/xsel needed).

SteamOS Game Mode has no clipboard utility, so the plugin serves the CLIPBOARD
selection itself via libX11 through ctypes.

  python3 xclip_lite.py own <text> [seconds]   # own CLIPBOARD, keep serving
  python3 xclip_lite.py get                    # read CLIPBOARD back (self-test)
"""
import ctypes
import ctypes.util
import sys
import time

CURRENT_TIME = 0
SELECTION_REQUEST = 30
SELECTION_CLEAR = 29
SELECTION_NOTIFY = 31
PROP_MODE_REPLACE = 0


class XSelectionRequestEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("owner", ctypes.c_ulong),
        ("requestor", ctypes.c_ulong),
        ("selection", ctypes.c_ulong),
        ("target", ctypes.c_ulong),
        ("property", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
    ]


class XSelectionEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("requestor", ctypes.c_ulong),
        ("selection", ctypes.c_ulong),
        ("target", ctypes.c_ulong),
        ("property", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
    ]


class XEvent(ctypes.Union):
    _fields_ = [
        ("type", ctypes.c_int),
        ("xselectionrequest", XSelectionRequestEvent),
        ("xselection", XSelectionEvent),
        ("pad", ctypes.c_long * 24),
    ]


def _lib():
    name = ctypes.util.find_library("X11") or "libX11.so.6"
    x = ctypes.CDLL(name)
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XDefaultRootWindow.restype = ctypes.c_ulong
    x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x.XCreateSimpleWindow.restype = ctypes.c_ulong
    x.XCreateSimpleWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_uint, ctypes.c_uint,
                                      ctypes.c_uint, ctypes.c_ulong, ctypes.c_ulong]
    x.XInternAtom.restype = ctypes.c_ulong
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XSetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    x.XGetSelectionOwner.restype = ctypes.c_ulong
    x.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.POINTER(XEvent)]
    x.XPending.argtypes = [ctypes.c_void_p]
    x.XChangeProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
                                  ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_char_p, ctypes.c_int]
    x.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                             ctypes.c_long, ctypes.POINTER(XEvent)]
    x.XFlush.argtypes = [ctypes.c_void_p]
    x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x.XConvertSelection.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
                                    ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    x.XGetWindowProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong,
                                     ctypes.c_long, ctypes.c_long, ctypes.c_int,
                                     ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                                     ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_ulong),
                                     ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_void_p)]
    x.XFree.argtypes = [ctypes.c_void_p]
    return x


def _open(display_name=None):
    x = _lib()
    dpy = x.XOpenDisplay((display_name or b":0") if isinstance(display_name, (bytes, type(None))) else display_name.encode())
    if not dpy:
        raise RuntimeError("cannot open X display")
    atoms = {
        "CLIPBOARD": x.XInternAtom(dpy, b"CLIPBOARD", 0),
        "UTF8_STRING": x.XInternAtom(dpy, b"UTF8_STRING", 0),
        "TARGETS": x.XInternAtom(dpy, b"TARGETS", 0),
        "TEXT": x.XInternAtom(dpy, b"TEXT", 0),
        "STRING": x.XInternAtom(dpy, b"STRING", 0),
        "XSEL_DATA": x.XInternAtom(dpy, b"XSEL_DATA", 0),
    }
    return x, dpy, atoms


def own(text, display=":0", seconds=1800):
    x, dpy, atoms = _open(display)
    root = x.XDefaultRootWindow(dpy)
    win = x.XCreateSimpleWindow(dpy, root, -10, -10, 1, 1, 0, 0, 0)
    x.XSetSelectionOwner(dpy, atoms["CLIPBOARD"], win, CURRENT_TIME)
    x.XSync(dpy, 0)
    if x.XGetSelectionOwner(dpy, atoms["CLIPBOARD"]) != win:
        raise RuntimeError("failed to own CLIPBOARD")
    data = text.encode("utf-8")
    deadline = time.time() + seconds
    while time.time() < deadline:
        while x.XPending(dpy):
            ev = XEvent()
            x.XNextEvent(dpy, ctypes.byref(ev))
            if ev.type == SELECTION_CLEAR:
                # someone else took the clipboard; keep the process alive but idle
                pass
            elif ev.type == SELECTION_REQUEST:
                req = ev.xselectionrequest
                if req.selection != atoms["CLIPBOARD"]:
                    continue
                prop = req.property or req.target
                if req.target == atoms["TARGETS"]:
                    targets = (ctypes.c_ulong * 3)(atoms["UTF8_STRING"], atoms["TEXT"], atoms["STRING"])
                    x.XChangeProperty(dpy, req.requestor, prop, 4, 32, PROP_MODE_REPLACE,
                                      ctypes.cast(targets, ctypes.c_char_p), 3)
                    ok = True
                elif req.target in (atoms["UTF8_STRING"], atoms["TEXT"], atoms["STRING"]):
                    x.XChangeProperty(dpy, req.requestor, prop, req.target, 8, PROP_MODE_REPLACE,
                                      data, len(data))
                    ok = True
                else:
                    ok = False
                notify = XEvent()
                notify.xselection.type = SELECTION_NOTIFY
                notify.xselection.display = dpy
                notify.xselection.requestor = req.requestor
                notify.xselection.selection = req.selection
                notify.xselection.target = req.target
                notify.xselection.property = prop if ok else 0
                notify.xselection.time = req.time
                x.XSendEvent(dpy, req.requestor, 0, 0, ctypes.byref(notify))
                x.XFlush(dpy)
        time.sleep(0.05)
    return 0


def get(display=":0"):
    x, dpy, atoms = _open(display)
    root = x.XDefaultRootWindow(dpy)
    win = x.XCreateSimpleWindow(dpy, root, -10, -10, 1, 1, 0, 0, 0)
    x.XConvertSelection(dpy, atoms["CLIPBOARD"], atoms["UTF8_STRING"], atoms["XSEL_DATA"],
                        win, CURRENT_TIME)
    x.XFlush(dpy)
    deadline = time.time() + 3
    while time.time() < deadline:
        while x.XPending(dpy):
            ev = XEvent()
            x.XNextEvent(dpy, ctypes.byref(ev))
            if ev.type == SELECTION_NOTIFY:
                if not ev.xselection.property:
                    return ""
                actual_type = ctypes.c_ulong()
                actual_format = ctypes.c_int()
                nitems = ctypes.c_ulong()
                after = ctypes.c_ulong()
                prop = ctypes.c_void_p()
                x.XGetWindowProperty(dpy, win, atoms["XSEL_DATA"], 0, 1 << 20, 0, 0,
                                     ctypes.byref(actual_type), ctypes.byref(actual_format),
                                     ctypes.byref(nitems), ctypes.byref(after), ctypes.byref(prop))
                if not prop.value:
                    return ""
                raw = ctypes.string_at(prop.value, nitems.value)
                x.XFree(prop)
                return raw.decode("utf-8", "replace")
        time.sleep(0.05)
    return ""


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "get"
    if cmd == "own":
        text = sys.argv[2]
        secs = int(sys.argv[3]) if len(sys.argv) > 3 else 1800
        raise SystemExit(own(text, seconds=secs))
    print(get())
