"""What the monitoring apps found out, for the Status page.

A feed is {"text": one sentence, "rings": [(part from 0 to 1, tone, value, label)], "show": [(label, number)], "rows": [{"name", "text", "word", "state", "beats"}]}.
tone is good (green), use (blue), warm (orange) or bad (red). beats are the last answers of something that is watched: 1 = fine.
state is running (good), problem, starting (unsure) or stopped, the same words the apps use.
A feed can also have "line": {"values", "label"}, a small chart, and "acts": what the person can do right in the box, see monitor.py.
A row can have "to" (a page of the app, or of OneClickarr when it starts with #), "line" (small numbers over time) and "acts".
"""
import datetime
import os
import re
import sqlite3
import time

from . import connect, engine
from .net import Refused, ask

HOST = os.environ.get("HOST_ROOT", "/host")

MOST = 60  # rows in a box on the Status page, which scrolls. The ones with a problem come first.


def seconds(text):
    return datetime.datetime.fromisoformat(text).timestamp()


def ago(then):
    minutes = max(0, int(time.time() - then)) // 60
    for size, word in ((1440, "day"), (60, "hour"), (1, "minute")):
        if minutes >= size:
            n = minutes // size
            return f"{n} {word}{'s' if n > 1 else ''} ago"
    return "just now"


def many(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def room(size):
    for unit in ("MB", "GB", "TB"):
        size /= 1000 if unit != "MB" else 1000 ** 2
        if size < 1000 or unit == "TB":
            return f"{round(size, 0 if size >= 10 else 1):g} {unit}"


def speed(size):
    return f"{round(size)} B/s" if size < 1000 else f"{size / 1000:.0f} kB/s" if size < 1e6 else f"{size / 1e6:.1f} MB/s"


def share(part):
    """99.96 % must not be shown as 100."""
    text = f"{100 * part:.1f}"
    return "100%" if part == 1 else "99.9%" if text == "100.0" else f"{text.removesuffix('.0')}%"


def fewer(values, most=24):
    """A long row of numbers as a short one, for a small chart. Nothing when there are too few to show anything."""
    if len(values) <= most:
        return values if len(values) > 2 else []
    return [round(sum(part) / len(part), 1) for part in (values[n * len(values) // most:(n + 1) * len(values) // most] for n in range(most))]


LOOK = [{"id": "look", "name": "Check now", "icon": "refresh-cw"}]


def silent_drives(known):
    """The drives of this computer that Scrutiny does not list, each with the reason: [(name, text)]"""
    out = []
    for d in sorted(os.listdir(f"{HOST}/sys/block")) if os.path.isdir(f"{HOST}/sys/block") else []:
        at, kind = f"{HOST}/sys/block/{d}", re.fullmatch(r"(sd|vd|xvd|nvme|mmcblk)[a-z\d]+", d)

        def says(name, at=at):
            try:
                with open(f"{at}/{name}", encoding="utf-8", errors="replace") as f:
                    return f.read().strip()
            except OSError:
                return ""
        blocks = int(says("size") or 0)
        if not kind or not blocks or says("ro") == "1" or d in known or re.sub(r"n\d+$", "", d) in known:
            continue
        where, model = os.path.realpath(at), says("device/model") or says("device/name")
        if kind[1] in ("vd", "xvd") or re.search(r"QEMU|VBOX|VMware|Virtual", f"{says('device/vendor')} {model}", re.I):
            why = "a drive of a virtual computer has no health of its own"
        elif kind[1] == "mmcblk":
            why = "storage of this kind (eMMC or a card) tells nothing about its health"
        elif "/usb" in where:
            why = "its USB adapter does not pass on the health"
        elif kind[1] == "sd" and re.search(r"PERC|MegaRAID|Smart Array|LOGICAL|RAID", f"{says('device/vendor')} {model}", re.I):
            why = "a RAID card stands in between, look in its own program"
        else:
            why = "it did not answer. The log of Scrutiny may say why"
        out.append((model or d, f"{d}, {room(blocks * 512)}, {why}"))
    return out


def scrutiny(box):
    """Every drive and what Scrutiny thinks of it, by the same rule as Scrutiny's own page."""
    url = box.url("scrutiny")
    drives = [d for d in ask(f"{url}/api/summary").json()["data"]["summary"].values() if not d["device"].get("archived")]
    own = ask(f"{url}/api/settings").json()["settings"]
    counts = own["metrics"]["status_threshold"]  # 1 = what the drive says, 2 = what Scrutiny says, 3 = both
    rows, todo, checked, heat, years_on, space = [], [], [], [], [], 0
    past = {}
    try:
        past = connect.rarely("drive heat", lambda: ask(f"{url}/api/summary/temp?duration_key=week").json()["data"]["temp_history"], 600) or {}
    except (Refused, KeyError, ValueError, TypeError):
        pass  # only the small chart is missing then
    for d in drives:
        about, found = d["device"], d.get("smart")
        key = next((about[k] for k in ("scrutiny_uuid", "wwn") if about.get(k)), "")
        page = {"to": f"/web/device/{key}"} if key else {}
        name = about.get("friendly_name") or about.get("label") or about.get("model_name") or about["device_name"]
        text = [about["device_name"]] if about["device_name"] != name else []
        if about.get("capacity"):
            text.append(room(about["capacity"]))
            space += about["capacity"]
        if not found:
            rows.append({"name": name, "text": ", ".join(text), "word": "Not checked yet", "state": "starting", **page})
            continue
        if found.get("temp"):
            heat.append(found["temp"])
            text.append(f"{round(found['temp'] * 9 / 5 + 32)} °F" if own.get("temperature_unit") == "fahrenheit" else f"{found['temp']} °C")
        if found.get("power_on_hours"):
            years = found["power_on_hours"] / 8766
            years_on.append(years)
            text.append(f"used for {years:.1f} years" if years >= 1 else f"used for {many(max(1, found['power_on_hours'] // 24), 'day')}")
        checked.append(seconds(found["collector_date"]))
        failed = about["device_status"] & counts & 3
        if failed:
            text.append({1: "the drive itself reports a problem", 2: "Scrutiny sees warning signs", 3: "the drive and Scrutiny both see a problem"}[failed])
            todo.append(f"The drive {name} ({about['device_name']}) did not pass. Copy important files from it and look at the details in Scrutiny.")
        rows.append({"name": name, "text": ", ".join(text), "word": "Failed" if failed else "Passed", "state": "problem" if failed else "running", **page, "line": fewer([t["temp"] for t in past.get(key) or [] if t.get("temp")])})
    looked = bool(checked) or "Main: Completed" in box.log("scrutiny")
    quiet = [{"name": name, "text": text, "word": "Can't tell", "state": "stopped"} for name, text in silent_drives({d["device"]["device_name"] for d in drives})] if looked else []
    if not rows:
        text = "Looks at your drives for the first time. This takes a minute." if not looked else "None of your drives tells about its health." if quiet else "Found no drives in this computer."
        return {"text": text, "show": [], "rows": quiet, "acts": LOOK}, []
    bad, good = (sum(1 for r in rows if r["state"] == s) for s in ("problem", "running"))
    text = f"{bad} of {many(len(rows), 'drive')} did not pass." if bad else "All drives passed." if good == len(rows) else f"{good} of {many(len(rows), 'drive')} passed."
    if checked:
        text += f" Last checked {ago(max(checked))}."
    rings = [(good / len(rows), "bad" if bad else "good", f"{good} of {len(rows)}", "drives passed")]
    if heat:
        hot = max(heat)
        rings.append((hot / 70, "bad" if hot >= 60 else "warm", f"{round(hot * 9 / 5 + 32)} °F" if own.get("temperature_unit") == "fahrenheit" else f"{hot} °C", "warmest drive"))
    if years_on:
        old = max(years_on)
        rings.append((old / 8, "use", f"{old:.1f} years" if old >= 1 else f"{max(1, round(old * 12))} mo", "oldest drive in use"))
    show = [("Drives", len(rows)), ("Failed", bad), *([("Space together", room(space))] if space else []), *([("Last checked", ago(max(checked)))] if checked else [])]
    return {"text": text, "rings": rings, "show": show, "rows": rows + quiet, "acts": LOOK}, todo


ADD = [{"id": "add", "name": "Watch something", "icon": "plus"}]


def uptime_kuma(box):
    """Kuma has no key to ask with until the person makes one, so this reads its database, without changing anything."""
    file = box.file("uptime-kuma", "kuma.db")
    if not os.path.isfile(file):
        return None, []
    db = sqlite3.connect(f"file:{file}?mode=ro", uri=True, timeout=3)
    try:
        found = db.execute("select m.id, m.name, m.active, h.status, h.ping, h.msg from monitor m left join heartbeat h on h.id = (select max(id) from heartbeat where monitor_id = m.id) order by m.name").fetchall()
        ready = db.execute("select count(*) from user").fetchone()[0]
        beats = {f[0]: [b[0] for b in db.execute("select status from heartbeat where monitor_id = ? order by id desc limit 30", (f[0],))][::-1] for f in found}
        since = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
        # These two read a lot when Kuma has watched for a year
        day = connect.rarely("kuma day", lambda: db.execute("select sum(status = 1), sum(status in (0, 1)), avg(case when status = 1 then ping end) from heartbeat where time > ?", (since,)).fetchone(), 60)
        trouble = connect.rarely("kuma trouble", lambda: db.execute("select max(time) from heartbeat where status = 0").fetchone()[0], 60)
    finally:
        db.close()
    if not found:
        return ({"text": "Watches nothing yet. Add what it should watch.", "show": [], "rows": [], "acts": ADD} if ready else None), []
    words = {0: ("Down", "problem"), 1: ("Up", "running"), 2: ("Trying again", "starting"), 3: ("Maintenance", "stopped")}
    rows = []
    for key, name, active, status, ping, msg in found:
        word, state = words.get(status, ("Waiting", "starting")) if active else ("Paused", "stopped")
        text = f"Answered in {round(ping)} ms" if state == "running" and ping else (msg or "")[:120] if state == "problem" else ""
        rows.append({"name": name, "text": text, "word": word, "state": state, "beats": beats[key], "to": f"/dashboard/{key}", "acts": [{"id": "pause" if active else "resume", "name": "Pause" if active else "Go on", "icon": "pause" if active else "play", "key": key}]})
    bad, good = (sum(1 for r in rows if r["state"] == s) for s in ("problem", "running"))
    rings = [(good / len(rows), "bad" if bad else "good", f"{good} of {len(rows)}", "are up now")]
    if day[1]:
        rings.append((day[0] / day[1], "use" if day[0] / day[1] > 0.98 else "warm", share(day[0] / day[1]), "of the last day"))
    show = [("Watched", len(rows)), ("Down", bad), *([("Usual answer", f"{round(day[2])} ms")] if day[2] else []), ("Last trouble", ago(seconds(trouble.split(".")[0] + "+00:00")) if trouble else "None")]
    return {"text": f"{bad} of {len(rows)} are down." if bad else "Everything it watches is up." if good == len(rows) else f"{good} of {len(rows)} are up.", "rings": rings, "show": show, "rows": rows, "acts": ADD}, []


def tautulli(box):
    key = connect.key_of("tautulli", box)

    def tell(cmd):
        return ask(f"{box.url('tautulli')}/api/v2?apikey={key}&cmd={cmd}").json()["response"]
    got = tell("get_activity")
    if got["result"] != "success" or "sessions" not in (got.get("data") or {}):
        return None, []
    data = got["data"]
    rows = [{"name": s["full_title"], "text": f"{s['friendly_name']}, {s.get('progress_percent', 0)}% watched", "word": {"playing": "Playing", "paused": "Paused"}.get(s["state"], "Loading"), "state": "running" if s["state"] == "playing" else "stopped"} for s in data["sessions"]]
    plays = {s["name"]: s["data"] for s in (connect.rarely("plays", lambda: tell("get_plays_by_date&time_range=30").get("data")) or {}).get("series", []) if s["name"] != "Total"}
    days = [sum(d[n] for d in plays.values()) for n in range(len(next(iter(plays.values()), [])))]
    now = len(rows)
    if not now:  # then what was watched last
        for h in connect.rarely("history", lambda: tell("get_history&length=12").get("data"), 60).get("data") or []:
            rows.append({"name": h["full_title"], "text": f"{h['friendly_name']}, {ago(h.get('stopped') or h['started'])}", "word": {1: "Watched", 0.5: "Partly", 0: "Started"}.get(h.get("watched_status"), ""), "state": "stopped"})
    show = [("Playing now", now), ("Converted", int(data.get("stream_count_transcode") or 0)), ("Plays today", days[-1] if days else 0), ("Last 7 days", sum(days[-7:])), ("Last 30 days", sum(days))]
    return {"text": f"{many(now, 'stream')} from Plex right now." if now else "Nobody is watching Plex right now." + (" Watched last:" if rows else ""), "show": show, "rows": rows, "line": {"values": days, "label": "Plays each day, last 30 days"} if any(days) else None}, []


def jellystat(box):
    url = box.url("jellystat")
    signed = {"Authorization": f"Bearer {connect.jellystat_pass(box)}"}
    libraries = ask(f"{url}/stats/getLibraryOverview", headers=signed).json() or []
    total = lambda *names: sum(int(lib.get(n) or 0) for lib in libraries for n in names)  # noqa: E731
    kinds = {lib["CollectionType"]: int(lib.get("Library_Count") or 0) for lib in libraries}
    top = []
    for kind in ("Movie", "Series"):
        top += ask(f"{url}/stats/getMostViewedByType", "POST", {"days": 30, "type": kind}, headers=signed).json() or []
    plays = sum(int(t.get("Plays") or 0) for t in top)
    rows = [{"name": t["Name"], "text": "", "word": many(int(t["Plays"]), "play"), "state": "running"} for t in sorted(top, key=lambda t: -int(t["Plays"]))[:20]]
    show = [("Movies", kinds.get("movies", 0)), ("Shows", kinds.get("tvshows", 0)), ("Episodes", total("Episode_Count")), ("Plays in 30 days", plays)]
    days = [sum(v["count"] for v in d.values() if isinstance(v, dict)) for d in (connect.rarely("views", lambda: ask(f"{url}/stats/getViewsOverTime?days=30", headers=signed).json(), 300) or {}).get("stats", [])]
    return {"line": {"values": days[-30:], "label": "Plays each day, last 30 days"} if any(days) else None, "text": "Watched most in the last 30 days:" if rows else "Nobody has watched anything in the last 30 days.", "show": show, "rows": rows}, []


def adguard(box):
    now = connect.adguard(box, "stats").json()
    asked, blocked = now["num_dns_queries"], now["num_blocked_filtering"]
    rows = [{"name": name, "text": "", "word": f"{n:,}", "state": "stopped"} for item in now["top_blocked_domains"][:20] for name, n in item.items()]
    show = [("Questions", f"{asked:,}"), ("Blocked", f"{blocked:,}"), ("Devices", len(now["top_clients"])), ("Usual answer", f"{now['avg_processing_time'] * 1000:.0f} ms")]
    rings = [(blocked / asked, "use", share(blocked / asked), "ads and trackers blocked")] if asked else []
    status = connect.adguard(box, "status").json()
    if status["protection_enabled"]:
        acts, text = [{"id": "pause", "name": "Pause blocking", "icon": "pause", "keys": [["10", "For 10 minutes"], ["60", "For an hour"], ["0", "Until I switch it on"]]}], None
    else:
        left = (status.get("protection_disabled_duration") or 0) / 60000
        acts, text = [{"id": "on", "name": "Block again", "icon": "shield-check"}], f"Blocking rests for {many(max(1, round(left)), 'more minute')}." if left else "Blocking is switched off, so ads come through."
    hours = now.get("blocked_filtering") or []
    return {"line": {"values": hours[-30:], "label": f"Blocked each {'day' if now.get('time_units') == 'days' else 'hour'}"} if any(hours) else None, "acts": acts, "text": text or "Blocked most today:" if rows or text else "Has blocked nothing yet. Tell your devices or your router to use it.", "rings": rings, "show": show, "rows": rows}, []


def portainer(box):
    url = f"{box.url('portainer')}/api"
    pass_ = connect.rarely("portainer", lambda: ask(f"{url}/auth", "POST", dict(zip(("Username", "Password"), box.login("portainer")))).json()["jwt"], 3600)  # good for some hours
    try:
        places = [p for p in ask(f"{url}/endpoints", headers={"Authorization": f"Bearer {pass_}"}).json() if p.get("Snapshots")]
    except Refused:
        connect.kept.pop("portainer", None)
        raise
    if not places:
        return None, []
    now = {k: sum(p["Snapshots"][0].get(k) or 0 for p in places) for k in ("RunningContainerCount", "StoppedContainerCount", "UnhealthyContainerCount", "ImageCount", "VolumeCount")}
    on, off = now["RunningContainerCount"], now["StoppedContainerCount"]
    words = {"problem": "Needs a look", "stopped": "Stopped", "starting": "Starting"}  # the ones that run are only counted
    rows = [{"name": o["name"], "text": o["image"].split("@")[0], "word": words[o["state"]], "state": o["state"], "to": f"#/other/{o['name']}"} for o in list(box.desk.others.values()) if o["state"] in words]
    show = [("Running", on), ("Stopped", off), ("Unwell", now["UnhealthyContainerCount"]), ("Images", now["ImageCount"]), ("Volumes", now["VolumeCount"])]
    return {"text": "All containers on this computer, also those you started yourself.", "rings": [(on / max(1, on + off), "good", f"{on} of {on + off}", "containers run")], "show": show, "rows": rows}, []


def ntfy(box):
    """The last messages of the channel everything is sent to."""
    c = box.channel
    if not c:
        return {"text": "OneClickarr does not know yet which topic you follow.", "show": [], "rows": []}, ["Say which topic you follow, in Settings under Messages."]
    day = time.time() - 86400
    found = [m for m in list(box.desk.rung.values()) if m["time"] > day][::-1]  # see bell.py
    rows = [{"name": m["title"] or "Message", "text": m["text"][:160], "word": ago(m["time"]), "state": "problem" if m["level"] > 4 else "stopped"} for m in found[:30]]
    return {"text": f"{many(len(found), 'message')} in the last day." if found else "No messages in the last day.", "show": [], "rows": rows}, [] if c.get("followed") else ["Connect your phone, in Settings under Messages."]


RENEWED = re.compile(r'"(?:Update session completed|Started new container|Failed to [^"]*|Unable to [^"]*)"')


def watchtower(box):
    """What it renewed in the last two weeks. When somebody pressed "Look now", that is written down by OneClickarr."""
    text = box.log("watchtower", times=True) + "\n" + (box.desk.state["apps"]["watchtower"].get("looked") or "")
    done, news = [], {}
    for when, line in re.findall(r"^(\S+) (.*)$", text, re.M):
        if '"Update session completed"' in line:
            done.append((seconds(when), dict(re.findall(r"(\w+)=(\d+)", line))))
        elif '"Started new container"' in line and (name := re.search(r"container=(\S+)", line)):
            image = re.search(r" image=(\S+)", line)
            news[name[1]] = max(news.get(name[1], (0, "")), (seconds(when), plain_image(image[1]) if image else ""))
    acts = [{"id": "look", "name": "Look now", "icon": "refresh-cw", "key": ""}]
    if not done:
        return {"text": "Looks for updates every night at 4 o'clock. It has not looked yet.", "show": [], "rows": [], "acts": acts}, []
    last, numbers = max(done, key=lambda d: d[0])
    rows = [{"name": n, "text": image, "state": "running", "word": ago(t)} for n, (t, image) in sorted(news.items(), key=lambda i: -i[1][0]) if time.time() - t < 14 * 86400]
    show = [("Looked at", int(numbers.get("scanned", 0))), ("Updated in two weeks", len(rows)), ("Failed", int(numbers.get("failed", 0)))]
    return {"text": f"Last looked for updates {ago(last)}.", "show": show, "rows": rows, "acts": acts}, []


def plain_image(name):
    """docker.io/library/redis:8@sha256:… -> redis:8"""
    name = name.split("@")[0].removeprefix("docker.io/").removeprefix("library/")
    return name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"


def diun(box):
    """The updates Diun found in the last week, newest first, with a button for the apps OneClickarr can update."""
    rows, desk = {}, box.desk
    text = re.sub(r"\x1b\[[\d;]*m", "", box.log("diun", times=True))  # it writes in colour
    uses = {}  # which app uses an image, and since when its container is there
    for c in engine.recent():
        app = next((a for a in desk.state["apps"] if desk.belongs(c["Names"][0].lstrip("/"), a)), None)
        uses.setdefault(plain_image(c["Image"]), []).append((app, c["Created"]))
    for day, image in re.findall(r"^(\S+) .*Image update found.* image=(\S+)", text, re.M):
        then = seconds(day)
        rows.pop(image, None)
        if time.time() - then < 7 * 86400:
            short = plain_image(image)
            by = uses.get(short, [])
            app = next((a for a, _ in by if a and not desk.brought(a)), None)
            done = bool(by) and all(made > then for _, made in by)
            rows[image] = {"name": short.removesuffix(":latest"), "text": f"Found {ago(then)}" + (f", used by {desk.apps[app]['name']}" if app else ""), "word": "Installed" if done else "New version", "state": "running" if done else "starting",
                           **({"acts": [{"id": "update", "name": "Update", "icon": "download", "app": app}]} if app and not done else {})}
    found = list(rows.values())[::-1]
    open_ = sum(1 for f in found if f["state"] != "running")
    return {"text": f"{many(open_, 'update')} to install." if open_ else f"Found {many(len(found), 'update')} this week, all installed." if found else "Found no updates this week.", "show": [], "rows": found, "acts": [{"id": "look", "name": "Look now", "icon": "refresh-cw"}]}, []


# The ones of the other apps come from widgets.py
FEEDS = {"scrutiny": scrutiny, "uptime-kuma": uptime_kuma, "adguard": adguard, "tautulli": tautulli, "jellystat": jellystat, "portainer": portainer, "ntfy": ntfy, "watchtower": watchtower, "diun": diun}


IN_ORDER = ("watchtower", "diun", "ntfy", "adguard", "jellystat", "tautulli", "bazarr", "maintainerr", "nextcloud", "immich", "vpn", "speedtest", "cleanuparr", "recyclarr", "kometa", "tdarr", "crowdsec", "paperless", "homeassistant", "authelia")  # their lists have an order of their own


def feed(app, box, whole=False):
    """Returns (feed or None, things to do). None when the app has nothing to tell yet."""
    try:
        got, todo = FEEDS[app](box)
    except (Refused, connect.Snag, OSError, sqlite3.Error, KeyError, ValueError, TypeError, IndexError, AttributeError):
        return None, []
    if got:
        order = {"problem": 0, "starting": 1, "running": 2, "stopped": 3}
        if app not in IN_ORDER:
            got["rows"].sort(key=lambda r: order[r["state"]])
        got["more"] = 0 if whole else max(0, len(got["rows"]) - MOST)
        got["rows"] = got["rows"] if whole else got["rows"][:MOST]
        got["rings"] = [{"part": round(min(1, max(0, part)), 3), "tone": tone, "value": value, "label": label} for part, tone, value, label in got.get("rings", [])]
        got["show"] = [{"label": a, "value": str(b)} for a, b in got["show"]]
    return got, todo
