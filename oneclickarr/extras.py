"""Dozzle, Speedtest Tracker, Cleanuparr, Recyclarr and Kometa: their first settings, their links, and what they show on the Status page.

Everything about one app is in one chapter here. At the end each function is handed to the module that calls it.
"""
import base64
import ctypes
import datetime
import glob
import hashlib
import json
import os
import re
import secrets
import time
import zlib

from . import connect, engine
from .connect import Later, Snag, Stranger, arr, key_of, rarely, strange
from .drives import No
from .feeds import FEEDS, ago, fewer, many, seconds
from .net import Refused, ask

HOST = os.environ.get("HOST_ROOT", "/host")


def bcrypt(password):
    """A password as many apps keep it. The system library knows how."""
    make = ctypes.CDLL(None).crypt
    make.restype = ctypes.c_char_p
    letters = "./ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    made = make(password.encode()[:72], ("$2b$11$" + "".join(secrets.choice(letters) for _ in range(21)) + "u").encode())
    if not made or not made.startswith(b"$2b$11$"):
        raise Snag("This computer could not make a password for it.")
    return "$2a$" + made.decode()[4:]


def write_own(box, app, name, text):
    """Writes a settings file, unless the person changed it by hand since the last time. True when it is new."""
    path, own = os.path.join(box.config(app), name), box.own(app)
    try:
        with open(path, encoding="utf-8") as f:
            now = f.read()
    except FileNotFoundError:
        now = None
    if now == text:
        return False
    if now is not None and own.get("wrote") and own["wrote"] != hashlib.sha256(now.encode()).hexdigest():
        raise connect.Apart(f"You changed {name} of {box.name(app)} yourself, so OneClickarr leaves it as it is.")
    box.write(path, text)
    own["wrote"] = hashlib.sha256(text.encode()).hexdigest()
    box.desk.save()
    return True


# ---- Dozzle: the logs ----

RULES = [{"name": "A serious error", "logExpression": 'level == "fatal"', "cooldown": 3600}, {"name": "Ran out of memory", "eventExpression": 'name == "oom"', "cooldown": 600}]


def prepare_dozzle(box):
    path = os.path.join(box.config("dozzle"), "users.yml")
    if not os.path.exists(path):
        box.write(path, json.dumps({"users": {box.user: {"name": box.user, "password": bcrypt(box.password)}}}, indent=1) + "\n")


def dozzle(box, path, method="GET", data=None):
    def sign_in():
        user, password = box.login("dozzle")
        got = ask(f"{box.url('dozzle')}/api/token", "POST", form={"username": user, "password": password}, ok=False)
        if got.status >= 500:
            raise Refused(got.status, got.body)
        if got.status != 200:
            raise Stranger("Dozzle does not know the login that OneClickarr has for it.")
        return got.cookies()
    for again in (True, False):
        try:
            return ask(f"{box.url('dozzle')}/api/{path}", method, data, headers={"Cookie": rarely("dozzle in", sign_in, 3600, 3600)}).json()
        except Refused as e:
            connect.kept.pop("dozzle in", None)
            if e.status != 401 or not again:
                raise


def link_dozzle_messages(box):
    c, all_ = box.channel, dozzle(box, "notifications/dispatchers")
    head = {"Authorization": f"Bearer {c['token']}"} if c["token"] else {}
    want = {"name": "ntfy", "type": "webhook", "url": box.url("ntfy", "dozzle"), "headers": head,
            "template": json.dumps({"topic": c["topic"], "title": "{{ .Container.Name }}: {{ .Subscription.Name }}", "message": "{{ .Detail }}", "priority": 4})}
    mine = next((d for d in all_ if d["name"] == "ntfy"), None)
    if mine and box.there("dozzle") and c["topic"] in (mine.get("template") or ""):
        return
    if not mine:
        mine = dozzle(box, "notifications/dispatchers", "POST", want)
    elif mine.get("template") != want["template"] or mine.get("url") != want["url"]:
        dozzle(box, f"notifications/dispatchers/{mine['id']}", "PUT", want)
    known = {r["name"] for r in dozzle(box, "notifications/rules")}
    if box.own("dozzle").get("rules"):  # the person may have taken one away on purpose
        return
    for r in RULES:
        if r["name"] not in known:
            dozzle(box, "notifications/rules", "POST", {"enabled": True, "dispatcherId": mine["id"], "containerExpression": "true", **r})
    box.own("dozzle")["rules"] = True


def try_dozzle(box):
    mine = next((d for d in dozzle(box, "notifications/dispatchers") if d["name"] == "ntfy"), None)
    if not mine:
        raise Snag("It has no connection to ntfy.")
    c = box.channel
    got = dozzle(box, "notifications/test-webhook", "POST", {"url": mine["url"], "headers": mine.get("headers") or {}, "template": json.dumps({"topic": c["topic"], "title": "Dozzle: this is a test", "message": "Messages from Dozzle arrive here."})})
    if got and not got.get("success", True):
        raise Snag(f"Dozzle said: {got.get('error') or 'it did not work'}")


def feed_dozzle(box):
    rules, rows = dozzle(box, "notifications/rules"), []
    for r in rules:
        last = r.get("lastTriggeredAt")
        when = seconds(last) if last and not last.startswith("0001") else None
        fresh = bool(when) and time.time() - when < 86400
        n = r.get("triggerCount") or 0
        rows.append({"name": r["name"], "text": f"{many(n, 'time')} since Dozzle started, last {ago(when)}" if when else "Has not happened since Dozzle started", "word": "Off" if not r["enabled"] else "Look" if fresh else "Quiet",
                     "state": "stopped" if not r["enabled"] else "problem" if fresh else "running", "to": "/notifications"})
    bad = sum(1 for r in rows if r["state"] == "problem")
    return {"text": "One of your apps wrote down something serious today." if bad else "No serious errors in the logs today." if rows else "Has no rules yet, so it only shows the logs.", "show": [("Rules", len(rows))], "rows": rows}, []


# ---- Speedtest Tracker ----

START = "chdir('/app/www'); require 'vendor/autoload.php'; $app = require 'bootstrap/app.php'; $app->make(Illuminate\\Contracts\\Console\\Kernel::class)->bootstrap(); "


def laravel(box, code, env):
    worked, text = box.run("speedtest", ["-u", "abc", "-e", "CODE", *(x for k in env for x in ("-e", k))], ["sh", "-c", 'exec php -r "$CODE"'], {"CODE": START + code, **env})
    if not worked:
        raise Snag(f"Speedtest Tracker said: {text[-240:]}")
    return text


def prepare_speedtest(box):
    own = box.own("speedtest").setdefault("secrets", {})
    kept = box.desk.state.setdefault("remembered", {}).setdefault("speedtest", {})
    own["app"] = kept["app"] = own.get("app") or kept.get("app") or base64.b64encode(secrets.token_bytes(32)).decode()
    path = os.path.join(box.config("speedtest"), "nginx/site-confs/default.conf")
    if not os.path.exists(f"{HOST}/proc/1/net/if_inet6") and not os.path.exists(path):  # its web server does not start on a computer without IPv6
        worked, text = engine.command(["run", "--rm", "--network", "none", "--entrypoint", "cat", box.desk.apps["speedtest"]["services"]["speedtest"]["image"], "/defaults/nginx/site-confs/default.conf.sample"], timeout=60)
        if worked and "listen 80" in text:
            box.write(path, "\n".join(line for line in text.splitlines() if "listen [::]" not in line) + "\n")


def set_up_speedtest(box):
    own = box.own("speedtest")
    if not own.get("secrets", {}).get("api_key"):
        text = laravel(box, "$u = App\\Models\\User::first(); if (!$u) { fwrite(STDERR, 'It has no account yet'); exit(1); } echo 'key:', $u->createToken('OneClickarr', ['results:read', 'speedtests:run', 'ookla:list-servers'])->plainTextToken;", {})
        found = re.search(r"key:(\S+)", text)
        if not found:
            raise Snag("Speedtest Tracker gave no key.")
        own.setdefault("secrets", {})["api_key"] = found[1]
        box.desk.save()
    options = own.get("options", {})
    limits = [int(options.get("down") or 0), int(options.get("up") or 0)]
    if own.get("limits") != limits:
        laravel(box, "$t = new App\\Settings\\ThresholdSettings; $t->absolute_download = (float) getenv('DOWN'); $t->absolute_upload = (float) getenv('UP'); $t->absolute_ping = $t->absolute_ping ?? 0; $t->absolute_enabled = $t->absolute_download > 0 || $t->absolute_upload > 0 || $t->absolute_ping > 0; $t->save();",
                {"DOWN": str(limits[0]), "UP": str(limits[1])})
        own["limits"] = limits
    if not own.get("measured"):
        speedtest(box, "speedtests/run", "POST")
        own["measured"] = True


def speedtest(box, path, method="GET"):
    return ask(f"{box.url('speedtest')}/api/v1/{path}", method, headers={"Authorization": f"Bearer {key_of('speedtest', box)}"}).json()


def slow_internet(desk):
    """Its own ntfy messages are about to be taken out by its makers, so OneClickarr tells. One slow test can be somebody's download, so it measures once more first."""
    if desk.health.get("speedtest", {}).get("state") != "running" or not any(desk.state["apps"]["speedtest"].get("limits") or []):
        return {}
    box, wrong, text = desk.box(), None, ""
    try:
        done = [r for r in rarely("speed tests", lambda: speedtest(box, "results?per.page=60&sort=-created_at"), 15)["data"] if r["status"] == "completed"]
        if done:
            age, low = time.time() - clock(done[0]["created_at"]), [r.get("healthy") is False for r in done[:2]]
            wrong = False if not low[0] else True if low == [True, True] else None
            text = f"Two tests in a row were too slow. The last one: {fast(done[0]['download_bits'])} download, {fast(done[0]['upload_bits'])} upload."
            if low[0] and low != [True, True] and 900 < age < 7200 and box.own("speedtest").get("again") != done[0]["id"]:
                box.own("speedtest")["again"] = done[0]["id"]
                speedtest(box, "speedtests/run", "POST")
    except (Refused, Snag, KeyError, ValueError, TypeError):
        pass
    return {("spoken", "speedtest"): (wrong, "slow", "Your internet is slow", text, "Your internet is as fast as it should be again")}


def fast(bits):
    m = (bits or 0) / 1e6
    return f"{m / 1000:.1f} Gbit/s" if m >= 1000 else f"{m:.0f} Mbit/s" if m >= 10 else f"{m:.1f} Mbit/s"


def feed_speedtest(box):
    found = rarely("speed tests", lambda: speedtest(box, "results?per.page=60&sort=-created_at"), 15)["data"]
    acts = [{"id": "run", "name": "Measure now", "icon": "gauge"}]
    if not found:
        return {"text": "The first test is on its way.", "show": [], "rows": [], "acts": acts}, []
    rows, good = [], [r for r in found if r["status"] == "completed"]
    waiting = found[0]["status"] in ("waiting", "started", "checking", "running", "benchmarking")
    for r in found[:20]:
        if r["status"] == "completed":
            slow = r.get("healthy") is False
            rows.append({"name": f"{fast(r['download_bits'])} down, {fast(r['upload_bits'])} up", "text": f"Answers in {round(r['ping'] or 0)} ms", "word": ago(clock(r["created_at"])), "state": "problem" if slow else "running"})
        elif r["status"] == "failed":
            rows.append({"name": "This test did not work", "text": ((r.get("data") or {}).get("message") or "The test server did not answer")[:160], "word": ago(clock(r["created_at"])), "state": "stopped"})
    if not good:
        return {"text": "Measuring now." if waiting else "No test has worked yet.", "show": [], "rows": rows, "acts": acts}, []
    now, best = good[0], max(r["download_bits"] or 0 for r in good) or 1
    warn = now.get("healthy") is False
    text = "Measuring now." if waiting else "The last one was slower than you want." if warn else f"Measured {ago(clock(now['created_at'], box))}."
    return {"text": text, "rings": [((now["download_bits"] or 0) / best, "warm" if warn else "use", fast(now["download_bits"]), "download")], "show": [("Upload", fast(now["upload_bits"])), ("Answers in", f"{round(now['ping'] or 0)} ms"), ("Usual download", fast(sorted(r["download_bits"] or 0 for r in good)[len(good) // 2]))],
            "line": {"values": fewer([round((r["download_bits"] or 0) / 1e6, 1) for r in good][::-1], 30), "label": "Download in Mbit/s"} if len(good) > 2 else None, "rows": rows, "acts": acts}, []


def clock(text):
    """Its times carry no zone. They are in UTC."""
    return datetime.datetime.fromisoformat(text).replace(tzinfo=datetime.UTC).timestamp()


def act_speedtest(desk, box, act, asked):
    if act != "run":
        raise No("Unknown button.")
    speedtest(box, "speedtests/run", "POST")
    connect.kept.pop("speed tests", None)


# ---- Cleanuparr: downloads that never get done ----

WRONG = ["no files found are eligible", "potentially dangerous", "executable file", "is a sample", "not an upgrade", "unable to extract", "archive"]
FAKES = "https://cleanuparr.pages.dev/static/blacklist"


def cleanuparr(box, path, method="GET", data=None):
    return ask(f"{box.url('cleanuparr')}/api/{path}", method, data, headers={"X-Api-Key": key_of("cleanuparr", box)}, timeout=40).json()


def set_up_cleanuparr(box):
    url, own = f"{box.url('cleanuparr')}/api", box.own("cleanuparr")
    if not own.get("secrets", {}).get("api_key"):
        login = dict(zip(("username", "password"), box.login("cleanuparr")))
        if not ask(f"{url}/auth/status").json().get("setupCompleted"):
            ask(f"{url}/auth/setup/account", "POST", login)
            ask(f"{url}/auth/setup/complete", "POST", {})
        try:
            got = ask(f"{url}/auth/login", "POST", login).json()
        except Refused as e:
            raise strange(e, "Cleanuparr does not know the login that OneClickarr has for it.") from None
        token = (got.get("tokens") or {}).get("accessToken")
        if not token:
            raise Stranger("Cleanuparr does not know the login that OneClickarr has for it.")
        own.setdefault("secrets", {})["api_key"] = ask(f"{url}/account/api-key", headers={"Authorization": f"Bearer {token}"}).json()["apiKey"]
        box.desk.save()
    options = own.get("options", {})
    want = [int(options.get("wait") or 3), bool(options.get("fakes", True))]
    if own.get("rules") == want:
        return
    strikes = want[0] * 12  # it looks every five minutes
    q = cleanuparr(box, "configuration/queue_cleaner")
    q.update(enabled=True, downloadingMetadataMaxStrikes=strikes)
    q["errored"].update(maxStrikes=3, ignorePrivate=True)
    q["failedImport"].update(maxStrikes=3, ignorePrivate=True, patternMode="Include", patterns=WRONG)
    cleanuparr(box, "configuration/queue_cleaner", "PUT", q)
    g = cleanuparr(box, "configuration/general")
    if g.get("strikeInactivityWindowHours", 0) < 48:
        cleanuparr(box, "configuration/general", "PUT", {**g, "strikeInactivityWindowHours": 48})
    rule = {"name": "Nothing arrives", "enabled": True, "maxStrikes": strikes, "privacyType": "Public", "minCompletionPercentage": 0, "maxCompletionPercentage": 100, "resetStrikesOnProgress": True, "minimumProgress": None, "deletePrivateTorrentsFromClient": False}
    old = next((r for r in cleanuparr(box, "queue-rules/stall") if r["name"] == rule["name"]), None)
    cleanuparr(box, f"queue-rules/stall/{old['id']}" if old else "queue-rules/stall", "PUT" if old else "POST", rule)
    m = cleanuparr(box, "configuration/malware_blocker")
    m.update(enabled=want[1], cronExpression="0 * * * * ?", useAdvancedScheduling=True, ignorePrivate=True, deleteIfAnyFileBlocked=False)
    for a in ("sonarr", "radarr", "lidarr"):
        m[a].update(enabled=want[1] and a != "lidarr", blocklistType="Blacklist", blocklistPath=FAKES)
    cleanuparr(box, "configuration/malware_blocker", "PUT", m)
    own["rules"] = want


def link_cleanuparr(app, box):
    have = cleanuparr(box, f"configuration/{app}")["instances"]
    want = {"enabled": True, "name": box.name(app), "url": box.url(app, "cleanuparr"), "apiKey": key_of(app, box), "version": arr_version(app, box)}
    old = next((i for i in have if i["name"] == want["name"]), None)
    if old and old["url"].rstrip("/") == want["url"].rstrip("/"):
        return
    cleanuparr(box, f"configuration/{app}/instances/test", "POST", want)
    cleanuparr(box, f"configuration/{app}/instances" + (f"/{old['id']}" if old else ""), "PUT" if old else "POST", want)


def arr_version(app, box):
    return int(arr(app, box, "system/status")["version"].split(".")[0])


def link_cleanuparr_download(box):
    host, (user, password) = box.url("qbittorrent", "cleanuparr"), box.login("qbittorrent")
    old = next((c for c in cleanuparr(box, "configuration/download_client")["clients"] if c["typeName"] == "qBittorrent"), None)
    if old and str(old.get("host") or "").rstrip("/") == host:
        return
    want = {"enabled": True, "name": box.name("qbittorrent"), "typeName": "qBittorrent", "type": "Torrent", "host": host, "username": user, "password": password}
    cleanuparr(box, "configuration/download_client" + (f"/{old['id']}" if old else ""), "PUT" if old else "POST", want)


def crc(text):
    """Shows whether a key is still the same, without keeping it twice."""
    return zlib.crc32(text.encode())


def link_cleanuparr_usenet(box):
    want = {"enabled": True, "name": box.name("sabnzbd"), "typeName": "Sabnzbd", "type": "Usenet", "host": box.url("sabnzbd", "cleanuparr"), "apiKey": key_of("sabnzbd", box)}
    old = next((c for c in cleanuparr(box, "configuration/download_client")["clients"] if c["typeName"] == "Sabnzbd"), None)
    if old and str(old.get("host") or "").rstrip("/") == want["host"] and box.own("cleanuparr").get("usenet") == crc(want["apiKey"]):
        return
    cleanuparr(box, "configuration/download_client/test", "POST", want)
    cleanuparr(box, "configuration/download_client" + (f"/{old['id']}" if old else ""), "PUT" if old else "POST", want)
    box.own("cleanuparr")["usenet"] = crc(want["apiKey"])


def link_cleanuparr_messages(box):
    c = box.channel
    old = next((p for p in cleanuparr(box, "configuration/notification_providers")["providers"] if p["type"] == "Ntfy"), None)
    if old and old["configuration"].get("topics") == [c["topic"]]:
        return
    want = {"name": "ntfy", "isEnabled": True, "onQueueItemDeleted": True, "serverUrl": box.url("ntfy", "cleanuparr"), "topics": [c["topic"]], "authenticationType": "AccessToken" if c["token"] else "None", "username": "", "password": "", "accessToken": c["token"] or "", "priority": "Default", "tags": []}
    if old:
        want.update({k: v for k, v in (old.get("events") or {}).items() if k != "onQueueItemDeleted" or not v}, isEnabled=old["isEnabled"])
    cleanuparr(box, "configuration/notification_providers/ntfy" + (f"/{old['id']}" if old else ""), "PUT" if old else "POST", want)


def try_cleanuparr(box):
    c = box.channel
    cleanuparr(box, "configuration/notification_providers/ntfy/test", "POST", {"serverUrl": box.url("ntfy", "cleanuparr"), "topics": [c["topic"]], "authenticationType": "AccessToken" if c["token"] else "None", "username": "", "password": "", "accessToken": c["token"] or "", "priority": "Default", "tags": []})


REASONS = {"Stalled": "Nothing arrived for hours", "DownloadingMetadata": "Nobody had it", "FailedImport": "It could not be sorted in", "AllFilesBlocked": "It was a fake", "SlowSpeed": "It was too slow", "SlowTime": "It would have taken too long", "Errored": "It was broken", "DownloadFailed": "It could not be loaded or unpacked", "MalwareFileFound": "It was a fake"}


def spaced(word):
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(word)).capitalize()


def feed_cleanuparr(box):
    gone = rarely("cleaned", lambda: cleanuparr(box, "events?eventType=QueueItemDeleted&pageSize=30"), 20)["items"]
    strikes = rarely("strikes", lambda: cleanuparr(box, "strikes?pageSize=100"), 20)["items"]
    rows = []
    for d in strikes:
        if d.get("isRemoved") or d.get("isMarkedForRemoval") or time.time() - seconds(d["latestStrikeAt"]) > 900:
            continue
        rows.append({"name": d.get("title") or "A download", "text": "Nothing arrives right now. It is removed if that does not change.", "word": "Watched", "state": "starting"})
    week = 0
    for e in gone:
        when, why = seconds(e["timestamp"]), str(e.get("deleteReason") or "")
        week += time.time() - when < 7 * 86400
        rows.append({"name": e.get("itemTitle") or "A download", "text": REASONS.get(why) or spaced(why) or "Removed", "word": ago(when), "state": "stopped"})
    watched = sum(1 for r in rows if r["state"] == "starting")
    return {"text": f"Removed {many(week, 'download')} this week." if week else f"Watches {many(watched, 'download')} that get nothing right now." if watched else "All downloads look healthy.", "show": [("Watched now", watched), ("Removed this week", week)], "rows": rows}, []


# ---- Recyclarr: which version is best ----

ADVICE = {"sonarr": {"1080": ("72dae194fc92bf828f32cde7744e51a1", "WEB-1080p"), "2160": ("d1498e7d189fbe6c7110ceaabb7473e6", "WEB-2160p")},
          "radarr": {"1080": ("d1d67249d3890e49bc12e275d989a7e9", "HD Bluray + WEB"), "2160": ("64fb5f9858489bdac2af690e27c8f42f", "UHD Bluray + WEB")}}


def link_recyclarr(app, box):
    size, body = box.own("recyclarr").get("options", {}).get("size", "1080"), {}
    for a in ("sonarr", "radarr"):
        if a in box.desk.state["apps"]:
            try:
                body[a] = {a: {"base_url": box.url(a, "recyclarr"), "api_key": key_of(a, box), "quality_definition": {"type": {"sonarr": "series", "radarr": "movie"}[a]}, "quality_profiles": [{"trash_id": ADVICE[a][size][0]}]}}
            except Snag:
                if a == app:
                    raise
    write_own(box, "recyclarr", "recyclarr.yml", json.dumps(body, indent=1) + "\n")
    done = box.own("recyclarr").setdefault("synced", {})
    if done.get(app) != size:
        sync(box, app)
        done[app] = size


def sync(box, *apps):
    worked, text = box.run("recyclarr", [], ["recyclarr", "sync", *apps, "--log"], {}, timeout=300)
    if not worked:
        if "unable to access" in text:
            raise Later("Recyclarr could not reach GitHub, where the advice comes from.")
        wrong = [line.split("]", 1)[-1].strip() for line in text.splitlines() if "[ERR]" in line or "[FTL]" in line]
        raise Snag(f"Recyclarr said: {(wrong or [text])[-1][:240]}")


def link_recyclarr_seerr(box):
    """New requests get the good profile. What was asked for before keeps its own."""
    if not box.own("recyclarr").get("options", {}).get("seerr", True) or box.there("seerr"):
        return False
    if not ask(f"{box.url('seerr')}/api/v1/settings/public").json()["initialized"]:
        raise Later("Seerr waits for its first sign-in.")
    size, told = box.own("recyclarr").get("options", {}).get("size", "1080"), box.own("recyclarr").setdefault("told", {})
    for a in ("sonarr", "radarr"):
        name = ADVICE[a][size][1]
        if a not in box.desk.state["apps"] or told.get(a) == name:
            continue
        good = next((p for p in arr(a, box, "qualityprofile") if p["name"] == name), None)
        there = connect.seerr(box, f"settings/{a}")
        if not good or not there:
            raise Later(f"Seerr does not know {box.name(a)} yet.")
        for one in there:
            if one["isDefault"] and not one["is4k"]:
                connect.seerr(box, f"settings/{a}/{one['id']}", "PUT", {**{k: v for k, v in one.items() if k != "id"}, "activeProfileId": good["id"], "activeProfileName": name})
        told[a] = name


def feed_recyclarr(box):
    """Its own files say when it ran and what it did."""
    files = sorted(glob.glob(os.path.join(box.config("recyclarr"), "logs/cli/*.debug.log")), key=os.path.getmtime)
    acts, rows, last = [{"id": "sync", "name": "Look for new advice", "icon": "refresh-cw"}], [], None
    for path in files[-20:][::-1]:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read(400000)
        did, bad = re.findall(r"(\w+): Completed at", text), re.findall(r"\[?(?:[\d:]+ )?(?:ERR|FTL)\] (.*)", text)
        if not did and not bad:
            continue
        when = os.path.getmtime(path)
        last = last or (when, bool(bad))
        new = sum(int(n) for n in re.findall(r"(?:Created|Updated) (\d+) (?:New |Existing )?(?:Custom Formats|Profiles)", text, re.I))
        rows.append({"name": f"Brought {many(new, 'change')}" if new else "Something went wrong" if bad else "Nothing new", "text": bad[-1][:160] if bad else " and ".join(box.name(a) for a in dict.fromkeys(did) if a in box.desk.apps), "word": ago(when), "state": "problem" if bad and len(rows) == 0 else "running" if new else "stopped"})
        if len(rows) == 7:
            break
    if not last:
        return {"text": "Looks for new advice every night. It has not looked yet.", "show": [], "rows": [], "acts": acts}, []
    size = box.own("recyclarr").get("options", {}).get("size", "1080")
    return {"text": "The last look did not work." if last[1] else f"Up to date. Last looked {ago(last[0])}.", "show": [(box.name(a), ADVICE[a][size][1]) for a in ("sonarr", "radarr") if a in box.desk.state["apps"]], "rows": rows, "acts": acts}, []


def act_recyclarr(desk, box, act, asked):
    if act != "sync":
        raise No("Unknown button.")

    def work(job):
        desk.step(job, "Recyclarr reads the newest advice")
        try:
            sync(box)
        except Snag as e:
            raise No(str(e)) from None
        desk.again_soon("recyclarr")
    return desk.queue("Looking for new advice", work, ["recyclarr"], quiet=True)


# ---- Kometa: collections in Plex ----

def kometa_file(box):
    """Everything Kometa has to know, in one file. It is written again when something changes."""
    desk, options = box.desk, box.own("kometa").get("options", {})
    url, token = box.url("plex", "kometa"), key_of("plex", box)
    found = ask(f"{box.url('plex')}/library/sections", headers={"X-Plex-Token": token, "Accept": "application/json"}).json()["MediaContainer"].get("Directory") or []
    libraries = {}
    for one in found:
        if one["type"] not in ("movie", "show"):
            continue
        film = one["type"] == "movie"
        files = [*(["basic", "tmdb"] if options.get("charts", True) else []), *(["franchise"] if options.get("series", True) else []), *((["oscars", "golden", "bafta"] if film else ["emmy", "golden"]) if options.get("awards") else [])]
        libraries[one["title"]] = {"collection_files": [{"default": f} for f in files], **({"overlay_files": [{"default": "resolution"}]} if options.get("overlays") else {"remove_overlays": True} if box.own("kometa").get("had_overlays") else {})}
    if not libraries:
        raise Later("Plex has no library for movies or shows yet.")
    if options.get("overlays"):
        box.own("kometa")["had_overlays"] = True
    c = box.channel if "ntfy" in desk.state["apps"] else None
    ntfy = {"ntfy": {"url": box.url("ntfy", "kometa"), "topic": c["topic"], "token": c["token"] or "none"}, "webhooks": {"error": "ntfy"}} if c else {}
    body = {"libraries": libraries, "settings": {"cache": True, "cache_expiration": 60, "sync_mode": "sync", "minimum_items": 2, "delete_below_minimum": True, "delete_not_scheduled": False, "missing_only_released": True, "show_missing": False, "save_report": False, "run_order": ["operations", "metadata", "collections", "overlays"]},
            "plex": {"url": url, "token": token, "timeout": 60, "db_cache": None, "clean_bundles": False, "empty_trash": False, "optimize": False, "verify_ssl": True}, "tmdb": {"apikey": options.get("tmdb", ""), "language": "en", "cache_expiration": 60}, **ntfy}
    return json.dumps(body, indent=1) + "\n"


def link_kometa(box):
    if write_own(box, "kometa", "config.yml", kometa_file(box)) and not box.own("kometa").get("ran"):
        run_kometa(box)
        box.own("kometa")["ran"] = True


def link_kometa_messages(box):
    write_own(box, "kometa", "config.yml", kometa_file(box))


def run_kometa(box):
    worked, text = engine.command(["exec", "-d", box.desk.container("kometa"), "python3", "kometa.py", "--run"], timeout=60)
    if not worked:
        raise Snag(f"Kometa said: {text[-200:]}")


def feed_kometa(box):
    acts, rows = [{"id": "run", "name": "Run now", "icon": "play"}], []
    base = os.path.join(box.config("kometa"), "logs")
    files = [p for p in [f"{base}/meta.log", *(f"{base}/meta-{n}.log" for n in range(1, 8))] if os.path.exists(p)]
    busy = False
    for n, path in enumerate(files):
        with open(path, "rb") as f:
            size = f.seek(0, 2)
            f.seek(max(0, size - 3_000_000))
            text = f.read().decode(errors="replace")
        end, when = re.search(r"Run Time: ([\d:]+)", text[text.rfind("Start Time:"):] if "Start Time:" in text else ""), os.path.getmtime(path)
        made = len(re.findall(r"Finished .+ Collection\b", text))
        wrong = len(re.findall(r"\[(?:ERROR|CRITICAL)\]", text))
        if not end:
            busy = busy or n == 0 and time.time() - when < 300 and made > 0
            continue
        rows.append({"name": f"Looked after {many(made, 'collection')}", "text": f"Took {end[1]}" + (f", {many(wrong, 'line')} with an error in its log" if wrong else ""), "word": ago(when), "state": "running" if made else "problem"})
    if not rows:
        return {"text": "Runs for the first time now. That can take an hour." if busy or box.own("kometa").get("ran") else "Runs every night at 5 o'clock.", "show": [], "rows": [], "acts": acts}, []
    return {"text": "Runs right now." if busy else "Runs every night at 5 o'clock.", "show": [("Last time", rows[0]["word"])], "rows": rows, "acts": [] if busy else acts}, []


def act_kometa(desk, box, act, asked):
    if act != "run":
        raise No("Unknown button.")
    run_kometa(box)


# ---- Who calls what ----

connect.PREPARE.update({"dozzle": prepare_dozzle, "speedtest": prepare_speedtest})
connect.ALONE.update({"speedtest": set_up_speedtest, "cleanuparr": set_up_cleanuparr})
connect.TRIES.update({"dozzle": try_dozzle, "cleanuparr": try_cleanuparr})
connect.MORE += [("dozzle", "ntfy", link_dozzle_messages),
                 *((("cleanuparr", a, lambda box, a=a: link_cleanuparr(a, box)) for a in ("sonarr", "radarr", "lidarr"))), ("cleanuparr", "qbittorrent", link_cleanuparr_download), ("cleanuparr", "sabnzbd", link_cleanuparr_usenet), ("cleanuparr", "ntfy", link_cleanuparr_messages),
                 *((("recyclarr", a, lambda box, a=a: link_recyclarr(a, box)) for a in ("sonarr", "radarr"))), ("recyclarr", "seerr", link_recyclarr_seerr),
                 ("kometa", "plex", link_kometa), ("kometa", "ntfy", link_kometa_messages)]
connect.WHY.update({"cleanuparr": "stuck", "recyclarr": "best", "kometa": "sets"})
FEEDS.update({"dozzle": feed_dozzle, "speedtest": feed_speedtest, "cleanuparr": feed_cleanuparr, "recyclarr": feed_recyclarr, "kometa": feed_kometa})
ACTS = {"speedtest": act_speedtest, "recyclarr": act_recyclarr, "kometa": act_kometa}
