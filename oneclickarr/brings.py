"""What an app adds to the Status page by being there: "Coming up", "Downloads", "Requests" and "Watching now".

Several apps can fill the same box. A row is {"name", "text", "word", "state"} like in feeds.py, and may have "when" (seconds,
for a date), "part" (0 to 1, for a bar), "key" (what tells it apart from the others) and "id" (a request that waits for a yes).
Only asked while somebody looks at the page.
"""
import datetime
import time
import urllib.parse

from . import connect, feeds, loaders
from .net import Refused, ask

AHEAD = 14  # days
MOST = 40
titles = {}  # what a request is called, so Seerr is asked once for each


def day(text):
    return datetime.datetime.fromisoformat(text).timestamp() if text else None


def soon_path():
    now = datetime.datetime.now(datetime.timezone.utc)
    return "calendar?" + urllib.parse.urlencode({"start": (now - datetime.timedelta(hours=12)).isoformat()[:19] + "Z", "end": (now + datetime.timedelta(days=AHEAD)).isoformat()[:19] + "Z", "includeSeries": "true", "includeArtist": "true"})


def sonarr(box):
    out = []
    for e in connect.arr("sonarr", box, soon_path()):
        out.append({"name": e["series"]["title"], "text": f"Season {e['seasonNumber']}, episode {e['episodeNumber']}" + (f": {e['title']}" if e.get("title") not in (None, "", "TBA") else ""), "when": day(e.get("airDateUtc")), "state": "running" if e.get("hasFile") else "starting", "word": "Here" if e.get("hasFile") else ""})
    return "soon", out


def radarr(box):
    out, now = [], time.time()
    for m in connect.arr("radarr", box, soon_path()):
        days = [(day(m.get(k)), word) for k, word in (("digitalRelease", "Online"), ("physicalRelease", "On disc"), ("inCinemas", "In cinemas")) if m.get(k)]
        near = [d for d in days if now - 86400 < d[0] < now + AHEAD * 86400]
        if near:
            when, word = min(near)
            out.append({"name": m["title"], "text": word, "when": when, "date": True, "state": "running" if m.get("hasFile") else "starting", "word": "Here" if m.get("hasFile") else ""})
    return "soon", out


def lidarr(box):
    return "soon", [{"name": a["title"], "text": f"Album by {a['artist']['artistName']}", "when": day(a["releaseDate"]), "date": True, "state": "starting", "word": ""} for a in connect.arr("lidarr", box, soon_path()) if a.get("releaseDate") and a.get("artist")]


def sabnzbd(box):
    queue = connect.sab_queue(box)
    slots = [{**s, "status": "Paused"} for s in queue["slots"]] if queue.get("paused") else queue["slots"]  # everything waits, but each one still says "Downloading"
    word = {"Paused": "Paused", "Downloading": "", "Queued": "In line"}
    return "loads", [{"name": s["filename"], "key": s.get("nzo_id"), "text": f"{s['sizeleft']} left" + (f", {s['timeleft']} to go" if s["status"] == "Downloading" and s["timeleft"] != "0:00:00" else ""), "part": round(int(s["percentage"]) / 100, 3), "state": {"Paused": "stopped"}.get(s["status"], "starting"), "word": word.get(s["status"], s["status"])} for s in slots]


def qbittorrent(box):
    out, waits = [], ("pausedDL", "stoppedDL", "queuedDL")
    loads = [(i, t) for i, t in connect.torrents(box)[0].items() if t["state"].lower().endswith("dl") or t["state"] == "downloading" or t["state"] in ("error", "missingFiles") and t["progress"] < 1]
    for i, t in sorted(loads, key=lambda t: (t[1]["state"] in waits, t[1].get("added_on", 0), t[0]))[:MOST]:  # an order that lasts, so that no row jumps around
        stuck, wait = t["state"] in ("stalledDL", "metaDL"), t["state"] in ("pausedDL", "stoppedDL")
        eta = f", {'less than a minute' if t['eta'] < 60 else feeds.ago(time.time() - t['eta']).removesuffix(' ago')} to go" if 0 < t["eta"] < 8640000 and not stuck and not wait else ""
        out.append({"name": t["name"], "key": i, "text": "Asks others what is in it" if t["state"] in ("metaDL", "forcedMetaDL") else f"{feeds.room(t['amount_left'])} left" + (f", {feeds.speed(t['dlspeed'])}" if t["dlspeed"] else "") + eta, "part": round(t["progress"], 3), "state": "problem" if t["state"] in ("error", "missingFiles") else "stopped" if wait else "starting", "word": "Error" if t["state"] in ("error", "missingFiles") else "Paused" if wait else "Waits for others" if stuck else "In line" if t["state"] == "queuedDL" else ""})
    return "loads", out


def seerr(box):
    if not ask(f"{box.url('seerr')}/api/v1/settings/public").json()["initialized"]:
        return "asked", []
    out = []
    for r in connect.seerr(box, "request?take=20&skip=0&sort=added")["results"]:
        media, kind = r.get("media") or {}, r["type"]
        key = (kind, media.get("tmdbId"))
        if key not in titles and key[1]:
            try:
                got = connect.seerr(box, f"{kind}/{key[1]}")
                titles[key] = got.get("title") or got.get("name")
            except (Refused, connect.Snag):
                pass
        who, there = (r.get("requestedBy") or {}).get("displayName") or "somebody", media.get("status") == 5
        word, state = ("Waits for a yes", "starting") if r["status"] == 1 else ("Declined", "stopped") if r["status"] == 3 else ("Here", "running") if there else ("Did not work", "problem") if r["status"] == 4 else ("On its way", "starting")
        out.append({"name": titles.get(key) or ("A movie" if kind == "movie" else "A show"), "text": f"{who}, {feeds.ago(day(r['createdAt']))}", "word": word, "state": state, **({"id": r["id"]} if r["status"] == 1 else {})})
    return "asked", out


def players(sessions):
    out = []
    for s in sessions:
        item = s.get("NowPlayingItem")
        if item:
            whole, at = item.get("RunTimeTicks") or 0, (s.get("PlayState") or {}).get("PositionTicks") or 0
            paused = (s.get("PlayState") or {}).get("IsPaused")
            out.append({"name": item.get("SeriesName") or item.get("Name", ""), "key": s.get("Id"), "text": ", ".join(filter(None, [item.get("Name") if item.get("SeriesName") else None, f"{s.get('UserName') or 'Somebody'} on {s.get('DeviceName') or 'a device'}"])), "part": round(min(1, at / whole), 3) if whole else None, "state": "stopped" if paused else "running", "word": "Paused" if paused else ""})
    return "watching", out


def jellyfin(box):
    return players(connect.sessions("jellyfin", box))


def emby(box):
    return players(connect.sessions("emby", box))


def plex(box):
    if not connect.plex(box, "/identity")["MediaContainer"].get("claimed"):
        return "watching", []
    out = []
    for m in connect.plex(box, "/status/sessions", token=connect.key_of("plex", box))["MediaContainer"].get("Metadata") or []:
        play = m.get("Player") or {}
        out.append({"name": m.get("grandparentTitle") or m.get("title", ""), "key": m.get("sessionKey"), "text": ", ".join(filter(None, [m.get("title") if m.get("grandparentTitle") else None, f"{(m.get('User') or {}).get('title') or 'Somebody'} on {play.get('title') or 'a device'}"])), "part": round(m["viewOffset"] / m["duration"], 3) if m.get("viewOffset") and m.get("duration") else None, "state": "stopped" if play.get("state") == "paused" else "running", "word": "Paused" if play.get("state") == "paused" else ""})
    return "watching", out


BRINGS = {"sonarr": sonarr, "radarr": radarr, "lidarr": lidarr, "sabnzbd": sabnzbd, "qbittorrent": qbittorrent, "transmission": loaders.loads_transmission, "nzbget": loaders.loads_nzbget, "seerr": seerr, "jellyfin": jellyfin, "emby": emby, "plex": plex}
BOX = {"sonarr": "soon", "radarr": "soon", "lidarr": "soon", "sabnzbd": "loads", "qbittorrent": "loads", "transmission": "loads", "nzbget": "loads", "seerr": "asked", "jellyfin": "watching", "emby": "watching", "plex": "watching"}


def brought(app, box):
    """{"box", "rows"}, or None when the app does not say."""
    try:
        name, rows = BRINGS[app](box)
        return {"box": name, "rows": rows[:MOST]}
    except (Refused, connect.Snag, OSError, KeyError, ValueError, TypeError, IndexError, AttributeError):
        return None


def answer(box, number, yes):
    """Says yes or no to a request in Seerr."""
    connect.seerr(box, f"request/{int(number)}/{'approve' if yes else 'decline'}", "POST", {})
