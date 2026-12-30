"""Fix it, the part for apps that run but don't do their work: the most common problems of each app, looked up in the app itself.

LOOKS = {app: fn(box, say)}. say(text, "fixed" or "open"), say.offer(text, button, what): something the person decides. Only what an app
says itself is told, in words that anyone understands. Nothing here deletes anything of the person.
"""
import calendar
import contextlib
import json
import re
import time

from . import connect, engine
from .connect import ARR, Snag, arr, key_of
from .net import Refused, ask

LOOKS, YES = {}, {}
ERRORS = (Refused, Snag, engine.EngineError, OSError, KeyError, ValueError, TypeError, IndexError, StopIteration, AttributeError)


def looks(*apps):
    def keep(fn):
        for a in apps:
            LOOKS[a] = fn if len(apps) == 1 else (lambda box, say, a=a: fn(a, box, say))
        return fn
    return keep


def yes(app, what):
    """The button of an offer."""
    def keep(fn):
        YES[app, what] = fn
        return fn
    return keep


def count(n, one):
    return f"{n} {one}" + ("" if n == 1 else "s")


# ---- Sonarr, Radarr, Lidarr, Prowlarr ----

QUIET = ("UpdateCheck", "PackageGlobalMessageCheck", "ReleaseBranchCheck", "ServerSideNotificationCheck")  # nothing that is broken


@looks(*ARR)
def look_arr(a, box, say):
    name = box.name(a)
    health = lambda: [h for h in arr(a, box, "health") if h["source"] not in QUIET and h["type"] in ("warning", "error")]  # noqa: E731
    first = health()
    if not first:
        return waiting(a, box, say)
    kinds = {h["source"] for h in first}
    if "RootFolderCheck" in kinds:
        box.desk.own_folders(a)
    for part, words in (("indexer", ("Indexer",)), ("downloadclient", ("DownloadClient",)), ("applications", ("Application",))):
        if any(k.startswith(w) for k in kinds for w in words) and (part != "applications" or a == "prowlarr"):
            with contextlib.suppress(Refused):  # a test that goes well ends the pause that the app gave it
                arr(a, box, f"{part}/testall", "POST", {}, timeout=60)
    with contextlib.suppress(Refused):
        arr(a, box, "command", "POST", {"name": "CheckHealth"})
    for _ in range(8):
        time.sleep(1.5)
        now = health()
        if not now:
            break
    gone = [h for h in first if h["source"] not in {n["source"] for n in now}]
    if gone:
        say(f"{name} complained about {count(len(gone), 'thing')}, and that is solved.", "fixed")
    loaders = " or ".join(box.name(d) for d in connect.DOWN if d in box.desk.state["apps"])
    for h in now:
        say(simple(name, h, loaders), "open")
    waiting(a, box, say)


def simple(name, h, loaders):
    kind, text = h["source"], h["message"]
    if kind == "RootFolderCheck":
        return f"{name} can't find one of its folders any more: {text.partition(':')[2].strip() or text} Is the drive connected? Otherwise choose another folder in {name}, under Settings, Media Management."
    if kind in ("IndexerRssCheck", "IndexerSearchCheck", "IndexerCheck"):
        return f"{name} has no indexer, so it can't find anything. Add one in Prowlarr, and it comes here by itself."
    if kind.startswith("Indexer"):
        return f"{name} can't reach some of its indexers: {text.partition(':')[2].strip() or text}. They may be down for a while. If it stays like this, look at their login in Prowlarr."
    if kind == "DownloadClientCheck" and "no download client" in text.lower():
        if loaders:
            return f"{name} is not connected to {loaders} yet, so it can't download anything."
        return f"{name} has no download app. Install SABnzbd or qBittorrent, and they are connected by themselves."
    if kind.startswith("DownloadClient"):
        return f"{name} can't talk to its download app: {text}"
    return f"{name} says: {text}"


def waiting(a, box, say):
    """Downloads that are finished and don't get into the library."""
    if a == "prowlarr":
        return
    stuck = [r for r in arr(a, box, "queue?page=1&pageSize=100&includeUnknownSeriesItems=true&includeUnknownMovieItems=true")["records"] if r.get("trackedDownloadState") in ("importBlocked", "importPending", "importFailed") and r.get("status") == "completed"]
    if not stuck:
        return
    with contextlib.suppress(Refused):
        arr(a, box, "command", "POST", {"name": "RefreshMonitoredDownloads"})
    why = next((m for r in stuck for s in r.get("statusMessages") or [] for m in s.get("messages") or []), "")
    say(f"{count(len(stuck), 'finished download')} can't get into the library of {box.name(a)}{': ' + why.rstrip('.') if why else ''}. Open Activity there and press the person sign next to it, then you can say what it is.", "open")


# ---- Downloads ----

@looks("sabnzbd")
def look_sab(box, say):
    now = connect.sab(box, mode="queue", limit=1)["queue"]
    notes = connect.sab(box, mode="warnings").get("warnings") or []
    texts = [str(w.get("text", w) if isinstance(w, dict) else w) for w in notes]
    full = [t for t in texts if re.search(r"diskspace|disk (is )?full|no space", t, re.I)]
    free = min(float(now.get(k) or 99) for k in ("diskspace1", "diskspace2"))
    if now.get("paused"):
        if full and free > 5:
            connect.sab(box, mode="resume")
            say("SABnzbd had stopped because the disk was full. There is room again, so it goes on.", "fixed")
        elif free < 2:
            say(f"SABnzbd stopped because only {free:.1f} GB is free. Make some room, then press Fix it again.", "open")
        else:
            say.offer("Downloads are paused in SABnzbd. Somebody pressed Pause there, or a time plan did.", "Go on downloading", "resume")
    servers = connect.sab(box, mode="get_config", section="servers")["config"].get("servers") or []
    if not servers:
        say("SABnzbd has no Usenet provider yet, so it can't download anything. Type yours in the settings of SABnzbd here, under Options.", "open")
    elif not any(int(s.get("enable") or 0) for s in servers):
        say("Every Usenet provider in SABnzbd is switched off. Open SABnzbd, Config, Servers and switch one on.", "open")
    for key, pattern, words in (("login", r"(login|authenti|username|password).*(fail|incorrect|invalid|wrong|refus)|\b(481|482|452)\b", "Your Usenet provider does not accept the login. Look at the name and password in the settings of SABnzbd."),
                                ("many", r"too many connections", "Your Usenet provider allows fewer connections at the same time. Lower the number in SABnzbd, under Config, Servers."),
                                ("away", r"cannot connect to server|failed to connect|name or service not known", "SABnzbd could not reach your Usenet provider. Is its address right?"),
                                ("block", r"(account|quota|block).*(expired|exceeded|suspend|empty|used up)", "Your Usenet plan has ended or is used up.")):
        if any(re.search(pattern, t, re.I) for t in texts[-20:]):
            say(words, "open")
            break
    if texts:  # old complaints would be read again the next time
        connect.sab(box, mode="warnings", name="clear")


@yes("sabnzbd", "resume")
def sab_on(box):
    connect.sab(box, mode="resume")
    return "SABnzbd downloads again."


@looks("qbittorrent")
def look_qbit(box, say):
    call = connect.qbit(box)
    bad = [t for t in call("torrents/info").json() if t["state"] in ("error", "missingFiles")]
    broken, gone = [t for t in bad if t["state"] == "error"], [t for t in bad if t["state"] == "missingFiles"]
    if broken:
        ids = "|".join(t["hash"] for t in broken)
        call("torrents/recheck", {"hashes": ids})
        if call("torrents/start", {"hashes": ids}, ok=False).status == 404:  # called so since version 5
            call("torrents/resume", {"hashes": ids})
        say(f"{count(len(broken), 'download')} had stopped with an error. qBittorrent checks what is there and goes on.", "fixed")
    if gone:
        say(f"The files of {count(len(gone), 'torrent')} are not in the downloads folder any more, for example {gone[0]['name'][:60]}. Remove what you don't need there. To download it again, right-click it and choose Force recheck.", "open")
    state = call("transfer/info").json().get("connection_status")
    if state == "disconnected":
        say("qBittorrent has no connection to the internet." + (" It goes through your VPN, so the VPN may be the reason." if box.desk.behind_vpn("qbittorrent") else ""), "open")


# ---- Watching ----

@looks("jellyfin")
def look_jellyfin(box, say):
    about = connect.jelly(box, "/System/Info").json()
    odd = [p for p in connect.jelly(box, "/Plugins").json() if p.get("Status") in ("Malfunctioned", "NotSupported")]
    if about.get("HasPendingRestart"):
        busy = [s for s in connect.jelly(box, "/Sessions?activeWithinSeconds=120").json() if s.get("NowPlayingItem")]
        if busy:
            say("Jellyfin wants to start again to finish a change. Somebody is watching, so press Fix it later.", "open")
        else:
            box.restart("jellyfin")
            say("Jellyfin was waiting to start again to finish a change. That is done.", "fixed")
            return
    for p in odd:
        say(f"The plugin {p['Name']} does not work with this version of Jellyfin. {'Look on the Plugins page for a newer one, or remove it there.' if p['Status'] == 'NotSupported' else 'Remove it on the Plugins page and add it again.'}", "open")
    for t in connect.jelly(box, "/ScheduledTasks").json():
        if t.get("Key") == "RefreshLibrary" and (t.get("LastExecutionResult") or {}).get("Status") == "Failed" and t.get("State") == "Idle":
            connect.jelly(box, f"/ScheduledTasks/Running/{t['Id']}", "POST")
            say("Jellyfin's last look through your library did not finish. It looks again now.", "fixed")
    way = connect.jelly(box, "/System/Configuration/encoding").json()
    if way.get("HardwareAccelerationType") == "vaapi":
        worked, _ = box.run("jellyfin", [], ["/usr/lib/jellyfin-ffmpeg/vainfo", "--display", "drm", "--device", way.get("VaapiDevice") or "/dev/dri/renderD128"], {})
        if not worked:
            connect.jelly(box, "/System/Configuration/encoding", "POST", {**way, "HardwareAccelerationType": "none"})
            say("The graphics chip can't be reached any more, so films that had to be converted did not play. Jellyfin converts them with the processor now.", "fixed")


# ---- Files and photos ----

def occ(box, *words, timeout=120):
    flags, how = connect.occ_of(box)
    return engine.command(["exec", *flags, box.desk.container("nextcloud"), *how, "--no-ansi", *words], timeout=timeout)


@looks("nextcloud")
def look_nextcloud(box, say):
    worked, text = occ(box, "status", "--output=json")
    found = re.search(r"\{.*\}", text, re.S)
    if not found:
        if re.search(r"unexpected token|parse error|config\.php", text, re.I):
            say("Nextcloud can't read its settings.", "open")
        return
    now = json.loads(found[0])
    if now.get("needsDbUpgrade"):
        worked, text = occ(box, "upgrade", timeout=1800)
        say("Nextcloud had not finished its update. It is finished now." if worked else f"Nextcloud can't finish its update: {text[-200:]}", "fixed" if worked else "open")
        now = {**now, "maintenance": True}
    if now.get("maintenance"):
        worked, _ = occ(box, "maintenance:mode", "--off")
        if worked:
            say("Nextcloud was still in its maintenance mode, which lets nobody in. It is switched off.", "fixed")
    worked, text = occ(box, "config:app:get", "core", "lastcron")
    last = int(text) if worked and text.strip().isdigit() else 0
    if last and time.time() - last > 3600 and not box.there("nextcloud"):
        engine.command(["restart", "oneclickarr-nextcloud-jobs"], timeout=60)
        say(f"The work that Nextcloud does in the background had stopped {connect_ago(last)}. It runs again.", "fixed")


def connect_ago(when):
    from .feeds import ago
    return ago(when).lower()


@looks("immich")
def look_immich(box, say):
    signed = {"x-api-key": key_of("immich", box)}
    jobs = connect.immich(box, "jobs", signed=signed)
    failed, paused = [], []
    for name, j in jobs.items():
        if not isinstance(j, dict) or "jobCounts" not in j:
            continue
        if j["jobCounts"].get("failed"):
            failed.append((name, j["jobCounts"]["failed"]))
        if (j.get("queueStatus") or {}).get("isPaused") and (j["jobCounts"].get("waiting") or j["jobCounts"].get("paused")):
            paused.append(name)
    for name, _ in failed:
        with contextlib.suppress(Refused):
            connect.immich(box, f"jobs/{name}", "PUT", {"command": "clear-failed", "force": False}, signed)
        with contextlib.suppress(Refused):
            connect.immich(box, f"jobs/{name}", "PUT", {"command": "start", "force": False}, signed)
    if failed:
        say(f"{count(sum(n for _, n in failed), 'job')} for your photos had failed, such as making small pictures or finding faces. Immich tries them again now.", "fixed")
    if paused:
        say.offer("Immich has work waiting, and it is paused there.", "Go on", "resume")


@yes("immich", "resume")
def photos_on(box):
    signed = {"x-api-key": key_of("immich", box)}
    for name, j in connect.immich(box, "jobs", signed=signed).items():
        if isinstance(j, dict) and (j.get("queueStatus") or {}).get("isPaused"):
            connect.immich(box, f"jobs/{name}", "PUT", {"command": "resume", "force": False}, signed)
    return "Immich goes on with its work."


@looks("paperless")
def look_paperless(box, say):
    from .papers import talk
    try:
        tasks = talk(box, "status/")["tasks"]
    except Refused:
        return
    if tasks.get("celery_status") not in (None, "OK") or tasks.get("redis_status") not in (None, "OK"):
        for part in ("oneclickarr-paperless-redis", "oneclickarr-paperless"):
            engine.command(["restart", part], timeout=90)
        box.desk.wait_for("paperless", 150)
        say("The part of Paperless that reads new documents had stopped. It runs again.", "fixed")
    if tasks.get("index_status") == "ERROR":
        worked, _ = engine.command(["exec", "-w", "/usr/src/paperless/src", "oneclickarr-paperless", "python3", "manage.py", "document_index", "reindex"], timeout=900)
        if worked:
            say("The search of Paperless was damaged. It is made anew, so every document can be found again.", "fixed")


# ---- Network ----

@looks("adguard")
def look_adguard(box, say):
    now = connect.adguard(box, "status").json()
    if not now.get("protection_enabled", True):
        say.offer("Blocking is switched off in AdGuard Home, so ads come through.", "Switch it on", "protect")
    ways = connect.adguard(box, "dns_info").json()
    if ways.get("ratelimit") == 20 and not box.desk.brought("adguard"):  # what it starts with
        connect.adguard(box, "dns_config", {"ratelimit": 0})
        say("AdGuard Home answered only 20 questions a second for all your devices together, so websites could hang. That limit is gone.", "fixed")
    plain = [u for u in ways["upstream_dns"] if u.strip() and not u.lstrip().startswith(("#", "["))]
    said = connect.adguard(box, "test_upstream_dns", {"upstream_dns": plain, "bootstrap_dns": ways.get("bootstrap_dns") or [], "fallback_dns": [], "private_upstream": []}).json() if plain else {}
    wrong = [u for u, t in said.items() if t != "OK"]
    if wrong and len(wrong) == len(said):
        if "unbound" in box.desk.state["apps"] and any("unbound" in u or "127.0.0.11" in u for u in ways["upstream_dns"]):
            engine.command(["restart", box.desk.container("unbound")], timeout=60)
            time.sleep(4)
        said = connect.adguard(box, "test_upstream_dns", {"upstream_dns": plain, "bootstrap_dns": ways.get("bootstrap_dns") or [], "fallback_dns": [], "private_upstream": []}).json()
        if all(t != "OK" for t in said.values()):
            say(f"AdGuard Home can't reach the servers it asks for names ({', '.join(plain[:3])}), so websites don't open. Is the internet there? Otherwise choose other ones in AdGuard Home, under Settings, DNS settings.", "open")
        else:
            say("AdGuard Home could not look up names for a while. It can again.", "fixed")
    lists = connect.adguard(box, "filtering/status").json()
    if any(f["enabled"] and not f.get("rules_count") for f in lists.get("filters") or []):
        got = connect.adguard(box, "filtering/refresh", {"whitelist": False}).json()
        if got.get("updated"):
            say(f"{count(got['updated'], 'block list')} of AdGuard Home was empty. It is downloaded again.", "fixed")
        else:
            say("One of the block lists of AdGuard Home is empty and can't be downloaded. Open Filters, DNS blocklists there and see whether it still exists.", "open")


@yes("adguard", "protect")
def block_again(box):
    connect.adguard(box, "protection", {"enabled": True, "duration": 0})
    return "AdGuard Home blocks ads again."


@looks("proxy")
def look_proxy(box, say):
    from . import proxy
    call = proxy.talk(box)
    for one in call("proxy-hosts"):
        meta = one.get("meta") or {}
        if one.get("enabled") and meta.get("nginx_online") is False:
            say(f"The entry for {', '.join(one['domain_names'][:2])} in Nginx Proxy Manager does not work: {str(meta.get('nginx_err') or 'no reason given')[:200]}", "open")
    for one in call("certificates"):
        ends = str(one.get("expires_on") or "")[:10]
        if one.get("provider") == "letsencrypt" and ends and calendar.timegm(time.strptime(ends, "%Y-%m-%d")) < time.time() + 7 * 86400:
            try:
                call(f"certificates/{one['id']}/renew", "POST", {})
                say(f"The certificate for {', '.join(one['domain_names'][:2])} had almost run out. It is new now.", "fixed")
            except Refused:
                say(f"The certificate for {', '.join(one['domain_names'][:2])} runs out on {ends} and can't be renewed. For that, Let's Encrypt has to reach this server from outside through port 80.", "open")


@looks("portainer")
def look_portainer(box, say):
    """Portainer locks itself when nobody makes the first account within five minutes."""
    if ask(f"{box.url('portainer')}/api/users/admin/check", ok=False).status == 404:
        box.restart("portainer")
        box.desk.wait_for("portainer", 60)
        connect.set_up_portainer(box)
        say("Portainer had locked itself, because its first account was missing. It has one now, with your usual login.", "fixed")


# ---- Smaller ones ----

@looks("bazarr")
def look_bazarr(box, say):
    url, head = box.url("bazarr"), {"X-API-KEY": key_of("bazarr", box)}
    tired = [p for p in ask(f"{url}/api/providers", headers=head).json()["data"] if str(p.get("status", "")).lower() not in ("good", "")]
    if tired:
        ask(f"{url}/api/providers", "POST", form={"action": "reset"}, headers=head)
        say(f"Bazarr had put {', '.join(p['name'] for p in tired[:3])} aside for a while after errors. It asks there again.", "fixed")
    for h in ask(f"{url}/api/system/health", headers=head).json()["data"][:4]:
        if "allowed_hosts" in str(h):  # a hint for servers that are open to the internet, nothing that is broken
            continue
        say(f"Bazarr says: {h.get('issue') or h.get('object')}", "open")


@looks("komga")
def look_komga(box, say):
    for one in ask(f"{box.url('komga')}/api/v1/libraries", headers=connect.basic(*box.login("komga"))).json():
        if one.get("unavailable"):
            box.desk.own_folders("komga")
            ask(f"{box.url('komga')}/api/v1/libraries/{one['id']}/scan", "POST", headers=connect.basic(*box.login("komga")))
            say(f"Komga could not find the folder of its library {one['name']}. It looks for it again.", "fixed")


@looks("homeassistant")
def look_home(box, say):
    from . import smarthome
    got = smarthome.talk(box, "/api/config/core/check_config", {}, timeout=90)
    if got.get("result") == "invalid":
        say(f"Home Assistant can't read a part of its settings: {str(got.get('errors'))[:300]}", "open")


@looks("tdarr")
def look_tdarr(box, say):
    nodes = ask(f"{box.url('tdarr')}/api/v2/get-nodes").json()
    if isinstance(nodes, dict) and not nodes:
        box.restart("tdarr")
        say("The part of Tdarr that does the work was not there. Tdarr was started again.", "fixed")
    elif isinstance(nodes, dict) and all(n.get("nodePaused") for n in nodes.values()):
        say("The work is paused in Tdarr. Press the pause button at the top of its page to go on.", "open")


# ---- For every app ----

def can_ask_names(box, a, say):
    """An app that can't look up names in the internet looks as if everything in it was broken."""
    where = box.desk.container(a)
    test = "command -v getent >/dev/null || exit 0; for n in registry-1.docker.io github.com example.com; do getent hosts $n >/dev/null && exit 0; done; exit 7"

    def fine():
        worked, text = engine.command(["exec", where, "sh", "-c", test], timeout=40)
        return worked or bool(text and re.search(r"executable file not found|no such file", text))
    if fine():
        return
    if not box.there(a) and not box.desk.behind_vpn(a):
        box.restart(a)
        box.desk.wait_for(a, 120)
        if fine():
            say(f"{box.name(a)} could not look up names in the internet any more. It can again.", "fixed")
            return
    say(f"{box.name(a)} can't look up names in the internet, so it can't load anything from there. " + ("It goes through your VPN, so look at that first." if box.desk.behind_vpn(a) else "Does this computer reach the internet? If you use AdGuard Home on it, press Fix it there too."), "open")
