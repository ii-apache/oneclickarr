"""Tdarr: makes large videos smaller. It is set up completely, but rests until the person presses Start, because it replaces files."""
import logging
import os
import shutil

from . import connect
from .connect import Snag, key_of, rarely, strange
from .drives import No
from .feeds import FEEDS, many, room
from .net import Refused, ask

log = logging.getLogger("helper")
NO = (Refused, Snag, KeyError, OSError)  # ways in which a try can fail
HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalog", "tdarr")
KINDS = {"movies": "Movies", "tv": "Shows"}
SPARE = 20  # GB that must stay free on the disk it works on
QUALITY = {"same": "21", "less": "24"}
DAYS = ("Sun", "Mon", "Tue", "Wed", "Thur", "Fri", "Sat")


def prepare(box):
    """Its two rules, which OneClickarr brings along. They don't depend on a download and don't change by themselves."""
    into = os.path.join(box.config("tdarr"), "server/Tdarr/Plugins/Local")
    os.makedirs(into, exist_ok=True)
    for name in os.listdir(HERE):
        if name.endswith(".js"):
            shutil.copyfile(os.path.join(HERE, name), os.path.join(into, name))
    box.hand_over(box.config("tdarr"))


def talk(box, path, data=None):
    got = ask(f"{box.url('tdarr')}/api/v2/{path}", "POST" if data is not None else "GET", None if data is None else {"data": data}, headers={"x-api-key": "tapi_" + box.own("tdarr")["secrets"]["key"]} if not box.there("tdarr") else {"x-api-key": key_of("tdarr", box)}, timeout=40)
    try:
        return got.json()
    except ValueError:  # it says only OK
        return None


def own_name(box):
    """Tdarr always calls its first account admin. Every other app takes the person's own name, so that one is added here too, with the same password."""
    own, user, password = box.own("tdarr"), box.user, box.password
    if own.get("user") or box.there("tdarr") or user.lower() == "admin":
        return

    def post(path, data, token=None):
        got = ask(f"{box.url('tdarr')}/api/v2/{path}", "POST", data, headers={"authorization": f"Bearer {token}"} if token else {}, timeout=20)
        try:
            return got.json()
        except ValueError:
            return {}

    def enter(name, word):
        return post("public/auth/login", {"username": name, "password": word})["token"]
    try:
        try:
            enter(user, password)
        except NO:
            made = post("admin/register", {"username": user, "roles": ["admin", "user"]}, enter("admin", password))
            post("auth/reset-password", {"oldPassword": made["temporaryPassword"], "password": password}, enter(user, made["temporaryPassword"]))
            enter(user, password)
        own["user"] = user
    except NO as wrong:
        log.info("Tdarr keeps its account admin: %s", wrong)


def boss(box, path, data):
    """Asks something that only its owner may."""
    user, password = box.login("tdarr")
    at = f"{box.url('tdarr')}/api/v2"
    try:
        token = ask(f"{at}/public/auth/login", "POST", {"username": user, "password": password}).json()["token"]
    except Refused as e:
        raise strange(e, "Tdarr does not know the login that OneClickarr has for it.") from None
    return ask(f"{at}/{path}", "POST", data, headers={"authorization": f"Bearer {token}"}, timeout=30)


def single_on(box, one):
    """The one login, see single.py. Tdarr wants to be told which address belongs to which account."""
    boss(box, "admin/sso/oidc", {"enabled": True, "credentials": {"issuer": one["issuer"], "client_id": one["id"], "client_secret": one["secret"], "redirect_uri": f"{one['base']}/api/v2/public/auth/sso/oidc/callback"}})
    boss(box, "admin/login-methods", {"username": box.login("tdarr")[0], "localAuthEnabled": True, "sso": [{"provider": "oidc", "email": box.email}]})


def single_off(box):
    boss(box, "admin/sso/oidc", {"enabled": False})


def store(box, table, how, key=None, values=None):
    return talk(box, "cruddb", {"collection": table, "mode": how, **({"docID": key} if key else {}), **({"obj": values} if values is not None else {})})


def library(kind, options, order):
    night = options.get("when") == "night"
    rule = lambda n, name, more: {"_id": f"plugin{n}", "id": f"Tdarr_Plugin_oneclickarr_{name}", "checked": True, "source": "Local", "priority": n, "InputsDB": more}  # noqa: E731
    return {
        "_id": f"oneclickarr-{kind}", "name": KINDS[kind], "priority": order, "folder": f"/data/media/{kind}", "foldersToIgnore": "", "foldersToIgnoreCaseInsensitive": False, "cache": "/data/tdarr-work", "output": "", "container": ".mkv", "containerFilter": "mkv,mp4,m4v,mov",
        "folderToFolderConversion": False, "folderToFolderConversionDeleteSource": False, "folderToFolderRecordHistory": True, "copyIfConditionsMet": False, "createdAt": 1767225600000,
        "folderWatching": False, "useFsEvents": False, "folderWatchScanInterval": 30, "scheduledScanFindNew": True, "scanOnStart": True, "scannerThreadCount": 1, "scanButtons": True, "scanFound": "", "navItemSelected": "navSourceFolder",
        "processLibrary": True, "processTranscodes": True, "processHealthChecks": False, "exifToolScan": False, "mediaInfoScan": True, "closedCaptionScan": False, "filterHardlinked": True,
        "pluginIDs": [rule(0, "smaller", {"quality": QUALITY[options.get("quality", "same")]}), rule(1, "check", {})], "pluginCommunity": False, "handbrake": False, "ffmpeg": True, "handbrakescan": False, "ffmpegscan": True, "preset": "",
        "decisionMaker": {"settingsPlugin": True, "settingsFlows": False, "settingsVideo": False, "videoExcludeSwitch": True, "video_codec_names_exclude": [], "video_size_range_include": {"min": 0, "max": 100000}, "video_height_range_include": {"min": 0, "max": 3000}, "video_width_range_include": {"min": 0, "max": 4000},
                          "settingsAudio": False, "audioExcludeSwitch": True, "audio_codec_names_exclude": [], "audio_size_range_include": {"min": 0, "max": 10}},
        "schedule": [{"_id": f"{d}:{h:02}-{(h + 1) % 24:02}", "checked": not night or 1 <= h < 7} for d in DAYS for h in range(24)]}


def set_up(box):
    own = box.own("tdarr")
    options, want = own.get("options", {}), {"quality": own.get("options", {}).get("quality", "same"), "when": own.get("options", {}).get("when", "always")}
    own_name(box)
    nodes = talk(box, "get-nodes") or {}
    if not nodes:
        raise Snag("The part that does the work has not started yet.")
    have = {x["_id"] for x in store(box, "LibrarySettingsJSONDB", "getAll") or []}
    if not own.get("made"):  # it rests until somebody presses Start
        store(box, "SettingsGlobalJSONDB", "update", "globalsettings", {"pauseAllNodes": True, "autoAcceptTranscodes": True, "processPriority": "low", "pluginAutoUpdate": False, "autoUpdateServer": False, "autoUpdateNodes": False, "autoPauseIfCacheFull": True, "autoPauseIfCacheFullThreshold": SPARE})
    for key in nodes:
        if (nodes[key].get("workerLimits") or {}).get("transcodecpu") != 1 and not own.get("workers"):
            talk(box, "update-node", {"nodeID": key, "nodeUpdates": {"workerLimits": {"healthcheckcpu": 0, "healthcheckgpu": 0, "transcodecpu": 1, "transcodegpu": 0}}})
    own["workers"] = True
    for n, kind in enumerate(KINDS):
        one = library(kind, options, n)
        if one["_id"] not in have:
            if own.get("made"):  # the person took it away
                continue
            store(box, "LibrarySettingsJSONDB", "insert", one["_id"], one)
            talk(box, "scan-files", {"scanConfig": {"dbID": one["_id"], "arrayOrPath": one["folder"], "mode": "scanFindNew"}})
        elif own.get("made") != want:
            store(box, "LibrarySettingsJSONDB", "update", one["_id"], {"pluginIDs": one["pluginIDs"], "schedule": one["schedule"]})
    own["made"] = want


def feed(box):
    rests = rarely("tdarr rests", lambda: (store(box, "SettingsGlobalJSONDB", "getAll") or [{}])[0].get("pauseAllNodes"), 10)
    now, nodes = (store(box, "StatisticsJSONDB", "getAll") or [{}])[0], talk(box, "get-nodes") or {}
    waits, done, wrong = (int(now.get(f"table{n}Count") or 0) for n in (1, 2, 3))
    rows = []
    for node in nodes.values():
        for w in (node.get("workers") or {}).values():
            part = min(100, max(0, float(w.get("percentage") or 0)))
            name = os.path.basename(w.get("originalfile", {}).get("_id") if isinstance(w.get("originalfile"), dict) else w.get("originalfile") or w.get("file") or "A video")
            rows.append({"name": name, "text": f"Ready in {w['ETA']}" if w.get("ETA") and w["ETA"] != "Calculating..." and part else "Has just begun", "word": f"{part:.0f}%", "state": "running"})
    if wrong:
        rows.append({"name": many(wrong, "video") + " could not be made smaller", "text": "The old file is still there, unchanged. Tdarr says why under Transcode: Error/Cancelled.", "word": "Left alone", "state": "stopped", "to": "/", "acts": [{"id": "again", "name": "Try again", "icon": "rotate-cw", "key": "all"}]})
    saved, everything = float(now.get("sizeDiff") or 0) * 2 ** 30, waits + done + wrong
    night = box.own("tdarr").get("options", {}).get("when") == "night"
    full = rests == "cache"  # Tdarr stopped by itself
    text = f"Stopped, because the disk has less than {SPARE} GB free. Make room, then press Start." if full else ("Rests. Press Start when you want it to begin." if waits or not everything else "Rests, and has nothing to do.") if rests else "Works right now." if rows and rows[0]["state"] == "running" else "Works at night, from 1 to 7 o'clock." if waits and night else "Everything is done. New videos follow by themselves." if everything and not waits else "Looks through your videos."
    return {"text": text, "rings": [((done + wrong) / everything, "good", f"{(done + wrong) / everything:.0%}", "looked after")] if everything else [], "show": [("Room saved", room(saved) if saved > 1e6 else "0 MB"), ("Waiting", waits), ("Done", done)], "rows": rows,
            "acts": [{"id": "go", "name": "Start", "icon": "play"}] if rests else [{"id": "rest", "name": "Pause", "icon": "pause"}]}, [f"Needs {SPARE} GB of free room to work in."] if full else []


def room_here(desk):
    """Free GB where it works, or None when that can't be told."""
    try:
        at = os.statvfs(os.environ.get("HOST_ROOT", "/host") + desk.real(desk.state["settings"]["data"]))
        return at.f_bavail * at.f_frsize / 2 ** 30
    except (OSError, KeyError):
        return None


def act(desk, box, act_, asked):
    if act_ not in ("go", "rest", "again"):
        raise No("Unknown button.")
    if act_ == "again":
        found = talk(box, "client/status-tables", {"start": 0, "pageSize": 1000, "filters": [], "sorts": [], "opts": {"table": "table3"}}) or {}
        for one in found.get("array", []):
            store(box, "FileJSONDB", "update", one["_id"], {"TranscodeDecisionMaker": "Queued"})
        return
    free = room_here(desk) if act_ == "go" else None
    if free is not None and free < SPARE:
        raise No(f"Your disk has {free:.0f} GB free, and Tdarr needs {SPARE} GB to work in. Make some room first.")
    store(box, "SettingsGlobalJSONDB", "update", "globalsettings", {"pauseAllNodes": act_ == "rest"})
    if act_ == "go":
        for kind in KINDS:
            talk(box, "scan-files", {"scanConfig": {"dbID": f"oneclickarr-{kind}", "arrayOrPath": f"/data/media/{kind}", "mode": "scanFindNew"}})
    connect.kept.pop("tdarr rests", None)


connect.PREPARE["tdarr"] = prepare
connect.ALONE["tdarr"] = set_up
FEEDS["tdarr"] = feed
