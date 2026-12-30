"""Home Assistant. It runs in the network of the computer itself, because it could not find lamps and sockets otherwise.

A firewall on this computer may keep OneClickarr's network away from it, so the questions go through a small program inside its own container.
"""
import json
import logging
import os
import re
import time
import urllib.parse

from . import connect, engine
from .connect import Later, Snag, Stranger, country, rarely
from .drives import No
from .feeds import FEEDS, many
from .net import Refused

log = logging.getLogger("helper")

YAML = """# Written by OneClickarr. You can change it: it is not written again.
default_config:

frontend:
  themes: !include_dir_merge_named themes

http:
  server_port: {port}
  use_x_forwarded_for: true
  trusted_proxies:
    - 127.0.0.1
    - 172.16.0.0/12
    - {net}

automation: !include automations.yaml
script: !include scripts.yaml
scene: !include scenes.yaml
"""


def prepare(box):
    folder, own = box.config("homeassistant"), box.own("homeassistant")
    path = os.path.join(folder, "configuration.yaml")
    if not os.path.exists(path):
        net = engine.call("GET", "/networks/oneclickarr-apps")["IPAM"]["Config"][0]["Subnet"]
        box.write(path, YAML.format(port=own["port"], net=net))
        for name, text in (("automations.yaml", "[]\n"), ("scripts.yaml", ""), ("scenes.yaml", "")):
            box.write(os.path.join(folder, name), text)
        os.makedirs(os.path.join(folder, "themes"), exist_ok=True)
    else:
        with open(path, encoding="utf-8") as f:
            now = f.read()
        new = re.sub(r"(?m)^(  server_port: )\d+$", rf"\g<1>{own['port']}", now)
        if new != now:
            box.write(path, new)
        keep = os.path.join(folder, ".storage", "http")  # newer versions read the port from here
        try:
            with open(keep, encoding="utf-8") as f:
                said = json.load(f)
            if said["data"]["stable"]["server_port"] != own["port"] and not (said["data"].get("pending") or {}).get("server_port") == own["port"]:
                said["data"]["stable"]["server_port"] = own["port"]
                box.write(keep, json.dumps(said, indent=2))
        except (OSError, ValueError, KeyError, TypeError):
            pass  # an older version, or the first start


def quote(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def raw(box, path, data=None, form=None, token=None, method=None, timeout=30):
    """One question, asked by the curl inside its container. Keys go in through its input, so they are in no list of programs."""
    lines = [f"url = {quote(f'http://127.0.0.1:{inside(box)}{path}')}", "silent", "show-error", f"max-time = {timeout}", r'write-out = "\n%{http_code}"']
    if token:
        lines.append(f"header = {quote('Authorization: Bearer ' + token)}")
    if data is not None:
        lines += [f"header = {quote('Content-Type: application/json')}", f"data-raw = {quote(json.dumps(data))}"]
    if form is not None:
        lines.append(f"data-raw = {quote(urllib.parse.urlencode(form))}")
    if method:
        lines.append(f"request = {method}")
    worked, text = engine.command(["exec", "-i", box.desk.container("homeassistant"), "curl", "-K", "-"], timeout=timeout + 10, text="\n".join(lines) + "\n")
    if not worked:
        raise Refused(0, f"no answer ({text[-160:]})")
    body, _, status = text.rpartition("\n")
    if int(status) >= 400:
        raise Refused(int(status), body)
    return json.loads(body) if body.strip() else None


def inside(box):
    there = box.there("homeassistant")
    return there["inside"] if there and there.get("inside") else box.own("homeassistant")["port"]


def client(box):
    return f"http://127.0.0.1:{inside(box)}/"


def talk(box, path, data=None, method=None, timeout=30):
    keep = box.own("homeassistant").get("secrets", {}).get("refresh")
    if not keep:
        raise Later("Home Assistant waits for its first sign-in.")

    def renew():
        return raw(box, "/auth/token", form={"client_id": client(box), "grant_type": "refresh_token", "refresh_token": keep})["access_token"]
    for again in (True, False):
        try:
            return raw(box, path, data, token=rarely("home pass", renew, 1200, 1200), method=method, timeout=timeout)
        except Refused as e:
            connect.kept.pop("home pass", None)
            if e.status != 401 or not again:
                raise


def sign_in(box):
    """Signs in with name and password, for one that was set up before."""
    user, password = box.login("homeassistant")
    flow = raw(box, "/auth/login_flow", {"client_id": client(box), "handler": ["homeassistant", None], "redirect_uri": client(box)})
    got = raw(box, f"/auth/login_flow/{flow['flow_id']}", {"client_id": client(box), "username": user, "password": password})
    if got.get("type") != "create_entry":
        raise Stranger("Home Assistant does not know the login that OneClickarr has for it.")
    return got["result"]


# The country and the clock can only be set through its live connection. Its own Python knows how
HOME = """
import asyncio, json, os, aiohttp
want = json.loads(os.environ["WANT"])
async def main():
    async with aiohttp.ClientSession() as s, s.ws_connect(want["url"]) as w:
        await w.receive_json()
        await w.send_json({"type": "auth", "access_token": os.environ["PASS"]})
        assert (await w.receive_json())["type"] == "auth_ok"
        await w.send_json({"id": 1, "type": "config/core/update", **want["set"]})
        got = await w.receive_json()
        assert got["success"], got
asyncio.run(main())
"""


# Since the end of 2026 it keeps its port and the addresses it trusts in a place of its own, tries what is in configuration.yaml for five
# minutes, and drops it when nobody has said yes. This says yes. It also asks for them again when that was missed.
DOOR = """
import asyncio, json, os, aiohttp
want = json.loads(os.environ["WANT"])
async def talk():
    async with aiohttp.ClientSession() as s, s.ws_connect(want["url"]) as w:
        await w.receive_json()
        await w.send_json({"type": "auth", "access_token": os.environ["PASS"]})
        assert (await w.receive_json())["type"] == "auth_ok"
        n = 0
        async def ask(kind, **more):
            nonlocal n
            n += 1
            await w.send_json({"id": n, "type": kind, **more})
            return await w.receive_json()
        got = await ask("http/config")
        if not got["success"]:
            return "old"
        now = got["result"]
        fits = lambda c: bool(c) and c["server_port"] == want["port"] and bool(c.get("use_x_forwarded_for")) and set(want["trust"]) <= set(c.get("trusted_proxies") or [])
        if fits(now["stable"]):
            return "fine"
        if now["active_config_type"] == "pending" and fits(now["pending"]):
            got = await ask("http/config/promote")
            assert got["success"], got
            return "fine"
        base = {k: v for k, v in now["stable"].items() if k not in ("created_at", "error", "error_message") and v is not None}
        base.update(server_port=want["port"], use_x_forwarded_for=True, trusted_proxies=sorted({*(base.get("trusted_proxies") or []), *want["trust"]}))
        got = await ask("http/config/configure", config=base)
        assert got["success"], got
        return "again"
print("door", asyncio.run(talk()))
"""


def keep_door(box):
    """Makes sure that it keeps the port and the proxy that OneClickarr gave it. True when it does."""
    own = box.own("homeassistant")
    if box.there("homeassistant") or not own.get("secrets", {}).get("refresh"):
        return True
    net = engine.call("GET", "/networks/oneclickarr-apps")["IPAM"]["Config"][0]["Subnet"]
    for _ in range(4):
        for at in dict.fromkeys((own["port"], 8123)):  # after five minutes it can be back at its usual port
            try:
                word = _pass(own, box, at)
            except (Refused, KeyError, ValueError):
                continue
            worked, text = box.run("homeassistant", ["-e", "WANT", "-e", "PASS"], ["python3", "-c", DOOR], {"WANT": json.dumps({"url": f"ws://127.0.0.1:{at}/api/websocket", "port": own["port"], "trust": ["127.0.0.1/32", "172.16.0.0/12", net]}), "PASS": word}, timeout=40)
            if worked and ("door fine" in text or "door old" in text):
                return True
            if worked and "door again" in text:
                connect.kept.pop("home pass", None)
                time.sleep(15)  # it starts again with them, and then wants to hear that they are right
                break
            log.info("Home Assistant and its port: %s", text[-200:])
        time.sleep(5)
    return False


def _pass(own, box, at):
    """A pass that counts for half an hour, from the port it answers at."""
    lines = [f"url = {quote(f'http://127.0.0.1:{at}/auth/token')}", "silent", "fail", "max-time = 15", f"data-raw = {quote(urllib.parse.urlencode({'client_id': client(box), 'grant_type': 'refresh_token', 'refresh_token': own['secrets']['refresh']}))}"]
    worked, text = engine.command(["exec", "-i", box.desk.container("homeassistant"), "curl", "-K", "-"], timeout=25, text="\n".join(lines) + "\n")
    if not worked:
        raise Refused(0, text[-100:])
    return json.loads(text)["access_token"]


def onboarding(box):
    """The first questions it still has. After it has started again, that page is gone, so nothing is left to do."""
    try:
        return raw(box, "/api/onboarding") or []
    except Refused as e:
        if e.status == 404:
            return []
        raise


def set_up(box):
    own = box.own("homeassistant")
    keep = own.setdefault("secrets", {})
    if not keep.get("refresh"):
        steps = {s["step"]: s["done"] for s in onboarding(box)}
        if steps.get("user") is False:
            code = raw(box, "/api/onboarding/users", {"client_id": client(box), "name": box.user, "username": box.user, "password": box.password, "language": "en"}, timeout=60)["auth_code"]
        else:
            code = sign_in(box)
        keep["refresh"] = raw(box, "/auth/token", form={"client_id": client(box), "grant_type": "authorization_code", "code": code})["refresh_token"]
        box.desk.save()
        connect.kept.pop("home pass", None)
    for s in onboarding(box):
        if not s["done"] and s["step"] != "user":
            talk(box, f"/api/onboarding/{s['step']}", {"client_id": client(box), "redirect_uri": client(box)} if s["step"] == "integration" else {}, timeout=60)
    if not own.get("placed") and not box.there("homeassistant"):
        zone = box.desk.state["settings"]["timezone"]
        land = country(zone)
        want = {"url": client(box).replace("http", "ws", 1) + "api/websocket", "set": {"time_zone": zone, "language": "en", "unit_system": "us_customary" if land in ("US", "LR", "MM") else "metric", **({"country": land} if land else {})}}
        talk(box, "/api/config")
        box.run("homeassistant", ["-e", "WANT", "-e", "PASS"], ["python3", "-c", HOME], {"WANT": json.dumps(want), "PASS": connect.kept["home pass"][1]}, timeout=40)
        own["placed"] = True
    keep_door(box)


def outside(box, app):
    """How Home Assistant, in the network of the computer, reaches an app."""
    if box.there(app):
        return box.url(app)
    listen = box.desk.state["settings"].get("listen") or "127.0.0.1"
    return f"http://{listen}:{box.own(app)['port']}"


def entries(box, kind):
    return [e for e in talk(box, "/api/config/config_entries/entry") if e["domain"] == kind]


def form(box, start, *answers, sub=False):
    base = "/api/config/config_entries/subentries/flow" if sub else "/api/config/config_entries/flow"
    now = talk(box, base, start, timeout=60)
    for a in answers:
        now = talk(box, f"{base}/{now['flow_id']}", a, timeout=60)
    if now["type"] != "create_entry":
        raise Snag(f"Home Assistant said: {', '.join((now.get('errors') or {}).values()) or now.get('reason') or 'it did not work'}")
    return now


def link_messages(box):
    """Gives it "Send a notification" to the same topic as everything else, for your automations."""
    c, own, url = box.channel, box.own("homeassistant"), outside(box, "ntfy") + "/"
    have = entries(box, "ntfy")
    if have and own.get("topic") == [url, c["topic"]] or have and box.there("homeassistant"):
        return
    for e in have:  # the topic or the address changed
        talk(box, f"/api/config/config_entries/entry/{e['entry_id']}", method="DELETE")
    form(box, {"handler": "ntfy"}, {"url": url, "verify_ssl": False, "auth": {}})
    one = entries(box, "ntfy")[0]
    form(box, {"handler": [one["entry_id"], "topic"]}, {"next_step_id": "add_topic"}, {"topic": c["topic"], "name": "OneClickarr", "filter": {}}, sub=True)
    own["topic"] = [url, c["topic"]]


def link_player(box):
    if entries(box, "jellyfin"):
        return
    user, password = box.login("jellyfin")
    form(box, {"handler": "jellyfin"}, {"url": outside(box, "jellyfin"), "username": user, "password": password})


# ---- The widget ----

OPEN = {"door", "window", "garage_door", "opening"}
ALARM = {"smoke": "Smoke", "gas": "Gas", "moisture": "Water", "carbon_monoxide": "Carbon monoxide"}


def feed(box):
    states = rarely("home states", lambda: talk(box, "/api/states"), 4, 60)
    rows, show = [], []
    name = lambda s: s["attributes"].get("friendly_name") or s["entity_id"]  # noqa: E731
    of = lambda *kinds: [s for s in states if s["entity_id"].split(".")[0] in kinds]  # noqa: E731
    members = {m for s in of("light", "switch") for m in s["attributes"].get("entity_id") or []}  # a group and its lamps would count twice
    lights = [s for s in of("light") if s["entity_id"] not in members]
    for s in of("binary_sensor"):
        kind = s["attributes"].get("device_class")
        if s["state"] == "on" and kind in ALARM:
            rows.append({"name": name(s), "text": f"{ALARM[kind]} was noticed", "word": "Look now", "state": "problem"})
        elif s["state"] == "on" and kind in OPEN:
            rows.append({"name": name(s), "text": "", "word": "Open", "state": "starting"})
        elif s["state"] == "on" and kind == "battery":
            rows.append({"name": name(s), "text": "Its battery is nearly empty", "word": "Low", "state": "starting"})
    rows += [{"name": name(s), "text": "", "word": "Unlocked", "state": "starting"} for s in of("lock") if s["state"] == "unlocked"]
    rows += [{"name": name(s), "text": "", "word": "On", "state": "running", "acts": [{"id": "off", "name": "Switch off", "icon": "power", "key": s["entity_id"]}]} for s in lights if s["state"] == "on"]
    warm = [s for s in of("climate") if s["attributes"].get("current_temperature") is not None]
    rows += [{"name": name(s), "text": f"Set to {s['attributes']['temperature']}°" if s["attributes"].get("temperature") else "", "word": f"{s['attributes']['current_temperature']}°", "state": "stopped"} for s in warm]
    rows += [{"name": name(s), "text": "", "word": "At home" if s["state"] == "home" else "Away", "state": "stopped"} for s in of("person") if s["state"] in ("home", "not_home")]
    on = sum(1 for s in lights if s["state"] == "on")
    if lights:
        show.append(("Lights on", f"{on} of {len(lights)}"))
    things = {s["entity_id"].split(".")[0] for s in states} & {"light", "switch", "climate", "lock", "cover", "vacuum"}
    if not things and not rows:
        return {"text": "Has no lamps or sockets yet. Open it, and look under Settings, Devices.", "show": show, "rows": rows}, []
    return {"text": f"{many(on, 'light')} {'is' if on == 1 else 'are'} on." if on else "All lights are off." if lights else "Your home is quiet.", "show": show, "rows": rows, "acts": [{"id": "all", "name": "All lights off", "icon": "moon"}] if on > 1 else []}, []


def act(desk, box, act_, asked):
    key = str(asked.get("key") or "")
    if act_ == "off" and re.fullmatch(r"light\.\w+", key):
        talk(box, "/api/services/light/turn_off", {"entity_id": key})
    elif act_ == "all":
        talk(box, "/api/services/light/turn_off", {"entity_id": "all"})
    else:
        raise No("Unknown button.")
    connect.kept.pop("home states", None)
    time.sleep(0.5)


connect.PREPARE["homeassistant"] = prepare
connect.ALONE["homeassistant"] = set_up
connect.MORE += [("homeassistant", "ntfy", link_messages), ("homeassistant", "jellyfin", link_player)]
connect.WHY["homeassistant"] = "home"
FEEDS["homeassistant"] = feed
