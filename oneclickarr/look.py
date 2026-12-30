"""How OneClickarr looks: colors, shapes, sizes, the menu, names of apps and widgets, links of the person.

It is kept on the server, in the same file as everything else, so it is the same on every device and survives a restart, a power
cut and a new browser. A device can have a look of its own on top. Every value is checked here, so nothing odd ends up in a page.
"""
import base64
import binascii
import contextlib
import hashlib
import os
import re
import time

from . import safe
from .drives import No

COLOR = re.compile(r"#[0-9a-f]{6}")
PLACE = re.compile(r"#/[a-z]{0,12}")
MENU = ("#/", "#/apps", "#/store", "#/files", "#/people", "#/backups", "#/guides", "#/settings")
WIDGET = re.compile(r"[a-z]{2,8}(:[A-Za-z0-9._-]{1,253})?")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,250}")
ICON = re.compile(r"[a-z0-9-]{1,40}")
DEVICE = re.compile(r"[a-z0-9]{8,32}")

one_of = lambda *some: lambda v: v in some and isinstance(v, str)  # noqa: E731
number = lambda low, high: lambda v: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high  # noqa: E731
yes_no = lambda v: isinstance(v, bool)  # noqa: E731
# What a device can have of its own. The page knows what the standard is, so only what differs is kept
STYLE = {
    "mode": one_of("auto", "light", "dark"), "accent": lambda v: isinstance(v, str) and bool(COLOR.fullmatch(v)), "back": one_of("plain", "tint", "glow", "picture"), "show": number(5, 40), "blur": yes_no,
    "cards": one_of("solid", "glass", "line"), "corners": one_of("sharp", "soft", "round"), "text": number(85, 140), "room": one_of("tight", "normal", "wide"), "font": one_of("system", "round", "serif", "clear"),
    "shape": one_of("soft", "circle", "square"), "icons": one_of("small", "normal", "large"), "names": yes_no, "tone": one_of("own", "accent", "gray"), "calm": yes_no,
    "menu": one_of("left", "right", "bottom"), "open": yes_no, "clock": yes_no, "sum": yes_no, "notices": yes_no,
}


def words(v, most):
    if not isinstance(v, str):
        raise No("This can't be saved.")
    return re.sub(r"[\x00-\x1f\x7f]", "", v).strip()[:most]


def style(given):
    if not isinstance(given, dict):
        raise No("This look can't be saved.")
    for k, v in given.items():
        if k not in STYLE or not (v is None or STYLE[k](v)):
            raise No("This look can't be saved.")
    return given


def named(given, key, most, fields):
    """{id: {name, icon, color, hide}}, for apps and widgets. What is empty is left out, so the standard comes back."""
    if not isinstance(given, dict) or len(given) > 300:
        raise No("This can't be saved.")
    out = {}
    for i, v in given.items():
        if not key.fullmatch(i) or not isinstance(v, dict):
            raise No("This can't be saved.")
        now = {}
        if "name" in fields and words(v.get("name") or "", most):
            now["name"] = words(v["name"], most)
        for k, rule in (("icon", ICON), ("color", COLOR)):
            if k in fields and v.get(k):
                if not (isinstance(v[k], str) and rule.fullmatch(v[k])):
                    raise No("This can't be saved.")
                now[k] = v[k]
        if "hide" in fields and v.get("hide") is True:
            now["hide"] = True
        if now:
            out[i] = now
    return out


def links(given):
    if not isinstance(given, list) or len(given) > 60:
        raise No("That are too many links.")
    out = []
    for v in given:
        name, url = words((v or {}).get("name") or "", 40), words((v or {}).get("url") or "", 500)
        if url and not re.match(r"[a-z]+://", url, re.I):
            url = f"http://{url}"
        if not name:
            raise No("Give the link a name.")
        if not re.fullmatch(r"https?://([^\s/\"'<>\\:@?#]+|\[[0-9a-f:]+\])(:\d{1,5})?([/?#][^\s\"'<>\\]*)?", url, re.I):
            raise No("This is not an address that a browser can open.")
        look = named({"it": v}, re.compile("it"), 40, ("icon", "color")).get("it", {})
        out.append({"name": name, "url": url, "icon": look.get("icon", "globe"), "color": look.get("color", "#1d6fd1"), "menu": v.get("menu") is True})
    return out


def menu(given):
    if not isinstance(given, dict):
        raise No("This menu can't be saved.")
    order, hide = given.get("order") or [], given.get("hide") or []
    if not all(isinstance(x, list) and len(x) <= len(MENU) and all(i in MENU for i in x) for x in (order, hide)):
        raise No("This menu can't be saved.")
    return {"order": list(dict.fromkeys(order)), "hide": [i for i in dict.fromkeys(hide) if i != "#/settings"],  # the way back always stays
            "names": {k: words(v, 24) for k, v in (given.get("names") or {}).items() if k in MENU and words(v, 24)}}


def code(given):
    if not isinstance(given, str) or len(given) > 30000:
        raise No("The style sheet is too long. It can have 30,000 characters.")
    return given


def place(given):
    if given not in MENU:
        raise No("This page can't be the first one.")
    return given


# What is the same on every device
SHARED = {
    "menu": menu, "start": place, "links": links, "css": code, "family": bool,
    "apps": lambda v: named(v, re.compile(r"[a-z0-9-]{1,40}"), 40, ("name", "icon", "color", "hide")), "others": lambda v: named(v, NAME, 40, ("name", "icon", "color")), "widgets": lambda v: named(v, WIDGET, 60, ("name", "color")),
    "sort": lambda v: v if v in ("kind", "name", "own") else "kind", "order": lambda v: [a for a in dict.fromkeys(v if isinstance(v, list) else []) if isinstance(a, str) and re.fullmatch(r"[a-z0-9-]{1,40}", a)][:300],
}


class Look:
    def look_view(self):
        now = self.state.get("look") or {}
        return {**{k: v for k, v in now.items() if k != "before"}, "back": bool(now.get("before"))}

    def picture_at(self):
        return os.path.join(os.path.dirname(self.file), "picture")

    def op_picture(self, ask_):
        """The person's own picture behind the page. set: it comes in base64, and "" takes it away. Without set: hands it out."""
        path = self.picture_at()
        if "set" not in ask_:
            try:
                with open(path, "rb") as f:
                    return {"picture": base64.b64encode(f.read()).decode()}
            except FileNotFoundError:
                return {"picture": ""}
        try:
            data = base64.b64decode(ask_["set"], validate=True)
        except (binascii.Error, TypeError, ValueError):
            raise No("This picture can't be read.") from None
        if data and not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n" or data[:4] + data[8:12] == b"RIFFWEBP"):
            raise No("This is not a picture that a browser can show.")
        with self.lock:
            now = dict(self.state.get("look") or {})
            if data:
                safe.write(path, data)
                now["picture"] = hashlib.sha256(data).hexdigest()[:12]
            else:
                for f in (path, path + ".old"):
                    with contextlib.suppress(FileNotFoundError):
                        os.unlink(f)
                now.pop("picture", None)
            self.state["look"] = now
            self.save()
        return {"look": self.look_view()}

    def op_look(self, ask_):
        """what: set (style and shared things), own (a look for one device), reset, back (undoes the last reset or loaded look), load."""
        what = ask_.get("what", "set")
        with self.lock:
            now = dict(self.state.get("look") or {})
            keep = {k: v for k, v in now.items() if k != "before"}
            device = ask_.get("device")
            if device is not None and not (isinstance(device, str) and DEVICE.fullmatch(device)):
                raise No("This look can't be saved.")
            devices = dict(now.get("devices") or {})
            if what == "set":
                if ask_.get("style"):
                    new = style(ask_["style"])
                    old = devices.get(device) if device in devices else now.get("style") or {}
                    new = {k: v for k, v in {**old, **new}.items() if v is not None}
                    if device in devices:
                        devices[device] = {**new, "at": int(time.time())}
                        now["devices"] = devices
                    else:
                        now["style"] = new
                for k, v in (ask_.get("shared") or {}).items():
                    if k not in SHARED:
                        raise No("This look can't be saved.")
                    now[k] = SHARED[k](v)
            elif what == "own":
                if not device:
                    raise No("This look can't be saved.")
                if ask_.get("on") is True:
                    devices[device] = {**{k: v for k, v in (now.get("style") or {}).items()}, "at": int(time.time())}
                    while len(devices) > 40:  # browsers that never came back
                        devices.pop(min(devices, key=lambda d: devices[d].get("at", 0)))
                else:
                    devices.pop(device, None)
                now["devices"] = devices
            elif what in ("reset", "load"):
                new = {} if what == "reset" else {"style": {k: v for k, v in style(ask_.get("style") or {}).items() if v is not None}, "css": code(ask_.get("css") or "")}
                part = ask_.get("part", "all") if what == "reset" else "style"
                if part == "all":
                    now = {k: v for k, v in now.items() if k == "picture"}  # the file stays, so that this can be taken back
                elif part == "style":  # on a device with a look of its own, only that one changes
                    if device in devices:
                        now["devices"] = {**devices, device: {**new.get("style", {}), "at": int(time.time())}}
                    else:
                        now["style"] = new.get("style", {})
                    now["css"] = new.get("css", now.get("css", ""))
                elif part in SHARED:
                    now.pop(part, None)
                else:
                    raise No("This look can't be saved.")
                now["before"] = keep
            elif what == "back":
                if not now.get("before"):
                    raise No("There is nothing to take back.")
                now = dict(now["before"])
            else:
                raise No("This look can't be saved.")
            self.state["look"] = now
            self.save()
        return {"look": self.look_view()}
