"""What the other apps show in their widget on the Status page, and what the buttons in it do.

A feed is made like the ones in feeds.py. A button calls act_<app>(desk, box, act, asked): asked["key"] says which row it was.
Nothing here runs by itself: a feed is only made while somebody looks at the page, and a button only works when it is pressed.
"""
import datetime
import time
import urllib.parse

from . import connect, proxy
from .drives import No
from .feeds import FEEDS as ALL_FEEDS, ago, many, room, seconds
from .net import Refused, ask

DAY = 86400


def small(size):
    return f"{max(1, round(size / 1e3))} KB" if size < 1e6 else room(size)


def ahead(then):
    """How long until a moment, in words."""
    days = (then - time.time()) / DAY
    return "today" if days < 1 else "tomorrow" if days < 2 else f"in {int(days)} days"


# ---- Prowlarr: the search sites ----

tests = {}  # {number of a site: (when, None or what went wrong)}, from the button "Test all"


def prowlarr(box):
    sites = connect.rarely("all sites", lambda: connect.arr("prowlarr", box, "indexer"), 15)
    if not sites:
        return {"text": "Has no sites to search yet. Add your first one.", "show": [], "rows": []}, []
    rest = {s["indexerId"]: s for s in connect.arr("prowlarr", box, "indexerstatus")}
    week = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=7)
    stats = connect.rarely("site stats", lambda: connect.arr("prowlarr", box, f"indexerstats?startDate={week.isoformat()[:19]}Z"), 60)["indexers"]
    use, rows = {s["indexerId"]: s for s in stats}, []
    for s in sites:
        n, u = s["id"], use.get(s["id"], {})
        asked, failed = u.get("numberOfQueries", 0) + u.get("numberOfRssQueries", 0), u.get("numberOfFailedQueries", 0) + u.get("numberOfFailedRssQueries", 0)
        until, tried = rest.get(n, {}).get("disabledTill"), tests.get(n)
        text = f"{many(asked, 'search')} this week".replace("searchs", "searches") + (f", {failed} failed" if failed else "") + (f". Answers in {u['averageResponseTime']} ms" if u.get("averageResponseTime") else "")
        if not s["enable"]:
            word, state = "Off", "stopped"
        elif tried and tried[1]:
            word, state, text = "Failed", "problem", f"Tested {ago(tried[0])}: {tried[1]}"
        elif until and seconds(until) > time.time():
            word, state, text = "Resting", "problem", f"Did not answer several times. Prowlarr tries it again {ahead(seconds(until)) if seconds(until) - time.time() > DAY else 'within a day'}."
        else:
            word, state = ("Passed" if tried else "On"), "running"
        rows.append({"name": s["name"], "text": text, "word": word, "state": state, "acts": [{"id": "test", "name": "Test this site", "icon": "activity", "key": n}, {"id": "off" if s["enable"] else "on", "name": "Switch off" if s["enable"] else "Switch on", "icon": "power", "key": n}]})
    on, bad = sum(1 for s in sites if s["enable"]), sum(1 for r in rows if r["state"] == "problem")
    total, grabs = sum(u.get("numberOfQueries", 0) + u.get("numberOfRssQueries", 0) for u in stats), sum(u.get("numberOfGrabs", 0) for u in stats)
    return {"text": f"{many(bad, 'site')} need{'s' if bad == 1 else ''} a look." if bad else f"{many(on, 'site')} to search, all fine.", "show": [("Sites", on), ("Searches this week", total), ("Found and taken", grabs)], "rows": rows,
            "acts": [{"id": "all", "name": "Test all", "icon": "activity"}]}, []


def act_prowlarr(desk, box, act, asked):
    if act == "all":
        def work(job):
            desk.step(job, "Prowlarr asks every site")
            try:
                got = connect.arr("prowlarr", box, "indexer/testall", "POST", timeout=240)
            except Refused as e:  # it answers with "bad request" when one of them failed, and with the same list
                got = connect.json.loads(e.text) if e.status == 400 else None
                if not isinstance(got, list):
                    raise No(f"Prowlarr said: {connect.plain(e)[:200]}") from None
            for one in got:
                wrong = [f.get("errorMessage") or "" for f in one.get("validationFailures") or []]
                tests[one["id"]] = (time.time(), None if one.get("isValid") else (wrong or ["It did not answer."])[0][:160])
            bad = sum(1 for one in got if not one.get("isValid"))
            desk.step(job, f"{len(got) - bad} of {len(got)} sites passed")
            desk.again_soon("prowlarr")
        return desk.queue("Testing your search sites", work, ["prowlarr"], quiet=True)
    site = next((s for s in connect.arr("prowlarr", box, "indexer") if s["id"] == asked.get("key")), None)
    if not site:
        raise No("This site is not there any more.")
    if act == "test":
        try:
            connect.arr("prowlarr", box, "indexer/test", "POST", site, timeout=60)
            tests[site["id"]] = (time.time(), None)
        except Refused as e:
            tests[site["id"]] = (time.time(), connect.plain(e)[:160])
    elif act in ("on", "off"):
        connect.arr("prowlarr", box, f"indexer/{site['id']}?forceSave=true", "PUT", {**site, "enable": act == "on"}, timeout=60)
        tests.pop(site["id"], None)
    else:
        raise No("Unknown button.")


# ---- Sonarr, Radarr and Lidarr: downloads that don't go on by themselves ----

STALLED = 3600  # seconds. A torrent without anybody to load from often goes on after a while


def stuck(app, box):
    """Rows for the widget "Stuck downloads", each download once."""
    got = connect.arr(app, box, f"queue?pageSize=200&{ {'sonarr': 'includeUnknownSeriesItems', 'radarr': 'includeUnknownMovieItems', 'lidarr': 'includeUnknownArtistItems'}[app]}=true&includeSeries=true&includeMovie=true&includeArtist=true")
    out = {}
    for q in got["records"]:
        status, state = (q.get("trackedDownloadStatus") or "").lower(), (q.get("trackedDownloadState") or "").lower()
        if status not in ("warning", "error") and (q.get("status") or "").lower() not in ("failed", "warning") or state in ("importing", "imported", "ignored"):
            continue
        why = [m for s in q.get("statusMessages") or [] for m in s.get("messages") or []] or [q.get("errorMessage") or ""]
        why = next((w for w in why if w), "It does not go on by itself.")
        if "stalled" in why.lower() or "metadata" in why.lower():
            if not q.get("added") or time.time() - seconds(q["added"]) < STALLED:
                continue
            why = "Nobody shares it right now, so it does not get any further."
        key = q.get("downloadId") or str(q["id"])
        if key in out:
            out[key]["n"] += 1
            continue
        name = (q.get("series") or q.get("movie") or {}).get("title") or (q.get("artist") or {}).get("artistName") or q["title"]
        known = bool(q.get("seriesId") or q.get("movieId") or q.get("artistId"))
        out[key] = {"n": 1, "name": name, "key": q["id"], "text": why[:200], "file": q["title"], "word": "Can't be sorted in" if "import" in state else "Failed" if status == "error" or state.startswith("failed") else "Stuck", "state": "problem", "to": "/activity/queue",
                    "acts": [*([{"id": "again", "name": "Look for another one", "icon": "refresh-cw", "key": q["id"]}] if known else []), {"id": "drop", "name": "Remove it", "icon": "trash-2", "key": q["id"]}]}
    return [{**{k: v for k, v in r.items() if k != "n"}, **({"name": f"{r['name']} ({r['n']} parts)"} if r["n"] > 1 else {})} for r in out.values()]


def act_arr(app):
    def act_(desk, box, act, asked):
        if act not in ("again", "drop") or not isinstance(asked.get("key"), int):
            raise No("Unknown button.")
        # again: this one is remembered as bad, and the app looks for the next best
        connect.arr(app, box, f"queue/{asked['key']}?removeFromClient=true&blocklist={'true' if act == 'again' else 'false'}&skipRedownload={'false' if act == 'again' else 'true'}&changeCategory=false", "DELETE")
    return act_


# ---- Bazarr: subtitles that are missing ----

def bazarr(box):
    url, head = box.url("bazarr"), {"X-API-KEY": connect.key_of("bazarr", box)}

    def find():
        return [ask(f"{url}/api/{kind}/wanted?start=0&length=25", headers=head).json() for kind in ("episodes", "movies")]
    shows, films = connect.rarely("wanted subtitles", find, 30)
    tongue = lambda x: ", ".join(dict.fromkeys(s["name"] + (" for the deaf" if s.get("hi") else "") for s in x["missing_subtitles"]))  # noqa: E731
    rows = [{"name": x["title"], "text": "Movie", "word": tongue(x), "state": "stopped", "to": f"/movies/{x['radarrId']}"} for x in films["data"]]
    rows += [{"name": x["seriesTitle"], "text": f"{x['episode_number']} {x['episodeTitle'] or ''}".strip(), "word": tongue(x), "state": "stopped", "to": f"/series/{x['sonarrSeriesId']}"} for x in shows["data"]]
    n = shows["total"] + films["total"]
    return {"text": f"{many(n, 'video')} still need{'s' if n == 1 else ''} subtitles. Bazarr looks again by itself every few hours." if n else "Nothing is missing.", "show": [("Episodes", shows["total"]), ("Movies", films["total"])], "rows": rows,
            "acts": [{"id": "look", "name": "Search now", "icon": "search"}] if n else []}, []


def act_bazarr(desk, box, act, asked):
    if act != "look":
        raise No("Unknown button.")
    url, head = box.url("bazarr"), {"X-API-KEY": connect.key_of("bazarr", box)}
    for kind in ("series", "movies"):
        ask(f"{url}/api/system/tasks?taskid=wanted_search_missing_subtitles_{kind}", "POST", headers=head)


# ---- Maintainerr: what will be deleted soon ----

def maintainerr(box):
    url = f"{box.url('maintainerr')}/api"
    groups = [c for c in connect.rarely("cleaning", lambda: ask(f"{url}/collections").json(), 60) or [] if c.get("isActive")]
    rows, size, does = [], 0, 0
    for c in groups:
        if c.get("arrAction") == 4 or c.get("deleteAfterDays") is None:  # it only makes a list, and deletes nothing
            continue
        does += 1
        size += c.get("totalSizeBytes") or 0
        got = connect.rarely(("cleaning", c["id"]), lambda c=c: ask(f"{url}/collections/media/{c['id']}/content/1?sort=deleteSoonest&sortOrder=asc&size=20").json(), 60) or {}
        for m in got.get("items") or []:
            about = m.get("mediaData") or {}
            when = seconds(m["addDate"]) + c["deleteAfterDays"] * DAY
            name = " ".join(filter(None, [about.get("grandparentTitle") or about.get("parentTitle"), about.get("title")])) or "A title"
            rows.append({"name": name, "text": f"From your rule {c['title']}", "word": f"Goes {ahead(when)}", "state": "starting" if when - time.time() < 3 * DAY else "stopped", "when": when,
                         "acts": [{"id": "keep", "name": "Keep it", "icon": "heart", "key": f"{c['id']} {m['mediaServerId']}"}]})
    rows.sort(key=lambda r: r["when"])
    if not does:
        return {"text": "Has no rule that deletes anything. Make one in Maintainerr, and you see here what goes next.", "show": [], "rows": []}, []
    return {"text": f"{many(len(rows), 'title')} will be deleted. Press Keep it, and it stays." if rows else "Nothing is about to be deleted.", "show": [("Waiting", len(rows)), ("Would free", room(size)), ("Rules", does)] if size else [("Waiting", len(rows)), ("Rules", does)], "rows": rows}, []


def act_maintainerr(desk, box, act, asked):
    group, _, media = str(asked.get("key") or "").partition(" ")
    if act != "keep" or not group.isdecimal() or not media:
        raise No("Unknown button.")
    url = f"{box.url('maintainerr')}/api"
    got = ask(f"{url}/rules/exclusion", "POST", {"mediaId": media, "action": 0}, timeout=60).json()
    if isinstance(got, dict) and got.get("code") == 0:
        raise No(f"Maintainerr said: {got.get('result') or got.get('message') or 'it did not work'}")
    ask(f"{url}/collections/media?mediaId={urllib.parse.quote(media)}&collectionId={group}", "DELETE", ok=False, timeout=60)


# ---- Nginx Proxy Manager: how long the certificates last ----

def certificates(box):
    out = []
    for c in proxy.talk(box)("certificates"):
        out.append({"id": c["id"], "name": c.get("nice_name") or ", ".join(c.get("domain_names") or []), "for": ", ".join(c.get("domain_names") or []), "end": seconds(c["expires_on"]), "itself": c.get("provider") == "letsencrypt"})
    return sorted(out, key=lambda c: c["end"])


def proxy_feed(box):
    rows = []
    for c in connect.rarely("certificates", lambda: certificates(box), 300, empty=False) or []:
        left = (c["end"] - time.time()) / DAY
        text = (c["for"] if c["for"] != c["name"] else "") or ("Renews itself a month before it runs out" if c["itself"] else "You put it there, so you have to replace it")
        rows.append({"name": c["name"], "text": text, "word": "Has run out" if left < 0 else "Last day" if left < 1 else many(int(left), "day"), "state": "problem" if left < 10 else "starting" if left < 25 and c["itself"] or left < 21 else "running",
                     "acts": [{"id": "renew", "name": "Renew now", "icon": "refresh-cw", "key": c["id"]}] if c["itself"] else []})
    if not rows:
        return {"text": "Has no certificates yet, so your addresses have no lock.", "show": [], "rows": []}, []
    first = rows[0]
    return {"text": f"{first['name']} needs a look." if first["state"] == "problem" else "All your certificates are fine.", "show": [("Certificates", len(rows)), ("The next one runs out in", first["word"].lower())], "rows": rows}, []


def act_proxy(desk, box, act, asked):
    if act != "renew" or not isinstance(asked.get("key"), int):
        raise No("Unknown button.")

    def work(job):
        desk.step(job, "Let's Encrypt checks your address and makes a new one")
        try:
            proxy.talk(box)(f"certificates/{asked['key']}/renew", "POST", {})
        except (Refused, connect.Snag) as e:
            raise No(f"Nginx Proxy Manager said: {connect.plain(e)[:300]}") from None
        connect.kept.pop("certificates", None)
        desk.again_soon("proxy")
    return desk.queue("Renewing a certificate", work, ["proxy"], quiet=True)


# ---- Immich and Nextcloud: what came this week ----

def immich(box):
    def find():
        user, password = box.login("immich")
        token = connect.immich(box, "auth/login", "POST", {"email": user, "password": password})["accessToken"]
        token = {"Authorization": f"Bearer {token}"}
        now, days = datetime.datetime.now(datetime.UTC), []
        count = lambda **more: connect.immich(box, "search/statistics", "POST", more, token)["total"]  # noqa: E731
        for n in range(7, 0, -1):
            days.append(count(createdAfter=(now - datetime.timedelta(days=n)).isoformat()[:19] + "Z", createdBefore=(now - datetime.timedelta(days=n - 1)).isoformat()[:19] + "Z"))
        whole = connect.immich(box, "server/statistics", signed=token)
        connect.immich(box, "auth/logout", "POST", {}, token)
        return days, whole
    days, whole = connect.rarely("new photos", find, 600, empty=False)
    people = [u for u in whole.get("usageByUser") or [] if u.get("photos") or u.get("videos")]
    rows = [{"name": u.get("userName") or "Somebody", "text": f"{u['photos']:,} photos, {u['videos']:,} videos", "word": room(u.get("usage") or 0), "state": "running"} for u in sorted(people, key=lambda u: -(u.get("usage") or 0))]
    return {"text": f"{many(sum(days), 'new photo')} and videos this week in your account.".replace("photo and", "photo or video").replace("video videos", "video") if sum(days) else "Nothing new this week in your account.",
            "show": [("Photos", f"{whole['photos']:,}"), ("Videos", f"{whole['videos']:,}"), ("Takes up", room(whole.get("usage") or 0))], "rows": rows if len(rows) > 1 else [], "line": {"values": days, "label": "Added each day this week"} if any(days) else None}, []


NEWEST = """<?xml version="1.0"?><d:searchrequest xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:basicsearch><d:select><d:prop><d:displayname/><oc:size/><d:getlastmodified/><oc:fileid/></d:prop></d:select>
<d:from><d:scope><d:href>/files/{user}</d:href><d:depth>infinity</d:depth></d:scope></d:from>
<d:where><d:and><d:gt><d:prop><d:getlastmodified/></d:prop><d:literal>{since}</d:literal></d:gt><d:not><d:is-collection/></d:not></d:and></d:where>
<d:orderby><d:order><d:prop><d:getlastmodified/></d:prop><d:descending/></d:order></d:orderby><d:limit><d:nresults>200</d:nresults></d:limit></d:basicsearch></d:searchrequest>"""


def nextcloud(box):
    user, password = connect.next_key(box)

    def find():
        import xml.etree.ElementTree as tree
        since = (datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
        got = ask(f"{box.url('nextcloud')}/remote.php/dav/", "SEARCH", headers={**connect.basic(user, password), "Content-Type": "text/xml", "Accept": "text/xml"}, raw=NEWEST.format(user=user, since=since), ok=False)
        if got.status == 401 and not box.there("nextcloud"):  # somebody took the key away in Nextcloud. It gets another one
            connect.next_key(box, new=True)
        if got.status >= 300:
            raise Refused(got.status, "Nextcloud did not list its files")
        out = []
        for r in tree.fromstring(got.body).iter("{DAV:}response"):
            path = urllib.parse.unquote(r.findtext("{DAV:}href") or "").split(f"/files/{user}/", 1)[-1]
            prop = lambda name: next((x.text for x in r.iter(name) if x.text), "")  # noqa: B023, E731
            when = datetime.datetime.strptime(prop("{DAV:}getlastmodified"), "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=datetime.UTC).timestamp()
            out.append((when, path, int(prop("{http://owncloud.org/ns}size") or 0), prop("{http://owncloud.org/ns}fileid")))
        use = ask(f"{box.url('nextcloud')}/ocs/v2.php/apps/serverinfo/api/v1/info?format=json&skipApps=true&skipUpdate=true", headers={**connect.basic(user, password), "OCS-APIRequest": "true"}, ok=False)
        data = (use.json() or {}).get("ocs", {}).get("data", {}) if use.status == 200 else {}
        return out, data
    new, data = connect.rarely("new files", find, 180)
    rows = [{"name": path.rsplit("/", 1)[-1], "text": ", ".join(filter(None, [path.rsplit("/", 1)[0] if "/" in path else "", small(size)])), "word": ago(when), "state": "stopped", "to": f"/f/{number}"} for when, path, size, number in new]
    store, active = (data.get("nextcloud") or {}).get("storage") or {}, data.get("activeUsers") or {}
    show = [("Files", f"{store['num_files']:,}")] * bool(store.get("num_files")) + [("People", store["num_users"])] * bool(store.get("num_users")) + [("Active today", active["last24hours"])] * ("last24hours" in active)
    return {"text": f"{'More than ' if len(new) >= 200 else ''}{many(len(new), 'file')} new or changed this week in your account." if new else "Nothing new this week in your account.", "show": show, "rows": rows}, []


# ---- Gluetun: where the downloads come out ----

def vpn(box):
    desk, own = box.desk, box.own("vpn")
    state = desk.health.get("vpn", {}).get("state")
    works = state == "running"
    try:
        at = {} if not works else connect.rarely("vpn place", lambda: connect.json.loads(box.run("vpn", [], ["wget", "-qO-", "-T", "4", "http://127.0.0.1:8000/v1/publicip/ip"], {}, 10)[1]), 60, empty=False) or {}
    except ValueError:
        at = {}
    where = ", ".join(dict.fromkeys(filter(None, [at.get("city"), at.get("region"), at.get("country")])))
    places = own.get("places") or []
    rows = [{"name": p["name"], "text": p.get("where") or ("Its place is not known yet" if p["id"] == own.get("place") else "Not used yet, so its place is not known"), "word": "In use" if p["id"] == own.get("place") else "", "state": "running" if p["id"] == own.get("place") else "stopped",
             "acts": [] if p["id"] == own.get("place") else [{"id": "use", "name": "Use this one", "icon": "arrow-right-left", "key": p["id"]}, {"id": "remove", "name": "Remove it", "icon": "trash-2", "key": p["id"]}]} for p in places]
    show = [("Comes out in", where)] * bool(where) + [("Address others see", at.get("public_ip") or desk.vpn_ip)] * bool(at.get("public_ip") or desk.vpn_ip)
    if state == "starting":
        return {"text": "Connecting. Your downloads wait until it is ready.", "show": [], "rows": rows if len(rows) > 1 else [], "acts": []}, []
    if not works:
        return {"text": "Does not connect, so your downloads wait. " + ("Change to another server, or add a fresh file." if len(rows) > 1 else "Add another server, with a fresh file from your VPN's website."), "show": [], "rows": [{**r, "state": "problem", "word": "No connection"} if r["word"] else r for r in rows], "acts": [{"id": "add", "name": "Add another server", "icon": "plus"}]}, []
    if where and own.get("place"):
        desk.place_is(own["place"], where)
    return {"text": "Your downloads go through it." + ("" if desk.vpn_ip or at else " It has not found out yet which address others see."), "show": show, "rows": rows if len(rows) > 1 else [], "acts": [{"id": "add", "name": "Add another server", "icon": "plus"}]}, []


def act_vpn(desk, box, act, asked):
    if act == "add":
        return desk.add_place(asked.get("name"), asked.get("file"))
    if act in ("use", "remove"):
        return desk.use_place(asked.get("key")) if act == "use" else desk.drop_place(asked.get("key"))
    raise No("Unknown button.")


def devices(status):
    """The other devices in this Tailscale network: [{name, os, on, seen, mine}]"""
    out, users, me = [], status.get("User") or {}, (status.get("Self") or {}).get("UserID")
    for p in (status.get("Peer") or {}).values():
        tags = p.get("Tags") or []
        if "tag:mullvad-exit-node" in tags or p.get("HostName") == "funnel-ingress-node" or p.get("Expired"):
            continue
        name = (p.get("DNSName") or "").split(".")[0] or p.get("HostName") or "A device"
        seen = seconds(p["LastSeen"]) if str(p.get("LastSeen", "")) > "1" else None  # it says the year 1 for never
        whose = "" if p.get("UserID") == me or tags else (users.get(str(p.get("UserID"))) or {}).get("DisplayName") or "Somebody else"
        out.append({"name": name[:60], "os": {"macOS": "Mac", "linux": "Linux", "windows": "Windows"}.get(p.get("OS"), p.get("OS") or "")[:20], "on": bool(p.get("Online")), "seen": int(seen) // 60 * 60 if seen and not p.get("Online") else None, "whose": whose[:60]})
    return sorted(out, key=lambda d: (not d["on"], -(d["seen"] or 0), d["name"]))[:60]


FEEDS = {"prowlarr": prowlarr, "bazarr": bazarr, "maintainerr": maintainerr, "proxy": proxy_feed, "immich": immich, "nextcloud": nextcloud, "vpn": vpn}
ACTS = {"prowlarr": act_prowlarr, "bazarr": act_bazarr, "maintainerr": act_maintainerr, "proxy": act_proxy, "vpn": act_vpn, **{a: act_arr(a) for a in ("sonarr", "radarr", "lidarr")}}
ALL_FEEDS.update(FEEDS)
