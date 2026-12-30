"""Transmission and NZBGet, for people who run them already: what they load now, and holding or slowing them down.

They are not in the App store ("known" in their app.json). qBittorrent and SABnzbd have the same in connect.py, brings.py and care.py.
TOOLS holds what care.py needs from these two."""
import time

from . import feeds
from .connect import Snag, Stranger, basic, rarely
from .net import Refused, ask

# ---- Transmission ----

sessions = {}  # Transmission hands out a word that every question has to repeat


def transmission(box, method, **values):
    url, (user, password) = f"{box.url('transmission')}/transmission/rpc", box.login("transmission")
    for _ in range(2):
        got = ask(url, "POST", {"method": method, "arguments": values}, headers={**basic(user, password), "X-Transmission-Session-Id": sessions.get(url, "")}, ok=False)
        if got.status != 409:
            break
        sessions[url] = next((v for k, v in got.headers if k.lower() == "x-transmission-session-id"), "")
    if got.status in (401, 403):
        raise Stranger("Transmission does not accept this login. Was it changed there?")
    if got.status >= 400:
        raise Refused(got.status, got.body)
    said = got.json()
    if said["result"] != "success":
        raise Snag(f"Transmission said: {said['result']}")
    return said.get("arguments") or {}


ROW = ["hashString", "name", "status", "error", "errorString", "percentDone", "metadataPercentComplete", "leftUntilDone", "rateDownload", "eta", "addedDate", "peersSendingToUs"]
STOPPED, WAITS, LOADS = 0, 3, 4  # what Transmission calls the states of a torrent


def torrents(box):
    return rarely("transmission", lambda: transmission(box, "torrent-get", fields=ROW)["torrents"], 2, 2)


def loads_transmission(box):
    out = []
    for t in sorted((t for t in torrents(box) if t["percentDone"] < 1 or t["status"] == LOADS), key=lambda t: (t["status"] in (STOPPED, WAITS), t["addedDate"], t["hashString"]))[:40]:
        wrong, asks = t["error"] == 3, t["metadataPercentComplete"] < 1  # 3: on this computer. The others are complaints of a website, and it goes on
        eta = f", {'less than a minute' if t['eta'] < 60 else feeds.ago(time.time() - t['eta']).removesuffix(' ago')} to go" if t["eta"] > 0 and t["status"] == LOADS else ""
        out.append({"name": t["name"], "key": t["hashString"], "text": "Asks others what is in it" if asks else f"{feeds.room(t['leftUntilDone'])} left" + (f", {feeds.speed(t['rateDownload'])}" if t["rateDownload"] else "") + eta, "part": round(t["percentDone"], 3),
                    "state": "problem" if wrong else "stopped" if t["status"] == STOPPED else "starting", "word": "Error" if wrong else "Paused" if t["status"] == STOPPED else "In line" if t["status"] == WAITS else "Waits for others" if t["status"] == LOADS and not t["peersSendingToUs"] else ""})
    return "loads", out


def hold_transmission(box, before):
    going = [t["hashString"] for t in transmission(box, "torrent-get", fields=["hashString", "status"])["torrents"] if t["status"] in (WAITS, LOADS)]
    if going:
        transmission(box, "torrent-stop", ids=going)
    return sorted({*(before or []), *going})


def go_transmission(box, held):
    if held:
        transmission(box, "torrent-start", ids=held)


def limit_of_transmission(box):
    now = transmission(box, "session-get", fields=["speed-limit-down", "speed-limit-down-enabled"])
    return now["speed-limit-down"] * 1000 if now["speed-limit-down-enabled"] else 0


def limit_transmission(box, speed):
    transmission(box, "session-set", **({"speed-limit-down": max(1, round(speed / 1000)), "speed-limit-down-enabled": True} if speed else {"speed-limit-down-enabled": False}))


# ---- NZBGet ----

def nzbget(box, method, *values, timeout=20):
    try:
        got = ask(f"{box.url('nzbget')}/jsonrpc", "POST", {"method": method, "params": list(values)}, headers=basic(*box.login("nzbget")), timeout=timeout)
    except Refused as e:
        if e.status in (401, 403):
            raise Stranger("NZBGet does not accept this login. Was it changed there?") from None
        raise
    said = got.json()
    if said.get("error"):
        raise Snag(f"NZBGet said: {said['error'].get('message') or said['error']}")
    return said.get("result")


def news(box):
    return rarely("nzbget", lambda: (nzbget(box, "status"), nzbget(box, "listgroups", 0)), 2, 2)


def loads_nzbget(box):
    now, groups = news(box)
    out, speed = [], now["DownloadRate"]
    for g in groups[:40]:
        size, left = g["FileSizeMB"] or 1, g["RemainingSizeMB"] - g.get("PausedSizeMB", 0)
        state = g["Status"]
        held = state == "PAUSED" or now["DownloadPaused"] and state in ("QUEUED", "DOWNLOADING")
        words = {"QUEUED": "In line", "DOWNLOADING": "", "FETCHING": "", "UNPACKING": "Unpacking", "MOVING": "Moving", "REPAIRING": "Repairing", "VERIFYING_SOURCES": "Checking", "VERIFYING_REPAIRED": "Checking", "LOADING_PARS": "Checking", "RENAMING": "Checking"}
        left = left if left > 0 else g["RemainingSizeMB"]
        eta = f", {feeds.ago(time.time() - left * 1048576 / speed).removesuffix(' ago')} to go" if state == "DOWNLOADING" and speed and not held and left * 1048576 / speed > 60 else ""
        out.append({"name": g["NZBName"], "key": str(g["NZBID"]), "text": f"{feeds.room(g['RemainingSizeMB'] * 1048576)} left" + eta, "part": round(max(0, 1 - g["RemainingSizeMB"] / size), 3), "state": "stopped" if held else "starting", "word": "Paused" if held else words.get(state, "Finishing")})
    return "loads", out


def hold_nzbget(box, before):
    if before is not None:
        return before
    paused = nzbget(box, "status")["DownloadPaused"]
    if not paused:
        nzbget(box, "pausedownload")
    return [] if paused else ["all"]  # paused by the person: stays that way afterwards


def go_nzbget(box, held):
    if held:
        nzbget(box, "resumedownload")


def limit_nzbget(box, speed):
    nzbget(box, "rate", max(1, speed // 1024) if speed else 0)


# {app: (hold, go on, the limit now, set the limit)}
TOOLS = {"transmission": (hold_transmission, go_transmission, limit_of_transmission, limit_transmission),
         "nzbget": (hold_nzbget, go_nzbget, lambda box: nzbget(box, "status")["DownloadLimit"], limit_nzbget)}


def facts(app, box):
    """The numbers for the card of the app, and what is still to do."""
    if app == "transmission":
        items, now = torrents(box), rarely("transmission speed", lambda: transmission(box, "session-stats"), 2, 2)
        return [("Torrents", len(items)), ("Download", f"{now['downloadSpeed'] / 1048576:.1f} MB/s"), ("Upload", f"{now['uploadSpeed'] / 1048576:.1f} MB/s")], []
    now, groups = news(box)
    left = now["RemainingSizeMB"] * 1048576
    show = [("In line", len(groups)), ("Speed", f"{now['DownloadRate'] / 1048576:.1f} MB/s"), ("Left", feeds.room(left) if left else "Nothing")]
    active = rarely("nzbget servers", lambda: any(o["Value"] == "yes" for o in nzbget(box, "loadconfig") if o["Name"].startswith("Server") and o["Name"].endswith(".Active")), 300, empty=False)
    return show, [] if active else ["Has no Usenet provider yet. Add yours."]


def folder(app, box):
    """Where finished downloads go, as the app sees it. For one that was here before."""
    if app == "transmission":
        return transmission(box, "session-get", fields=["download-dir"])["download-dir"].rstrip("/")
    now = {o["Name"]: o["Value"] for o in nzbget(box, "loadconfig")}
    return now["DestDir"].replace("${MainDir}", now.get("MainDir", "")).rstrip("/")
