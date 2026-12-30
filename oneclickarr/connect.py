"""Sets the apps up after they start: logins, folders, and the links between them.

Every step looks first and changes only what is missing, so all of it can safely run again.
"""
import base64
import configparser
import contextlib
import datetime
import hashlib
import hmac
import html
import io
import json
import os
import re
import secrets
import time
import urllib.parse
import zoneinfo

from . import anime, engine
from .net import Refused, ask

SORTS = {"sonarr": ("tv", "tvCategory", "/data/media/tv", "v3"), "radarr": ("movies", "movieCategory", "/data/media/movies", "v3"), "lidarr": ("music", "musicCategory", "/data/media/music", "v1")}
PLEX_FILE = "Library/Application Support/Plex Media Server/Preferences.xml"
OLD_TOPIC = "server"  # what everything went to before version 0.9.5. Anybody in the house could guess it
LETTERS = "23456789abcdefghjkmnpqrstuvwxyz"  # without the ones that look alike


def new_topic():
    """The one channel in ntfy that everything goes to. Its name works like a password, so nobody can guess it."""
    return "oneclickarr-" + "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(4))
ARR = {**{k: v[3] for k, v in SORTS.items()}, "prowlarr": "v1"}


class Snag(Exception):
    """A step that did not work. The text is shown to the person."""


class Silent(Snag):
    """Nobody answered at all."""


class Stranger(Snag):
    """It answered, and does not know this login. Trying the same again and again does not help, and some apps then close the door for a while."""


def strange(e, text):
    """What to raise when signing in did not work. An app that is busy or starting says no as well, and that is not about the login."""
    return Stranger(text) if e.status in (400, 401, 403, 422) else e


class Later(Snag):
    """A step that waits for something else. Nothing is wrong, and OneClickarr tries it again by itself."""


class Soon(Later):
    """The same, but it is worth waiting a few seconds for."""


class Shut(Later):
    """The app lets nobody from this computer sign in for a while, after wrong passwords. until: when it does again."""

    def __init__(self, text, until):
        super().__init__(text)
        self.until = until


class Apart(Later):
    """Two apps that OneClickarr leaves alone on purpose. The text says why, and it is no mistake."""


# ---- Files written before the first start ----

TORRENTS, NEWS = ("qbittorrent", "transmission"), ("sabnzbd", "nzbget")
DOWN = (*TORRENTS, *NEWS)  # the apps that download
SERVARR = {"qbittorrent": "QBittorrent", "sabnzbd": "Sabnzbd", "transmission": "Transmission", "nzbget": "Nzbget"}  # what Sonarr and the others call them
PREPARE, MORE, WHY = {}, [], {}  # filled by extras.py: first settings, links and what a link is for


def prepare(app, box):
    """Gives apps without a setup page their settings before they start for the first time."""
    if app in PREPARE:
        PREPARE[app](box)
    if app == "qbittorrent":
        path = os.path.join(box.config(app), "qBittorrent", "config", "qBittorrent.conf")
        if os.path.exists(path):
            return
        salt = secrets.token_bytes(16)
        key = hashlib.pbkdf2_hmac("sha512", box.password.encode(), salt, 100000, 64)
        secret = f"{base64.b64encode(salt).decode()}:{base64.b64encode(key).decode()}"
        text = "\n".join([
            "[LegalNotice]", "Accepted=true", "", "[Meta]", "MigrationVersion=9999", "", "[BitTorrent]",
            "Session\\DefaultSavePath=/data/downloads/torrents", "Session\\TempPath=/data/downloads/torrents/incomplete", "Session\\TempPathEnabled=true",
            "Session\\DisableAutoTMMByDefault=false", "Session\\DisableAutoTMMTriggers\\CategorySavePathChanged=false", "",
            "[WebUI]", "Address=*", "ServerDomains=*", f"Username={box.user}", f'Password_PBKDF2="@ByteArray({secret})"', ""])
        box.write(path, text)
    if app == "sabnzbd":
        path = os.path.join(box.config(app), "sabnzbd.ini")
        if os.path.exists(path):
            return
        quoted = box.password.replace("\\", "\\\\").replace('"', '\\"')
        lines = ["__version__ = 19", "__encoding__ = utf-8", "[misc]", "host = 0.0.0.0", "port = 8080", "check_new_rel = 0",
                 f"api_key = {secrets.token_hex(16)}", f"nzb_key = {secrets.token_hex(16)}", f"username = {box.user}", f'password = "{quoted}"',
                 "download_dir = /data/downloads/usenet/incomplete", "complete_dir = /data/downloads/usenet", "permissions = 775",
                 "direct_unpack = 1", f"host_whitelist = sabnzbd, vpn, {box.host}", "[categories]", "[[*]]", "name = *", "order = 0", "pp = 3", 'dir = ""', "priority = 0"]
        for n, kind in enumerate(("movies", "tv", "music", "books"), 1):
            lines += [f"[[{kind}]]", f"name = {kind}", f"order = {n}", 'pp = ""', f"dir = {kind}", "priority = -100"]
        box.write(path, "\n".join(lines) + "\n")


    if app == "komf":  # it does not start without its settings file. The reading apps are added to it once they answer
        path = os.path.join(box.config(app), "application.yml")
        if not os.path.exists(path):
            box.write(path, json.dumps(KOMF, indent=1) + "\n")
    if app == "immich-kiosk":
        box.own(app).setdefault("secrets", {})["immich"] = box.own("immich").get("secrets", {}).get("api_key", "")
    if app == "tautulli":
        path = os.path.join(box.config(app), "config.ini")
        if os.path.exists(path):
            return
        salt = base64.b64encode(secrets.token_bytes(16))
        key = base64.b64encode(hashlib.pbkdf2_hmac("sha256", box.password.encode(), salt, 600000, 24)).decode()
        box.write(path, f"[General]\nhttp_username = {box.user}\nhttp_password = PBKDF2$sha256$600000${salt.decode()}${key}\nhttp_hash_password = 1\nhttp_hashed_password = 1\n[Advanced]\n[PMS]\n[Monitoring]\n")


def basic(user, password):
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


def rescan(app, kind, box):
    """Lets an app look for new files now. True when it does."""
    try:
        user, password = box.login(app) if app in ("navidrome", "audiobookshelf", "kavita", "komga") else (None, None)
        if app == "jellyfin":
            jelly(box, "/Library/Refresh", "POST")
        elif app == "emby":
            emby(box, "/Library/Refresh", "POST")
        elif app == "plex":
            plex(box, "/library/sections/all/refresh", token=key_of("plex", box) if box.own("plex").get("options", {}).get("claim") == "" else None)
        elif app == "navidrome":
            salt = secrets.token_hex(6)
            ask(f"{box.url(app)}/rest/startScan?" + urllib.parse.urlencode({"u": user, "s": salt, "t": hashlib.md5((password + salt).encode()).hexdigest(), "v": "1.16.1", "c": "oneclickarr", "f": "json"}))
        elif app == "audiobookshelf":
            me = ask(f"{box.url(app)}/login", "POST", {"username": user, "password": password}).json()["user"]
            signed = {"Authorization": f"Bearer {me.get('accessToken') or me['token']}"}
            for library in ask(f"{box.url(app)}/api/libraries", headers=signed).json()["libraries"]:
                if box.there(app) or any(f["fullPath"].startswith(f"/data/media/{kind}") for f in library["folders"]):
                    ask(f"{box.url(app)}/api/libraries/{library['id']}/scan", "POST", headers=signed)
        elif app == "kavita":
            token = ask(f"{box.url(app)}/api/Account/login", "POST", {"username": user, "password": password}).json()["token"]
            ask(f"{box.url(app)}/api/Library/scan-all", "POST", {}, headers={"Authorization": f"Bearer {token}"})
        elif app == "komga":
            signed = basic(user, password)
            for library in ask(f"{box.url(app)}/api/v1/libraries", headers=signed).json():
                ask(f"{box.url(app)}/api/v1/libraries/{library['id']}/scan", "POST", headers=signed)
        else:
            return False
        return True
    except (Snag, Refused, OSError, ValueError, KeyError):
        return False  # it looks by itself later anyway


# ---- Keys the apps made for themselves ----

def key_of(app, box):
    try:
        if app in ARR:
            with open(box.file(app, "config.xml"), encoding="utf-8") as f:
                return re.search(r"<ApiKey>(\w+)</ApiKey>", f.read()).group(1)
        if app == "sabnzbd":
            with open(box.file(app, "sabnzbd.ini"), encoding="utf-8") as f:
                return re.search(r"^api_key = (\w+)", f.read(), re.M).group(1)
        if app == "bazarr":
            with open(box.file(app, "config/config.yaml"), encoding="utf-8") as f:
                return re.search(r"^auth:\n(?:  .*\n)*?  apikey: ['\"]?(\w+)", f.read(), re.M).group(1)
        if app == "seerr":
            with open(box.file(app, "settings.json"), encoding="utf-8") as f:
                return json.load(f)["main"]["apiKey"]
        if app == "tautulli":
            with open(box.file(app, "config.ini"), encoding="utf-8") as f:
                return re.search(r"^api_key = \"?(\w+)", f.read(), re.M).group(1)
        if app == "plex":
            with open(box.file(app, f"config/{PLEX_FILE}"), encoding="utf-8") as f:
                return re.search(r'PlexOnlineToken="([^"]+)"', f.read()).group(1)
    except (OSError, AttributeError, KeyError, ValueError) as e:
        if app == "plex":
            raise Later("Plex is not linked to your Plex account yet.") from e
        if box.there(app):
            raise Snag(f"OneClickarr could not read the settings of {box.name(app)}. Is their folder on this computer?") from e
        raise Soon(f"{box.name(app)} has not finished starting yet.") from e
    key = box.own(app).get("secrets", {}).get("api_key")
    if not key:
        if box.there(app):
            box.login(app)  # says so when it is missing
        raise Snag(f"{box.name(app)} is not set up yet.")
    return key


def arr(app, box, path, method="GET", data=None, timeout=30):
    return ask(f"{box.url(app)}/api/{ARR[app]}/{path}", method, data, headers={"X-Api-Key": key_of(app, box)}, timeout=timeout).json()


def fields(item, values):
    """Fills in the named fields of a Sonarr-style form."""
    for field in item["fields"]:
        if field["name"] in values:
            field["value"] = values[field["name"]]
    return item


# ---- One app on its own ----

def set_up_arr(app, box):
    box.own(app)["key"] = key_of(app, box)  # so that it stays the same when its settings file has to be written anew, see repair.py
    host = arr(app, box, "config/host")
    if host["authenticationMethod"] in ("none", "external") or not host.get("username"):
        host.update(authenticationMethod="forms", authenticationRequired="enabled", username=box.user, password=box.password, passwordConfirmation=box.password, analyticsEnabled=False)
        arr(app, box, "config/host", "PUT", host)
    if app == "prowlarr":
        first_site(box)
        return
    folder = SORTS[app][2]
    if not any(f["path"].rstrip("/") == folder for f in arr(app, box, "rootfolder")):
        body = {"path": folder}
        if app == "lidarr":
            body.update(name="Music", defaultTags=[], defaultMonitorOption="all", defaultNewItemMonitorOption="all",
                        defaultQualityProfileId=arr(app, box, "qualityprofile")[0]["id"], defaultMetadataProfileId=arr(app, box, "metadataprofile")[0]["id"])
        arr(app, box, "rootfolder", "POST", body)
    if app == "sonarr" and box.desk.care("anime")["on"] and not any(anime.is_folder(f["path"]) for f in arr(app, box, "rootfolder")):
        if not box.desk.state["settings"].get("places", {}).get("anime"):
            box.desk.make_folders(box.desk.state["settings"]["data"], *box.desk.owner())  # an older OneClickarr did not make this one
        arr(app, box, "rootfolder", "POST", {"path": anime.PLACE})
    if not box.own(app).get("named"):
        naming = arr(app, box, "config/naming")
        naming[{"sonarr": "renameEpisodes", "radarr": "renameMovies", "lidarr": "renameTracks"}[app]] = True
        arr(app, box, "config/naming", "PUT", naming)
        box.own(app)["named"] = True
    if not box.own(app).get("extras"):  # subtitles and lyrics that come with a download move along with it
        media = arr(app, box, "config/mediamanagement")
        media.update(importExtraFiles=True, extraFileExtensions="lrc,txt" if app == "lidarr" else "srt,ass,ssa,sub,idx")
        arr(app, box, "config/mediamanagement", "PUT", media)
        box.own(app)["extras"] = True


def first_site(box):
    """Internet Archive is free, needs no account, and everything on it is there for anyone, so searching works from the start."""
    if box.own("prowlarr").get("first_site"):
        return
    if not arr("prowlarr", box, "indexer"):
        new = next((s for s in arr("prowlarr", box, "indexer/schema", timeout=60) if s.get("definitionName", "").lower() == "internetarchive"), None)
        if not new:  # Prowlarr gets its list of sites from the internet a moment after its first start
            raise Later("Prowlarr has not downloaded its list of sites yet.")
        new.update(enable=True, appProfileId=arr("prowlarr", box, "appprofile")[0]["id"], priority=25)
        arr("prowlarr", box, "indexer?forceSave=true", "POST", new, timeout=90)
    box.own("prowlarr")["first_site"] = True


JELLY = 'MediaBrowser Client="OneClickarr", Device="OneClickarr", DeviceId="oneclickarr", Version="1"'


def jelly(box, path, method="GET", data=None, timeout=20):
    return ask(f"{box.url('jellyfin')}{path}", method, data, headers={"Authorization": f'{JELLY}, Token="{key_of("jellyfin", box)}"'}, timeout=timeout).json()


def jelly_sign_in(box):
    """Some things in Jellyfin belong to a person, so the key above is not enough for them."""
    user, password = box.login("jellyfin")
    token = ask(f"{box.url('jellyfin')}/Users/AuthenticateByName", "POST", {"Username": user, "Pw": password}, headers={"Authorization": JELLY}).json()["AccessToken"]
    return {"Authorization": f'{JELLY}, Token="{token}"'}


def set_up_jellyfin(box):
    url = box.url("jellyfin")
    if not ask(f"{url}/System/Info/Public").json().get("StartupWizardCompleted"):
        language = "en-US"
        ask(f"{url}/Startup/Configuration", "POST", {"UICulture": language, "MetadataCountryCode": "US", "PreferredMetadataLanguage": "en", "ServerName": box.desk.state["settings"]["name"]})
        ask(f"{url}/Startup/User")  # makes the first account, which the next line then names
        ask(f"{url}/Startup/User", "POST", {"Name": box.user, "Password": box.password})
        ask(f"{url}/Startup/RemoteAccess", "POST", {"EnableRemoteAccess": True, "EnableAutomaticPortMapping": False})
        ask(f"{url}/Startup/Complete", "POST")
    if not box.own("jellyfin").setdefault("secrets", {}).get("api_key"):
        try:
            signed = jelly_sign_in(box)
        except Refused as e:
            raise Snag("Jellyfin was set up before with another password, so OneClickarr can't sign in to it.") from e
        ask(f"{url}/Auth/Keys?app=OneClickarr", "POST", headers=signed)
        keys = [k for k in ask(f"{url}/Auth/Keys", headers=signed).json()["Items"] if k["AppName"] == "OneClickarr"]
        box.own("jellyfin")["secrets"]["api_key"] = keys[-1]["AccessToken"]
    known = {place for library in jelly(box, "/Library/VirtualFolders") for place in library["Locations"]}
    for name, kind, place in (("Movies", "movies", "movies"), ("Shows", "tvshows", "tv"), *([("Anime", "tvshows", "anime")] if box.desk.anime_used() else []), ("Music", "music", "music")):
        path = f"/data/media/{place}"
        if path not in known:
            jelly(box, f"/Library/VirtualFolders?name={name}&collectionType={kind}&refreshLibrary=false", "POST",
                  {"LibraryOptions": {"Enabled": True, "PathInfos": [{"Path": path}], "EnableRealtimeMonitor": True, "EnableInternetProviders": True, "EnableAutomaticSeriesGrouping": True, "AutomaticRefreshIntervalDays": 30}})
    jelly(box, "/Library/Refresh", "POST")
    jelly_chip(box)
    jelly_previews(box)


# What vainfo calls a kind of video, and what Jellyfin calls it
CHIP = {"H264High": "h264", "HEVCMain": "hevc", "MPEG2Main": "mpeg2video", "VC1Advanced": "vc1", "VP8Version0_3": "vp8", "VP9Profile0": "vp9", "AV1Profile0": "av1"}


def chip_can(text):
    """What a graphics chip reads and writes, out of its own list. None when it can't help."""
    lines = [m.groups() for m in re.finditer(r"VAProfile(\w+)\s*:\s*VAEntrypoint(\w+)", text)]
    reads, writes = {p for p, e in lines if e == "VLD"}, {p for p, e in lines if e.startswith("EncSlice")}
    if "H264High" not in reads | writes:
        return None
    return {"HardwareDecodingCodecs": [name for p, name in CHIP.items() if p in reads], "EnableDecodingColorDepth10Hevc": "HEVCMain10" in reads, "EnableDecodingColorDepth10Vp9": "VP9Profile2" in reads,
            "EnableHardwareEncoding": "H264High" in writes, "AllowHevcEncoding": "HEVCMain" in writes}


def jelly_chip(box):
    """Converting video on the graphics chip, with only the kinds of video this chip knows."""
    own = box.own("jellyfin")
    want = bool(box.desk.graphics()) and own.get("options", {}).get("graphics", True)
    if own.get("chip", False) == want:
        return
    now = jelly(box, "/System/Configuration/encoding")
    if not want:
        if now["HardwareAccelerationType"] == "vaapi":
            jelly(box, "/System/Configuration/encoding", "POST", {**now, "HardwareAccelerationType": "none"})
    elif now["HardwareAccelerationType"] == "none":  # another choice was made by the person
        worked, text = box.run("jellyfin", [], ["/usr/lib/jellyfin-ffmpeg/vainfo", "--display", "drm", "--device", now["VaapiDevice"] or "/dev/dri/renderD128"], {})
        can = chip_can(text) if worked else None
        if can:
            jelly(box, "/System/Configuration/encoding", "POST", {**now, **can, "HardwareAccelerationType": "vaapi"})
    own["chip"] = want


def jelly_previews(box):
    """Small pictures above the time bar. Making them is a lot of work, so the person switches them on."""
    want = box.own("jellyfin").get("options", {}).get("previews", False)
    if box.own("jellyfin").get("previews", False) == want:
        return
    for library in jelly(box, "/Library/VirtualFolders"):
        if library.get("CollectionType") in ("movies", "tvshows"):
            library["LibraryOptions"]["EnableTrickplayImageExtraction"] = want
            jelly(box, "/Library/VirtualFolders/LibraryOptions", "POST", {"Id": library["ItemId"], "LibraryOptions": library["LibraryOptions"]})
    box.own("jellyfin")["previews"] = want


def emby(box, path, method="GET", data=None):
    return ask(f"{box.url('emby')}/emby{path}", method, data, headers={"X-Emby-Token": key_of("emby", box)}, timeout=40).json()


def set_up_emby(box):
    url = f"{box.url('emby')}/emby"
    who = {"Authorization": JELLY.replace("MediaBrowser", "Emby")}
    if ask(f"{url}/Startup/Configuration", ok=False).status == 200:  # only answers before the first setup
        ask(f"{url}/Startup/Configuration", "POST", {"UICulture": "en-us", "MetadataCountryCode": "US", "PreferredMetadataLanguage": "en"})
        ask(f"{url}/Startup/User", "POST", {"Name": box.user, "Password": box.password})
        ask(f"{url}/Startup/RemoteAccess", "POST", {"EnableRemoteAccess": True, "EnableAutomaticPortMapping": False})
        ask(f"{url}/Startup/Complete", "POST")
    if not box.own("emby").setdefault("secrets", {}).get("api_key"):
        try:
            token = ask(f"{url}/Users/AuthenticateByName", "POST", {"Username": box.user, "Pw": box.password}, headers=who).json()["AccessToken"]
        except Refused as e:
            raise Snag("Emby was set up before with another password, so OneClickarr can't sign in to it.") from e
        signed = {"X-Emby-Token": token}
        ask(f"{url}/Auth/Keys?App=OneClickarr", "POST", headers=signed)
        keys = [k for k in ask(f"{url}/Auth/Keys", headers=signed).json()["Items"] if k["AppName"] == "OneClickarr"]
        box.own("emby")["secrets"]["api_key"] = keys[-1]["AccessToken"]
        now = emby(box, "/System/Configuration")
        emby(box, "/System/Configuration", "POST", {**now, "ServerName": box.desk.state["settings"]["name"]})
    known = {place for library in emby(box, "/Library/VirtualFolders/Query")["Items"] for place in library["Locations"]}
    for name, kind, place in (("Movies", "movies", "movies"), ("Shows", "tvshows", "tv"), *([("Anime", "tvshows", "anime")] if box.desk.anime_used() else []), ("Music", "music", "music")):
        path = f"/data/media/{place}"
        if path not in known:
            emby(box, "/Library/VirtualFolders", "POST", {"Name": name, "CollectionType": kind, "RefreshLibrary": True, "Paths": [path], "LibraryOptions": {"EnableRealtimeMonitor": True, "PathInfos": [{"Path": path}]}})


def plex(box, path, method="GET", token=None):
    head = {"X-Plex-Client-Identifier": "oneclickarr", "X-Plex-Product": "OneClickarr", "Host": "127.0.0.1:32400", **({"X-Plex-Token": token} if token else {})}
    return ask(f"{box.url('plex')}{path}", method, headers=head, timeout=60).json()


def set_up_plex(box):
    """The libraries can be made before anybody signs in. Linking the server needs the person's own code from Plex."""
    linked = plex(box, "/identity")["MediaContainer"].get("claimed")
    claim = box.own("plex").get("options", {}).get("claim")
    if not linked and claim:  # the code is only used at the very first start, so one that came later is handed over here
        try:
            plex(box, f"/myplex/claim?token={claim}", "POST")
        except Refused as e:
            box.own("plex")["options"]["claim"] = ""
            raise Snag("Plex did not take the claim code. It only works for 4 minutes. Get a new one at plex.tv/claim and type it in the settings of Plex here.") from e
        linked = True
    token = None
    if linked:
        box.own("plex").setdefault("options", {})["claim"] = ""
        token = key_of("plex", box)
    known = {place["path"] for library in plex(box, "/library/sections", token=token)["MediaContainer"].get("Directory", []) for place in library.get("Location", [])}
    for name, kind, agent, scanner, place in (("Movies", "movie", "tv.plex.agents.movie", "Plex Movie", "movies"), ("TV Shows", "show", "tv.plex.agents.series", "Plex TV Series", "tv"), *([("Anime", "show", "tv.plex.agents.series", "Plex TV Series", "anime")] if box.desk.anime_used() else []), ("Music", "artist", "tv.plex.agents.music", "Plex Music", "music")):
        path = f"/data/media/{place}"
        if path not in known:
            plex(box, "/library/sections?" + urllib.parse.urlencode({"name": name, "type": kind, "agent": agent, "scanner": scanner, "language": "en-US", "location": path}), "POST", token)
    settings = {"FriendlyName": box.desk.state["settings"]["name"], "FSEventLibraryUpdatesEnabled": 1, "FSEventLibraryPartialScanEnabled": 1, "ScheduledLibraryUpdatesEnabled": 1}
    if not box.own("plex").get("named"):
        plex(box, "/:/prefs?" + urllib.parse.urlencode(settings), "PUT", token)
        box.own("plex")["named"] = True


def set_up_navidrome(box):
    try:
        ask(f"{box.url('navidrome')}/auth/createAdmin", "POST", {"username": box.user, "password": box.password})
    except Refused as e:
        if e.status != 403:  # 403 = there is an account already
            raise


def set_up_audiobookshelf(box):
    url = box.url("audiobookshelf")
    if not ask(f"{url}/status").json()["isInit"]:
        ask(f"{url}/init", "POST", {"newRoot": {"username": box.user, "password": box.password}})
    try:
        user = ask(f"{url}/login", "POST", dict(zip(("username", "password"), box.login("audiobookshelf")))).json()["user"]
    except Refused as e:
        raise Snag("Audiobookshelf was set up before with another password.") from e
    signed = {"Authorization": f"Bearer {user.get('accessToken') or user['token']}"}
    known = {f["fullPath"] for library in ask(f"{url}/api/libraries", headers=signed).json()["libraries"] for f in library["folders"]}
    for name, kind, icon, source in (("Audiobooks", "book", "audiobookshelf", "audible"), ("Podcasts", "podcast", "podcast", "itunes")):
        path = f"/data/media/{name.lower()}"
        if path not in known:
            ask(f"{url}/api/libraries", "POST", {"name": name, "folders": [{"fullPath": path}], "icon": icon, "mediaType": kind, "provider": source, "settings": {"autoScanCronExpression": "0 * * * *"}}, headers=signed)  # each hour, because network drives do not tell when something is new
    if box.has_email and not user.get("email"):
        ask(f"{url}/api/users/{user['id']}", "PATCH", {"email": box.email}, headers=signed)


def set_up_kavita(box):
    url = box.url("kavita")
    if not ask(f"{url}/api/Admin/exists").json():
        ask(f"{url}/api/Account/register", "POST", {"username": box.user, "password": box.password, "email": box.email if box.has_email else ""})
    try:
        token = ask(f"{url}/api/Account/login", "POST", dict(zip(("username", "password"), box.login("kavita")))).json()["token"]
    except Refused as e:
        raise Snag("Kavita was set up before with another password.") from e
    signed = {"Authorization": f"Bearer {token}"}
    known = {f for library in ask(f"{url}/api/Library/libraries", headers=signed).json() for f in library["folders"]}
    for name, kind, place in (("Books", 2, "books"), ("Comics", 1, "comics")):
        if f"/data/media/{place}" not in known:
            ask(f"{url}/api/Library/create", "POST", {
                "name": name, "type": kind, "folders": [f"/data/media/{place}"], "fileGroupTypes": [1, 2, 3, 4], "excludePatterns": [], "metadataProvider": 2, "folderWatching": True,
                "includeInDashboard": True, "includeInSearch": True, "manageCollections": True, "manageReadingLists": True, "allowScrobbling": False, "allowMetadataMatching": False}, headers=signed)


def sab(box, **query):
    form = {"output": "json", "apikey": key_of("sabnzbd", box), **query}
    got = ask(f"{box.url('sabnzbd')}/api", "POST", form=form).json()
    if isinstance(got, dict) and got.get("error"):
        raise Snag(f"SABnzbd said: {got['error']}")
    return got


def set_up_sabnzbd(box):
    news = box.own("sabnzbd").get("options", {})
    if news.get("news_host"):
        sab(box, mode="set_config", section="servers", keyword="oneclickarr", name="oneclickarr", displayname=news["news_host"], host=news["news_host"], port="563", ssl="1",
            username=news.get("news_user", ""), password=news.get("news_password", ""), connections=str(news.get("news_connections", 20)), enable="1")


def sab_queue(box):
    """What SABnzbd loads now. One answer serves the numbers of the app and the box with the downloads."""
    return rarely("sab", lambda: sab(box, mode="queue", limit=40)["queue"], 2, 2)


def qbit(box):
    """Signs in to qBittorrent and returns a function that asks it things."""
    url, (user, password) = box.url("qbittorrent"), box.login("qbittorrent")
    got = ask(f"{url}/api/v2/auth/login", "POST", form={"username": user, "password": password}, headers={"Referer": url}, ok=False)
    if got.status >= 500:
        raise Refused(got.status, got.body)
    if got.status >= 400 or not got.cookies():
        raise Stranger("qBittorrent does not accept this login. Was it changed inside qBittorrent?")
    cookie = got.cookies()
    return lambda path, form=None, ok=True: ask(f"{url}/api/v2/{path}", "POST" if form is not None else "GET", form=form, headers={"Cookie": cookie, "Referer": url}, ok=ok)


loads = {}  # what qBittorrent said so far, and with which sign-in
LOADS = ("name", "state", "eta", "amount_left", "dlspeed", "progress", "added_on")


def torrents(box):
    """({id: torrent}, the speeds now). One sign-in lasts, and qBittorrent says only what changed since the last question, like
    for its own page. So it can be asked every few seconds, also with thousands of torrents."""
    return rarely("torrents", lambda: read_torrents(box), 2, 2)


def read_torrents(box):
    who = (box.url("qbittorrent"), *box.login("qbittorrent"))
    for _ in range(2):
        if loads.get("who") != who:
            loads.clear()
            loads.update(call=qbit(box), who=who, rid=0, torrents={}, state={})
        got = loads["call"](f"sync/maindata?rid={loads['rid']}", ok=False)
        if got.status != 403:
            break
        loads.clear()  # it was started again, or nobody asked for a long time
    if got.status >= 400:
        raise Refused(got.status, got.body)
    new = got.json()
    if new.get("full_update"):
        loads.update(torrents={}, state={})
    for i, t in (new.get("torrents") or {}).items():
        loads["torrents"].setdefault(i, {}).update({k: t[k] for k in LOADS if k in t})
    for i in new.get("torrents_removed") or []:
        loads["torrents"].pop(i, None)
    loads["state"].update({k: v for k, v in (new.get("server_state") or {}).items() if k in ("dl_info_speed", "up_info_speed")})
    loads["rid"] = new["rid"]
    return loads["torrents"], loads["state"]


def set_up_qbittorrent(box):
    call = qbit(box)
    known = call("torrents/categories").json()
    for kind in ("movies", "tv", "music", "books"):
        if kind not in known:
            call("torrents/createCategory", {"category": kind, "savePath": f"/data/downloads/torrents/{kind}"})


def link_bazarr_player(box):
    """New subtitles show up in Jellyfin right away instead of after its next look."""
    url, head = f"{box.url('bazarr')}/api/system/settings", {"X-API-KEY": key_of("bazarr", box)}
    now = ask(url, headers=head).json()
    if "jellyfin" not in now or now["general"].get("use_jellyfin") and now["jellyfin"].get("movie_library_ids"):
        return
    kinds = {"movies": "movie", "tvshows": "series"}
    found = {k: [f for f in jelly(box, "/Library/VirtualFolders") if (f.get("CollectionType") or "").lower() == k] for k in kinds}
    if not any(found.values()):
        raise Later("Jellyfin has no movies or shows yet.")
    form = [("settings-general-use_jellyfin", "true"), ("settings-jellyfin-url", box.url("jellyfin", "bazarr")), ("settings-jellyfin-apikey", key_of("jellyfin", box))]
    for k, kind in kinds.items():
        if found[k]:
            form += [(f"settings-jellyfin-{kind}_library", f["Name"]) for f in found[k]] + [(f"settings-jellyfin-{kind}_library_ids", f["ItemId"]) for f in found[k]] + [(f"settings-jellyfin-update_{kind}_library", "true")]
    ask(url, "POST", form=form, headers=head, timeout=60)


def set_up_bazarr(box):
    own = box.own("bazarr")
    options, head = own.get("options", {}), {"X-API-KEY": key_of("bazarr", box)}
    form = []
    if not own.get("signed"):
        form += [("settings-auth-type", "form"), ("settings-auth-username", box.user), ("settings-auth-password", box.password), ("settings-analytics-enabled", "false")]
    language = options.get("language", "en")
    if own.get("language") != language:
        item = {"id": 1, "language": language, "audio_exclude": "False", "hi": "False", "forced": "False"}
        profile = [{"profileId": 1, "name": "My language", "cutoff": None, "items": [item], "mustContain": [], "mustNotContain": [], "originalFormat": None, "tag": None}]
        form += [("languages-enabled", language), ("languages-profiles", json.dumps(profile))]
        for kind in ("serie", "movie"):
            form += [(f"settings-general-{kind}_default_enabled", "true"), (f"settings-general-{kind}_default_profile", "1")]
    sites = ask(f"{box.url('bazarr')}/api/system/settings", headers=head).json()["general"].get("enabled_providers") or []
    wanted = list(sites) or ["embeddedsubtitles", "tvsubtitles"]  # these two work without an account
    if options.get("subs_user"):
        wanted += ["opensubtitlescom"] if "opensubtitlescom" not in wanted else []
        form += [("settings-opensubtitlescom-username", options["subs_user"]), ("settings-opensubtitlescom-password", options.get("subs_password", ""))]
    if wanted != sites:
        form += [("settings-general-enabled_providers", w) for w in wanted]
    if form:
        ask(f"{box.url('bazarr')}/api/system/settings", "POST", form=form, headers=head, timeout=60)
    own.update(signed=True, language=language)


def immich(box, path, method="GET", data=None, signed=None):
    return ask(f"{box.url('immich')}/api/{path}", method, data, headers=signed, timeout=40).json()


def set_up_immich(box):
    try:
        immich(box, "auth/admin-sign-up", "POST", {"email": box.mail("immich"), "password": box.password, "name": box.user})
    except Refused as e:
        if e.status != 400:  # 400 = there is an account already
            raise
    try:
        signed = {"Authorization": f"Bearer {immich(box, 'auth/login', 'POST', dict(zip(('email', 'password'), box.login('immich'))))['accessToken']}"}
    except Refused as e:
        raise Snag("Immich was set up before with another password.") from e
    if not box.own("immich").get("welcomed"):  # skips the tour with questions, all of its answers are fine as they are
        immich(box, "system-metadata/admin-onboarding", "POST", {"isOnboarded": True}, signed)
        immich(box, "users/me/onboarding", "PUT", {"isOnboarded": True}, signed)
        box.own("immich")["welcomed"] = True
    if not box.own("immich").setdefault("secrets", {}).get("api_key"):
        made = immich(box, "api-keys", "POST", {"name": "OneClickarr", "permissions": ["all"]}, signed)
        box.own("immich")["secrets"]["api_key"] = made["secret"]


def link_kiosk(box):
    box.own("immich-kiosk").setdefault("secrets", {})["immich"] = key_of("immich", box)
    box.restart("immich-kiosk")


def set_up_romm(box):
    url = box.url("romm")
    first = ask(f"{url}/api/heartbeat")
    if first.json()["SYSTEM"]["SHOW_SETUP_WIZARD"]:
        cookie = first.cookies()
        safe = {"Cookie": cookie, "x-csrftoken": next((c.split("=", 1)[1] for c in cookie.split("; ") if c.startswith("romm_csrftoken=")), "")}
        ask(f"{url}/api/setup/platforms", "POST", CONSOLES, headers=safe, timeout=60)
        ask(f"{url}/api/users", "POST", {"username": box.user, "password": box.password, "email": box.email, "role": "admin"}, headers=safe)


# The consoles whose games RomM can play right in the browser. Each gets a folder.
CONSOLES = ["nes", "snes", "n64", "gb", "gbc", "gba", "nds", "genesis", "sms", "gamegear", "saturn", "psx", "psp", "atari2600", "arcade"]


def adguard(box, path, data=None):
    login = box.login("adguard")
    try:
        return ask(f"{box.url('adguard')}/control/{path}", "GET" if data is None else "POST", data, headers=basic(*login) if any(login) else None, timeout=40)
    except Refused as e:
        raise strange(e, "AdGuard Home does not accept this login. Was it changed there?") if e.status in (401, 403) else e from None


def knock_adguard(box):
    """One try at its door. After five wrong ones it opens to nobody from this computer for 15 minutes, not even with the right password, so each one counts."""
    login = box.login("adguard")
    if any(login):
        got = ask(f"{box.url('adguard')}/control/login", "POST", dict(zip(("name", "password"), login)), ok=False)
        if got.status == 429:
            left = next((int(v) for k, v in got.headers if k.lower() == "retry-after" and v.isdigit()), 900)
            raise Shut("AdGuard Home lets nobody sign in from this server for a while, because a wrong password was tried several times.", time.time() + left + 5)
        if got.status in (400, 401, 403):
            raise Stranger("AdGuard Home does not accept this login.")
    adguard(box, "status")


def set_up_adguard(box):
    if ask(f"{box.url('adguard')}/control/install/get_addresses", ok=False).status == 200:  # only answers before the first setup
        everywhere = {"ip": "0.0.0.0"}
        adguard(box, "install/configure", {"web": {**everywhere, "port": 3000}, "dns": {**everywhere, "port": 53}, "username": box.user, "password": box.password})
        time.sleep(1)
        adguard(box, "dns_config", {"ratelimit": 0})  # it starts with 20 questions a second for the whole home together, which a few phones can reach. This is no public server


NEW_BOOK_LOGIN = """
import os, sqlite3
from werkzeug.security import check_password_hash, generate_password_hash
db = sqlite3.connect("/config/app.db", timeout=20)
now = db.execute("select password from user where id = 1").fetchone()  # gone when an admin deleted it. The owner got a new one then
if now and check_password_hash(now[0], "admin123"):
    db.execute("update user set name = ?, password = ? where id = 1", (os.environ["NEW_USER"], generate_password_hash(os.environ["NEW_PASSWORD"])))
    db.commit()
"""


def set_up_calibre_web(box):
    """It starts with a password that everybody knows. This puts the person's own login in its place."""
    worked, text = box.run("calibre-web", ["-e", "NEW_USER", "-e", "NEW_PASSWORD"], ["python3", "-c", NEW_BOOK_LOGIN], {"NEW_USER": box.user, "NEW_PASSWORD": box.password})
    if not worked:
        raise Snag("Its starting password could not be changed. Do it yourself: sign in with admin and admin123.")


def bindery(box, path, method="GET", data=None):
    return ask(f"{box.url('bindery')}/api/v1/{path}", method, data, headers={"X-Api-Key": key_of("bindery", box)}).json()


def set_up_bindery(box):
    url = f"{box.url('bindery')}/api/v1/auth"
    login = dict(zip(("username", "password"), box.login("bindery")))
    if ask(f"{url}/status").json()["setupRequired"]:
        ask(f"{url}/setup", "POST", login)
    if not box.own("bindery").setdefault("secrets", {}).get("api_key"):
        try:
            cookie = ask(f"{url}/login", "POST", login).cookies()
        except Refused as e:
            raise Snag("Bindery was set up before with another password.") from e
        box.own("bindery")["secrets"]["api_key"] = ask(f"{url}/config", headers={"Cookie": cookie}).json()["apiKey"]


def set_up_jellystat(box):
    url = f"{box.url('jellystat')}/auth"
    if ask(f"{url}/isConfigured").json()["state"] == 0:
        # The person signs in with the login from the environment. This one only fills the place of the first account.
        ask(f"{url}/createuser", "POST", {"username": "oneclickarr", "password": secrets.token_hex(32)})


def set_up_lingarr(box):
    own = box.own("lingarr").get("options", {})
    names = dict(next(o for o in box.desk.apps["lingarr"]["options"] if o["key"] == "target")["choices"])
    language = lambda key: json.dumps([{"name": names[own[key]], "code": own[key]}])  # noqa: E731
    values = {"SOURCE_LANGUAGES": language("source"), "TARGET_LANGUAGES": language("target"), "SERVICE_TYPE": json.dumps([own["service"]])}
    url = f"{box.url('lingarr')}/api/auth"
    if ask(f"{url}/users/any").json() is False:  # it only lets the first account in while signing in is switched off
        box.give("lingarr", "lingarr", {**values, "AUTH_ENABLED": "false"})
        ask(f"{url}/signup", "POST", {"username": box.user, "password": box.password})
        ask(f"{url}/onboarding", "POST", {"enableUserAuth": "true"})
    box.give("lingarr", "lingarr", {**values, "AUTH_ENABLED": "true"})


# ---- Two apps together ----

def over_there(box, app):
    """What a form needs to know about an app from before that has something in front of its paths, or its own certificate."""
    there = box.there(app) or {}
    return {**({"urlBase": there["base"]} if there.get("base") else {}), **({"useSsl": True} if there.get("safe") else {})}


def way_in(tool, box):
    """What another app needs to sign in to a download app."""
    return {"apiKey": key_of(tool, box)} if tool == "sabnzbd" else dict(zip(("username", "password"), box.login(tool)))


def downloads_of(tool, box):
    """The folder a download app puts finished files in, as it sees it."""
    if not box.there(tool):
        return "/data/downloads"
    if tool in ("transmission", "nzbget"):
        return loaders.folder(tool, box)
    if tool == "qbittorrent":
        return qbit(box)("app/preferences").json()["save_path"].rstrip("/")
    return os.path.join("/config", sab(box, mode="get_config", section="misc", keyword="complete_dir")["config"]["misc"]["complete_dir"])


def media_of(app, box):
    """The first folder Sonarr, Radarr or Lidarr puts things in."""
    if not box.there(app):
        return SORTS[app][2]
    known = arr(app, box, "rootfolder")
    if not known:
        raise Later(f"{box.name(app)} has no folder for its files yet. Add one there, under Settings, Media Management.")
    return next((f for f in known if not anime.is_folder(f["path"])), known[0])["path"].rstrip("/")


def anime_of(box):
    """The folder Sonarr keeps anime in, or None"""
    return anime.roots([f["path"] for f in arr("sonarr", box, "rootfolder")])[1]


def same_folder(box, a, b, path):
    """Two apps that hand files to each other have to see them in the same place. With one from before, that is not certain."""
    if not (box.there(a) or box.there(b)):
        return
    one, other = box.desk.folders_in(a), box.desk.folders_in(b)
    if not shared_path(one, other, path) and b in DOWN and not box.there(a) and box.desk.share_downloads(a, b, path):
        box.restart(a)
        one = box.desk.folders_in(a)
    if not shared_path(one, other, path):
        old = a if box.there(a) else b
        where = outside(other if old == a else one, path)  # the folder of the one that stays as it is
        raise Apart(f"{box.name(a)} and {box.name(b)} do not see the same folder, so they can't hand each other files. To change that, give {box.name(old)} the folder {where or 'they should share'} as {path}, in the place where you made it, and press Connect.")


SPLIT = re.compile(r"(.+?) and (.+?) do not see the same folder, so they can't hand each other files\. To change that, give (.+?) the folder (.+) as (/\S+), in the place where you made it, and press Connect\.")


def fewer_notes(notes):
    """One app that sees other folders than all the others gets one text instead of one for each of them."""
    out, same = [], {}
    for n in notes:
        said = SPLIT.fullmatch(n)
        if said:
            a, b, old, where, path = said.groups()
            if old not in same:
                same[old] = ([], [], n)
                out.append(same[old])
            same[old][0].append(b if a == old else a)
            if (where, path) not in same[old][1]:
                same[old][1].append((where, path))
        else:
            out.append(n)
    names = {id(x): old for old, x in same.items()}
    listed = lambda x: x[0] if len(x) == 1 else f"{', '.join(x[:-1])} and {x[-1]}"  # noqa: E731
    return [x if isinstance(x, str) else x[2] if len(x[0]) == 1 else f"{names[id(x)]} does not see the same folders as {listed(x[0])}, so they can't hand each other files. To change that, give {names[id(x)]} the folder {listed([f'{w} as {p}' for w, p in x[1]])}, in the place where you made it, and press Connect." for x in out]


def outside(mounts, inside):
    """Where a path of a container is on this computer, or None when it is not in a folder or volume."""
    best = max((m for m in mounts if m.get("Source") and (inside == m["Destination"] or inside.startswith(m["Destination"].rstrip("/") + "/"))), key=lambda m: len(m["Destination"]), default=None)
    return best and best["Source"].rstrip("/") + inside[len(best["Destination"].rstrip("/")):]


def shared_path(one, other, path):
    a, b = outside(one, path), outside(other, path)
    return bool(a) and a == b


def may_link(a, b, a_there, b_there):
    """Which links fit an app that was here before: only ones that add something, and never between two that the person set up."""
    if not (a_there or b_there):
        return True
    if b == "authelia":
        return False
    if b == "tailscale":
        return not a_there
    if a_there and b_there:
        return False
    if a_there:
        return a in ARR or (a, b) in {("bazarr", "sonarr"), ("bazarr", "radarr"), ("seerr", "sonarr"), ("seerr", "radarr"), ("seerr", "jellyfin"), ("seerr", "emby"), ("seerr", "plex"), ("maintainerr", "sonarr"), ("maintainerr", "radarr"), ("bindery", "prowlarr"), *(("bindery", t) for t in DOWN), ("jellyfin", "seerr")}
    return (a, b) not in {("bindery", "calibre-web"), ("adguard", "unbound")}


# ---- An app that was here before: a way in, and nothing else ----

def token_in(box, app, url, head, key):
    """Asks Jellyfin or Emby for a key that belongs to OneClickarr."""
    user, password = box.login(app)
    try:
        got = ask(f"{url}/Users/AuthenticateByName", "POST", {"Username": user, "Pw": password}, headers={"Authorization": head}).json()
    except Refused as e:
        raise strange(e, f"{box.name(app)} does not accept this login.") from None
    if not got["User"]["Policy"]["IsAdministrator"]:
        raise Snag(f"{user} may not change settings in {box.name(app)}. Use the login of its administrator.")
    signed = key(got["AccessToken"])
    ask(f"{url}/Auth/Keys?App=OneClickarr", "POST", headers=signed)
    mine = [k for k in ask(f"{url}/Auth/Keys", headers=signed).json()["Items"] if k["AppName"] == "OneClickarr"]
    box.own(app).setdefault("secrets", {})["api_key"] = mine[-1]["AccessToken"]


def get_in(app, box):
    """Checks that OneClickarr can talk to it. Changes nothing, apart from a key of its own where there is no other way."""
    name, url = box.name(app), box.url(app)
    secret = box.own(app).setdefault("secrets", {})

    def refused(work):
        try:
            return work()
        except Refused as e:
            raise strange(e, f"{name} does not accept this login.") from None
    login = lambda *names: dict(zip(names, box.login(app)))  # noqa: E731
    if app in ARR:
        arr(app, box, "system/status")
    elif app == "sabnzbd":
        sab(box, mode="queue")
    elif app in ("transmission", "nzbget"):
        loaders.folder(app, box)
    elif app == "bazarr":
        ask(f"{url}/api/badges", headers={"X-API-KEY": key_of(app, box)})
    elif app == "seerr":
        seerr(box, "status")
    elif app == "tautulli":
        if ask(f"{url}/api/v2?apikey={key_of(app, box)}&cmd=get_server_info").json()["response"]["result"] != "success":
            raise Snag("Tautulli does not let other programs ask it. Switch on its API in Tautulli under Settings, Web Interface.")
    elif app == "plex":
        plex(box, "/library/sections", token=key_of(app, box))
    elif app in ("jellyfin", "emby"):
        if secret.get("api_key"):
            with contextlib.suppress(Refused):  # still good
                (jelly if app == "jellyfin" else emby)(box, "/System/Info")
                return
            secret.pop("api_key")
        if app == "jellyfin":
            token_in(box, app, url, JELLY, lambda t: {"Authorization": f'{JELLY}, Token="{t}"'})
        else:
            token_in(box, app, f"{url}/emby", JELLY.replace("MediaBrowser", "Emby"), lambda t: {"X-Emby-Token": t})
    elif app == "qbittorrent":
        qbit(box)("auth/logout", {}, ok=False)
    elif app == "immich":
        if not secret.get("api_key"):
            token = refused(lambda: immich(box, "auth/login", "POST", login("email", "password")))["accessToken"]
            secret["api_key"] = immich(box, "api-keys", "POST", {"name": "OneClickarr", "permissions": ["all"]}, {"Authorization": f"Bearer {token}"})["secret"]
        refused(lambda: immich(box, "admin/users", signed={"x-api-key": secret["api_key"]}))
    elif app == "audiobookshelf":
        if refused(lambda: ask(f"{url}/login", "POST", login("username", "password"))).json()["user"]["type"] not in ("root", "admin"):
            raise Snag("This login may not change settings in Audiobookshelf. Use the one of its administrator.")
    elif app == "kavita":
        refused(lambda: ask(f"{url}/api/Account/login", "POST", login("username", "password")))
    elif app == "navidrome":
        if not refused(lambda: ask(f"{url}/auth/login", "POST", login("username", "password"))).json().get("isAdmin"):
            raise Snag("This login may not change settings in Navidrome. Use the one of its administrator.")
    elif app == "komga":
        refused(lambda: ask(f"{url}/api/v2/users", headers=basic(*box.login(app))))
    elif app == "romm":
        refused(lambda: ask(f"{url}/api/users", headers=basic(*box.login(app))))
    elif app == "adguard":
        knock_adguard(box)
    elif app == "portainer":
        refused(lambda: ask(f"{url}/api/auth", "POST", login("Username", "Password")))
    elif app == "bindery":
        cookie = refused(lambda: ask(f"{url}/api/v1/auth/login", "POST", login("username", "password"))).cookies()
        secret["api_key"] = ask(f"{url}/api/v1/auth/config", headers={"Cookie": cookie}).json()["apiKey"]
    elif app == "nextcloud":
        occ_of(box)

def link_unpackerr(app, box):
    same_folder(box, "unpackerr", app, "/data/downloads")
    at = f"UN_{app.upper()}_0"
    box.give("unpackerr", app, {f"{at}_URL": box.url(app, "unpackerr"), f"{at}_API_KEY": key_of(app, box), f"{at}_PATHS_0": "/data/downloads"})


def link_lingarr(app, box):
    same_folder(box, "lingarr", app, "/data/media")
    box.give("lingarr", app, {f"{app.upper()}_URL": box.url(app, "lingarr"), f"{app.upper()}_API_KEY": key_of(app, box)})


KOMF = {"metadataProviders": {"defaultProviders": {"mangaUpdates": {"priority": 10, "enabled": True}, "aniList": {"priority": 20, "enabled": True}}}}


def link_komf(app, box):
    """Komf reads one settings file, so it is written again for all reading apps that are there."""
    parts = {}
    update = {"updateModes": ["API"], "seriesCovers": True, "aggregate": True, "mergeGenres": True, "mergeTags": True}
    for name in ("komga", "kavita"):
        if name in box.desk.state["apps"]:
            parts[name] = {"baseUri": box.url(name, "komf"), "eventListener": {"enabled": True}, "metadataUpdate": {"default": update}}
    if "komga" in parts:
        parts["komga"].update(zip(("komgaUser", "komgaPassword"), box.login("komga")))
    if "kavita" in parts:
        parts["kavita"]["apiKey"] = ask(f"{box.url('kavita')}/api/Account/login", "POST", dict(zip(("username", "password"), box.login("kavita")))).json()["apiKey"]
    text = json.dumps({**parts, **KOMF}, indent=1) + "\n"  # YAML reads JSON too
    path = os.path.join(box.config("komf"), "application.yml")
    if not os.path.exists(path) or open(path, encoding="utf-8").read() != text:
        box.write(path, text)
        engine.command(["restart", "oneclickarr-komf"], timeout=60)


def jellystat_pass(box):
    """A signed pass for Jellystat's numbers. OneClickarr made the word it signs with."""
    pack = lambda data: base64.urlsafe_b64encode(data).rstrip(b"=")  # noqa: E731
    text = pack(b'{"alg":"HS256","typ":"JWT"}') + b"." + pack(json.dumps({"user": {"id": 1, "username": box.user}, "iat": int(time.time())}).encode())
    return (text + b"." + pack(hmac.digest(box.own("jellystat")["secrets"]["session"].encode(), text, "sha256"))).decode()


def link_jellystat(player, box):
    """It counts for one media server. Jellyfin and Emby speak nearly the same, and it has to be told which of them it is."""
    url = f"{box.url('jellystat')}/auth"
    if ask(f"{url}/isConfigured").json()["state"] >= 2:
        return ("emby" in box.own("jellystat").get("env", {})) == (player == "emby")
    if player == "emby":
        if "jellyfin" in box.desk.state["apps"]:
            return False
        box.give("jellystat", "emby", {"IS_EMBY_API": "true"})
        with contextlib.suppress(Refused):  # it starts again with the new setting
            if ask(f"{url}/isConfigured").json()["state"] >= 2:
                return
    ask(f"{url}/configSetup", "POST", {"JF_HOST": box.url(player, "jellystat"), "JF_API_KEY": key_of(player, box)}, timeout=40)


def link_maintainerr_messages(box):
    """Says what is about to be cleaned up, while there is still time to say no."""
    url, c = f"{box.url('maintainerr')}/api/notifications", box.channel
    mine = next((n for n in ask(f"{url}/configurations").json() if n["agent"] == "ntfy"), None)
    old = (mine or {}).get("options") or {}
    old = json.loads(old) if isinstance(old, str) else old
    if mine and not (old.get("topic") in c["former"] and old.get("topic") != c["topic"]):
        return
    # 8 = is about to be handled, 32 and 64 = something failed
    ask(f"{url}/configuration/add", "POST", {**({"id": mine["id"]} if mine else {}), "name": "ntfy", "agent": "ntfy", "enabled": True, "aboutScale": (mine or {}).get("aboutScale", 3), "types": (mine or {}).get("types") or [8, 32, 64],
        "options": {**old, "url": box.url("ntfy", "maintainerr"), "topic": c["topic"], **({"token": c["token"]} if c["token"] else {})}})


def maintainerr(box, path, method="GET", data=None):
    got = ask(f"{box.url('maintainerr')}/api/settings{path}", method, data, timeout=40).json()
    if isinstance(got, dict) and got.get("status") == "NOK":
        raise Snag(f"Maintainerr said: {got.get('message')}")
    return got


def link_maintainerr(app, box):
    now = maintainerr(box, "")
    if app in ("jellyfin", "emby", "plex"):  # it works with one media server
        if now.get("media_server_type") not in (None, "", app):
            return False
        if now.get({"plex": "plex_hostname"}.get(app, f"{app}_url")):
            return
        if app == "plex":
            key = key_of("plex", box)
        maintainerr(box, "", "PATCH", {"media_server_type": app})
        with contextlib.suppress(Refused, Snag):
            maintainerr(box, "/telemetry", "POST", {"enabled": False})
        if app == "plex":
            maintainerr(box, "/plex/token", "POST", {"plex_auth_token": key})
            maintainerr(box, "", "PATCH", {"plex_name": box.desk.state["settings"]["name"], "plex_hostname": box.address(app, "maintainerr")[0], "plex_port": box.address(app, "maintainerr")[1], "plex_ssl": 0})
        else:
            people = jelly(box, "/Users") if app == "jellyfin" else emby(box, "/Users")
            person = next(u for u in people if u["Policy"]["IsAdministrator"])
            maintainerr(box, f"/{app}", "POST", {f"{app}_url": box.url(app, "maintainerr"), f"{app}_api_key": key_of(app, box), f"{app}_user_id": person["Id"]})
    elif app == "seerr":
        if not now.get("seerr_url"):
            maintainerr(box, "/seerr", "POST", {"url": box.url(app, "maintainerr"), "api_key": key_of(app, box)})
    elif app == "tautulli":
        if not now.get("tautulli_url") and now.get("media_server_type") == "plex":
            maintainerr(box, "/tautulli", "POST", {"url": box.url(app, "maintainerr"), "api_key": key_of(app, box)})
    elif not maintainerr(box, f"/{app}"):
        maintainerr(box, f"/{app}", "POST", {"serverName": box.name(app), "url": box.url(app, "maintainerr"), "apiKey": key_of(app, box)})


def link_tautulli(box):
    """Tautulli asks for the server in a setup of its own. It reads the answers from this file, which it only does while it starts."""
    path = os.path.join(box.config("tautulli"), "config.ini")
    file = configparser.ConfigParser(interpolation=None, strict=False)
    token, server = key_of("plex", box), plex(box, "/identity")["MediaContainer"]["machineIdentifier"]
    file.read(path, encoding="utf-8")
    if file.get("PMS", "pms_identifier", fallback="") == server and file.get("PMS", "pms_token", fallback="") == token:
        return
    host, port = box.address("plex", "tautulli")
    engine.command(["stop", "oneclickarr-tautulli"], timeout=60)
    file.read(path, encoding="utf-8")
    if not file.has_section("PMS"):
        file.add_section("PMS")
    file["PMS"].update({"pms_ip": host, "pms_port": str(port), "pms_ssl": "0", "pms_is_remote": "0", "pms_token": token, "pms_identifier": server, "pms_url": f"http://{host}:{port}", "pms_url_manual": "1", "pms_name": box.desk.state["settings"]["name"].replace('"', "")})
    file["General"].update({"first_run_complete": "1", "api_enabled": "1"})
    text = io.StringIO()
    file.write(text)
    box.write(path, text.getvalue())
    engine.command(["start", "oneclickarr-tautulli"], timeout=60)


def link_bindery_books(app, box):
    """Hands new e-books to Calibre-Web, which keeps a library of its own."""
    if app == "calibre-web":
        if not next((s["value"] for s in bindery(box, "setting") if s["key"] == "cwa.ingest_path"), ""):
            bindery(box, "setting/cwa.ingest_path", "PUT", {"value": "/data/downloads/book-inbox"})


def ntfy_link(box, topic):
    """The way Scrutiny and Watchtower want to hear about it."""
    host, port = box.address("ntfy")
    token = box.channel["token"]
    return f"ntfy://{':' + token + '@' if token else ''}{host}:{port}/{topic}?scheme={'https' if (box.there('ntfy') or {}).get('safe') else 'http'}"


def link_scrutiny_messages(box):
    path = os.path.join(box.config("scrutiny"), "config", "scrutiny.yaml")
    text = lambda link: f'version: 1\nnotify:\n  urls:\n    - "{link}"\n'  # noqa: E731
    want = text(ntfy_link(box, box.channel["topic"]))
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            now = f.read()
        if now == want or not re.fullmatch(re.escape(text("ntfy://X")).replace("X", rf'[^"\n]*/(?:{"|".join(map(re.escape, box.channel["former"])) or "$."})\?scheme=https?'), now):
            return  # a file with something else in it belongs to the person
    box.write(path, want)
    engine.command(["restart", "oneclickarr-scrutiny"], timeout=60)


# One message for each round in which something happened, and none when there was nothing to do
WATCHTOWER_SAYS = """{{- if .Report -}}{{- with .Report -}}{{- range .Updated -}}{{ .Name }} has a new version{{ "\\n" }}{{- end -}}{{- range .Failed -}}{{ .Name }} could not be updated: {{ .Error }}{{ "\\n" }}{{- end -}}{{- end -}}{{- else -}}{{- range .Entries -}}{{ .Message }}{{ "\\n" }}{{- end -}}{{- end -}}"""


def link_watchtower_messages(box):
    # In a compose file a dollar sign would be special. There is none in here
    box.give("watchtower", "ntfy", {"WATCHTOWER_NOTIFICATIONS": "shoutrrr", "WATCHTOWER_NOTIFICATION_URL": ntfy_link(box, box.channel["topic"]), "WATCHTOWER_NOTIFICATIONS_LEVEL": "warn", "WATCHTOWER_NOTIFICATION_REPORT": "true", "WATCHTOWER_NOTIFICATION_TEMPLATE": WATCHTOWER_SAYS})


def link_diun_messages(box):
    box.give("diun", "ntfy", {"DIUN_NOTIF_NTFY_ENDPOINT": box.url("ntfy", "diun"), "DIUN_NOTIF_NTFY_TOPIC": box.channel["topic"], "DIUN_NOTIF_NTFY_TEMPLATETITLE": "New version: {{ .Entry.Image.Path }}", "DIUN_NOTIF_NTFY_TEMPLATEBODY": "{{ .Entry.Image }} is out. OneClickarr and Docker do not install it by themselves unless you switched that on.",
                              **({"DIUN_NOTIF_NTFY_TOKEN": box.channel["token"]} if box.channel["token"] else {})})


def tautulli(box, cmd, **more):
    got = ask(f"{box.url('tautulli')}/api/v2?{urllib.parse.urlencode({'apikey': key_of('tautulli', box), 'cmd': cmd, **more})}", timeout=40).json()["response"]
    if got["result"] != "success":
        raise Snag(f"Tautulli said: {got.get('message') or 'no'}")
    return got.get("data")


# What Tautulli says something about, and how. Who starts and stops a film would be far too much for a phone
TAUTULLI_SAYS = {
    "on_error": ("Tautulli: a film did not play", "{user} could not play {title} on {player}."),
    "on_newdevice": ("Tautulli: a new device", "{user} watches on a device that was not seen before: {player}."),
    "on_plexpydbcorrupt": ("Tautulli: its database is damaged", "Bring Tautulli back from a backup."),
    "on_tokenexpired": ("Tautulli: signed out of Plex", "Sign in to Plex again in the settings of Tautulli."),
}


def link_tautulli_messages(box):
    """Tautulli can write to ntfy by itself."""
    c, base = box.channel, box.url("ntfy", "tautulli")
    mine = next((n for n in tautulli(box, "get_notifiers") if n["agent_name"] == "ntfy"), None)
    if mine:
        now = tautulli(box, "get_notifier_config", notifier_id=mine["id"])["config"]
        if now.get("topic") == c["topic"] or now.get("topic") and now["topic"] not in c["former"]:
            return  # it is right already, or it belongs to the person
        tautulli(box, "set_notifier_config", notifier_id=mine["id"], ntfy_host=base, ntfy_topic=c["topic"], ntfy_access_token=c["token"])
        return
    number = tautulli(box, "add_notifier_config", agent_id=30)["notifier_id"]
    tautulli(box, "set_notifier_config", notifier_id=number, friendly_name="OneClickarr", ntfy_host=base, ntfy_topic=c["topic"], ntfy_access_token=c["token"], ntfy_priority=3, ntfy_incl_description=0,
             **{k: 1 for k in TAUTULLI_SAYS}, **{f"{k}_subject": v[0] for k, v in TAUTULLI_SAYS.items()}, **{f"{k}_body": v[1] for k, v in TAUTULLI_SAYS.items()})


# Uptime Kuma only talks through a socket of its own kind, so this runs inside its container, which has the program for it.
KUMA = """
const { io } = require("/app/node_modules/socket.io-client");
const want = JSON.parse(process.env.WANT), out = { watched: [], signed: false };
const s = io("http://127.0.0.1:3001", { reconnection: false, transports: ["websocket"] });
const end = (code, text) => { console.log(text); process.exit(code); };
const say = (...a) => new Promise((ok, no) => { const late = setTimeout(() => end(1, `Uptime Kuma did not answer to ${a[0]}`), 15000); s.emit(...a, (r) => { clearTimeout(late); if (r && r.ok === false) no(new Error(r.msg)); else ok(r); }); });
const NEW = { method: "GET", interval: 60, retryInterval: 60, resendInterval: 0, maxretries: 3, timeout: 30, ignoreTls: true, upsideDown: false, packetSize: 56, expiryNotification: false, maxredirects: 10, accepted_statuscodes: ["200-299", "300-399", "400-499"], dns_resolve_type: "A", dns_resolve_server: "1.1.1.1", docker_container: "", docker_host: null, proxyId: null, mqttUsername: "", mqttPassword: "", mqttTopic: "", mqttSuccessMessage: "", authMethod: null, conditions: [], kafkaProducerBrokers: [], kafkaProducerSaslOptions: { mechanism: "None" }, rabbitmqNodes: [] };
const how_to = (a) => (a.door ? { type: "port", url: "https://", hostname: a.door[0], port: a.door[1] } : { type: "http", url: a.url });  // an app without a page is watched at its door
let list = {}, notes = [];
s.on("monitorList", (l) => { list = l; });
s.on("notificationList", (l) => { notes = l; });
s.on("connect_error", (e) => end(1, e.message));
setTimeout(() => end(1, "Uptime Kuma took too long"), 45000);
s.on("connect", async () => {
  try {
    if (await say("needSetup")) await say("setup", want.user, want.password);
    const login = await say("login", { username: want.user, password: want.password }).catch(() => end(3, "password"));
    if (login.tokenRequired) end(3, "password");
    // It keeps the address of an app for an hour, but Docker gives an app a new one after an update: Kuma would then call it down
    const all = (await say("getSettings")).data;
    if (all.nscd !== false) await say("setSettings", { ...all, nscd: false }, "");
    await say("getMonitorList");
    await new Promise((r) => setTimeout(r, 300));
    let note = notes.find((n) => n.name === "ntfy (OneClickarr)");
    const how = { ntfyserverurl: want.ntfy, ntfytopic: want.topic, ntfyAuthenticationMethod: want.token ? "accessToken" : "none", ...(want.token ? { ntfyaccesstoken: want.token } : {}) };
    if (want.ntfy && !note) note = await say("addNotification", { name: "ntfy (OneClickarr)", type: "ntfy", isDefault: true, applyExisting: true, ntfyPriority: 4, ...how }, null);
    else if (want.ntfy) {
      const old = JSON.parse(note.config);
      if (want.former.includes(old.ntfytopic) && old.ntfytopic !== want.topic) await say("addNotification", { ...old, ...how, applyExisting: false }, note.id);
    }
    const mine = Object.values(list).filter((m) => (m.description || "").startsWith("Added by OneClickarr"));
    for (const m of mine) {
      const app = want.apps.find((a) => m.description.endsWith(`(${a.id})`));
      if (!app) { if (want.gone.some((g) => m.description.endsWith(`(${g})`))) await say("deleteMonitor", m.id, false); }
      else if (app.door ? m.type !== "port" || m.hostname !== app.door[0] || m.port !== app.door[1] : m.url !== app.url) await say("editMonitor", { ...m, ...how_to(app) });
    }
    for (const a of want.apps) {
      if (want.known.includes(a.id) || mine.some((m) => m.description.endsWith(`(${a.id})`))) continue;
      await say("add", { ...NEW, ...how_to(a), name: a.name, description: `Added by OneClickarr (${a.id})`, notificationIDList: note ? { [note.id]: true } : {} });
    }
    end(0, "fine");
  } catch (e) { end(1, e.message); }
});
"""


# The same way in, for one thing at a time: a test, a pause, or something more to watch
KUMA_ACT = KUMA[:KUMA.index("    // It keeps the address of an app")] + """
    await say("getMonitorList");
    await new Promise((r) => setTimeout(r, 300));
    const note = notes.find((n) => n.name === "ntfy (OneClickarr)") || notes.find((n) => JSON.parse(n.config).type === "ntfy");
    if (want.act === "test") {
      if (!note) end(1, "it has no notification for ntfy");
      await say("testNotification", JSON.parse(note.config));
    } else if (want.act === "add") {
      await say("add", { ...NEW, ...how_to(want), name: want.name, description: "Added on the Status page of OneClickarr", notificationIDList: note ? { [note.id]: true } : {} });
    } else if (!list[want.id]) end(1, "it does not watch this any more");
    else await say({ pause: "pauseMonitor", resume: "resumeMonitor", remove: "deleteMonitor" }[want.act], want.id, ...(want.act === "remove" ? [false] : []));
    end(0, "fine");
  } catch (e) { end(1, e.message); }
});
"""


def uptime_kuma(box, act, **more):
    """Does one thing in Uptime Kuma."""
    user, password = box.login("uptime-kuma")
    worked, text = box.run("uptime-kuma", ["-e", "WANT"], ["node", "-e", KUMA_ACT], {"WANT": json.dumps({"user": user, "password": password, "act": act, **more})})
    if not worked:
        raise Stranger("Uptime Kuma has another password than OneClickarr knows. Type it in the settings of the app.") if text.strip().endswith("password") else Snag(f"Uptime Kuma said: {text[-200:]}")


def kuma_wants(box):
    """Everything Uptime Kuma should know."""
    own, state = box.own("uptime-kuma"), box.desk.state["apps"]
    door = lambda a: list(box.address(a, "uptime-kuma")) if "tcp" in box.desk.apps[a].get("port_kinds", []) and box.desk.apps[a].get("no_page") else None
    apps = [{"id": a, "name": box.name(a), "url": box.url(a) + (box.desk.apps[a].get("answers") or "/"), "door": door(a)} for a in state if a != "uptime-kuma" and state[a].get("port") and not state[a].get("off")]
    return {**dict(zip(("user", "password"), box.login("uptime-kuma"))), "ntfy": box.url("ntfy", "uptime-kuma") if "ntfy" in state and box.channel else None, **(box.channel or {}), "apps": apps, "known": [a for a in own.get("watched", []) if a in state], "gone": [a for a in box.desk.apps if a not in state]}


def set_up_uptime_kuma(box):
    """Makes the account and lets it watch every app that has a page. Runs again whenever apps come or go."""
    url, own = box.url("uptime-kuma"), box.own("uptime-kuma")
    if ask(f"{url}/api/entry-page").json().get("type") == "setup-database":
        ask(f"{url}/setup-database", "POST", {"dbConfig": {"type": "sqlite"}})
        raise Snag("Uptime Kuma is still making its database.")  # it starts again now, and the next try goes on from here
    want = kuma_wants(box)
    worked, text = box.run("uptime-kuma", ["-e", "WANT"], ["node", "-e", KUMA], {"WANT": json.dumps(want)})
    if not worked:
        raise Stranger("Uptime Kuma was set up before with another password, so OneClickarr can't add your apps to it.") if text.strip().endswith("password") else Snag(f"Uptime Kuma said: {text[-200:]}")
    own["watched"] = [a["id"] for a in want["apps"]]  # one that the person deletes there does not come back


def link_unbound(box):
    if box.desk.care("dns")["on"]:  # encrypted DNS was chosen. Unbound waits until that is switched off
        own = box.own("adguard")
        if own.get("before_dns"):
            host, port = box.address("unbound", "adguard")
            own.setdefault("before_unbound", own["before_dns"])
            own["before_dns"] = {"upstream_dns": [f"{host}:{port}"], "bootstrap_dns": ["127.0.0.11:53", "9.9.9.9"], "fallback_dns": ["tls://9.9.9.9"]}
        return
    now = adguard(box, "dns_info").json()
    host, port = box.address("unbound", "adguard")
    if f"{host}:{port}" not in now["upstream_dns"]:
        box.own("adguard").setdefault("before_unbound", {k: now[k] for k in ("upstream_dns", "bootstrap_dns", "fallback_dns")})
        # 127.0.0.11 is Docker's own address book, which knows where Unbound is. Quad9 only answers when Unbound does not.
        adguard(box, "dns_config", {"upstream_dns": [f"{host}:{port}"], "bootstrap_dns": ["127.0.0.11:53", "9.9.9.9"], "fallback_dns": ["tls://9.9.9.9"]})


def unlink(app, box):
    """Takes away what must not stay behind when an app is removed."""
    for other, own in list(box.desk.state["apps"].items()):
        if other != app and own.get("env", {}).pop(app, None):
            box.restart(other)
    before = app == "unbound" and "adguard" in box.desk.state["apps"] and box.own("adguard").pop("before_unbound", None)
    if before and box.desk.care("dns")["on"]:
        box.own("adguard")["before_dns"] = before
    elif before:
        adguard(box, "dns_config", before)


def traces(app):
    """What other apps know about an app, and how to take it out there: [(other app, how)]. For apps that are deleted for good."""
    def drop(other, what, fits):
        def how(box):
            host, port = box.address(app, other)
            at = f"//{host}:{port}"  # only what points at the app itself, never something the person added
            for item in arr(other, box, what):
                now = {f["name"]: f.get("value") for f in item["fields"]}
                if fits(item, now, at) or (str(now.get("host")), str(now.get("port"))) == (host, str(port)) and item["implementation"] == {**SERVARR, **TELLS}.get(app):
                    arr(other, box, f"{what}/{item['id']}", "DELETE")
        return other, how

    def never(*_):
        return False

    def out_of_bindery(box):
        what, kind = ("prowlarr", None) if app == "prowlarr" else ("downloadclient", app)
        for item in bindery(box, what) or []:
            if kind is None or item["type"] == kind:
                bindery(box, f"{what}/{item['id']}", "DELETE")

    def out_of_seerr(box):
        for item in seerr(box, f"settings/{app}"):
            if (item["hostname"], item["port"]) == box.address(app, "seerr"):
                seerr(box, f"settings/{app}/{item['id']}", "DELETE")

    def out_of_bazarr(box):
        ask(f"{box.url('bazarr')}/api/system/settings", "POST", headers={"X-API-KEY": key_of("bazarr", box)}, timeout=60, form=[(f"settings-general-use_{app}", "false")])

    def out_of_maintainerr(box):
        if app in ("seerr", "tautulli", "jellyfin", "emby"):
            maintainerr(box, f"/{app}", "DELETE")
        else:
            for item in maintainerr(box, f"/{app}") or []:
                maintainerr(box, f"/{app}/{item['id']}", "DELETE")

    def out_of_moonfin(box):
        if any(p["Id"].replace("-", "") == MOONBASE and p["Status"] == "Active" for p in jelly(box, "/Plugins")):
            now = jelly(box, f"/Plugins/{MOONBASE}/Configuration")
            if now.get("SeerrUrl") == box.url("seerr", "jellyfin"):
                everyone = now.get("DefaultUserSettings") or {}
                jelly(box, f"/Plugins/{MOONBASE}/Configuration", "POST", {**now, "SeerrEnabled": False, "SeerrUrl": "", "DefaultUserSettings": {**everyone, "seerrEnabled": False}})

    out = []
    if app in DOWN:
        out += [drop(a, "downloadclient", never) for a in ARR] + [("bindery", out_of_bindery)]
    elif app in SORTS:
        out.append(drop("prowlarr", "applications", lambda item, now, at: at in str(now.get("baseUrl"))))
        if app != "lidarr":
            out += [("seerr", out_of_seerr), ("bazarr", out_of_bazarr), ("maintainerr", out_of_maintainerr)]
    elif app == "prowlarr":
        out += [drop(a, "indexer", lambda item, now, at: at in str(now.get("baseUrl"))) for a in SORTS] + [("bindery", out_of_bindery)]
    elif app == "flaresolverr":
        out.append(drop("prowlarr", "indexerproxy", lambda item, now, at: at in str(now.get("host"))))
    elif app in ("jellyfin", "emby", "plex", "navidrome"):
        out += [drop(a, "notification", never) for a in SORTS]
        if app in ("jellyfin", "emby"):
            out.append(("maintainerr", out_of_maintainerr))
    elif app == "ntfy":
        out += [drop(a, "notification", lambda item, now, at: at in str(now.get("serverUrl"))) for a in ARR]
    elif app == "tautulli":
        out.append(("maintainerr", out_of_maintainerr))
    elif app == "calibre-web":
        out.append(("bindery", lambda box: bindery(box, "setting/cwa.ingest_path", "PUT", {"value": ""})))
    elif app == "seerr":
        out += [("jellyfin", out_of_moonfin), ("maintainerr", out_of_maintainerr)]
    return out


def link_bindery_download(tool, box):
    host, port = box.address(tool, "bindery")
    same_folder(box, "bindery", tool, downloads_of(tool, box))
    for old in bindery(box, "downloadclient"):
        if old["type"] == tool:
            if box.there("bindery") or (old["host"], old["port"]) == (host, port):
                return
            bindery(box, f"downloadclient/{old['id']}", "DELETE")
    login = way_in(tool, box)
    bindery(box, "downloadclient", "POST", {"name": box.name(tool), "type": tool, "host": host, "port": port, "category": "books", "enabled": True, **login})


def link_bindery_search(box):
    if not bindery(box, "prowlarr"):
        bindery(box, "prowlarr", "POST", {"name": "Prowlarr", "url": box.url("prowlarr", "bindery"), "apiKey": key_of("prowlarr", box), "enabled": True, "syncOnStartup": True})
    bindery(box, f"prowlarr/{bindery(box, 'prowlarr')[0]['id']}/sync", "POST")


def own_category(box, kind):
    """A SABnzbd from before may not know the category an app of OneClickarr uses. It gets one more, and what is there stays as it is."""
    if kind.lower() not in {str(c).lower() for c in sab(box, mode="get_cats")["categories"]}:
        sab(box, mode="set_config", section="categories", keyword=kind, name=kind, dir=kind)


def link_download(app, tool, box):
    """Tells Sonarr, Radarr or Lidarr to use qBittorrent or SABnzbd."""
    kind, field, _, _ = SORTS[app]
    what = SERVARR[tool]
    host, port = box.address(tool, app)
    values = {"host": host, "port": port, field: kind, **over_there(box, tool)}
    values.update(way_in(tool, box))
    known = arr(app, box, "downloadclient")
    if box.there(app) and any(old["implementation"] == what for old in known):
        return  # the person set one up
    same_folder(box, app, tool, downloads_of(tool, box))
    for old in known:
        if old["implementation"] == what:
            now = {f["name"]: f.get("value") for f in old["fields"]}
            if (now.get("host"), now.get("port")) != (host, port):
                arr(app, box, f"downloadclient/{old['id']}", "PUT", fields(old, values))
            return
    if tool == "sabnzbd" and box.there(tool):
        own_category(box, kind)
    new = next(s for s in arr(app, box, "downloadclient/schema") if s["implementation"] == what)
    new.update(enable=True, name=box.name(tool), priority=1)
    arr(app, box, "downloadclient", "POST", fields(new, values))


def link_search(app, box):
    """Hands every site in Prowlarr to Sonarr, Radarr or Lidarr."""
    name = box.name(app)
    if any(a["implementation"] == name for a in arr("prowlarr", box, "applications")):
        return
    new = next(s for s in arr("prowlarr", box, "applications/schema") if s["implementation"] == name)
    new.update(name=name, syncLevel="fullSync")
    arr("prowlarr", box, "applications", "POST", fields(new, {"prowlarrUrl": box.url("prowlarr", app), "baseUrl": box.url(app, "prowlarr"), "apiKey": key_of(app, box)}))


def link_flaresolverr(box):
    if any(p["implementation"] == "FlareSolverr" for p in arr("prowlarr", box, "indexerproxy")):
        return
    tag = next((t for t in arr("prowlarr", box, "tag") if t["label"] == "flaresolverr"), None) or arr("prowlarr", box, "tag", "POST", {"label": "flaresolverr"})
    new = next(s for s in arr("prowlarr", box, "indexerproxy/schema") if s["implementation"] == "FlareSolverr")
    new.update(name="FlareSolverr", tags=[tag["id"]])
    try:
        arr("prowlarr", box, "indexerproxy?forceSave=true", "POST", fields(new, {"host": f"{box.url('flaresolverr', 'prowlarr')}/", "requestTimeout": 60}), timeout=90)
    except Refused as e:
        if "InternalServerError" in e.text:  # it answers, but could not open the page Prowlarr tries it with
            raise Later("FlareSolverr could not open a test page on the internet. As soon as it can, Prowlarr starts using it by itself.") from None
        raise


NEW_FILES = ("onDownload", "onUpgrade", "onRename", "onSeriesDelete", "onEpisodeFileDelete", "onMovieDelete", "onMovieFileDelete", "onReleaseImport", "onAlbumDelete", "onArtistDelete", "onTrackRetag")
TELLS = {"jellyfin": "MediaBrowser", "emby": "MediaBrowser", "plex": "PlexServer", "navidrome": "Subsonic", "ntfy": "Ntfy"}


def tell(app, other, box, values, events):
    """Lets Sonarr, Radarr, Lidarr or Prowlarr tell another app when something happened."""
    host, port = box.address(other, app)
    known = arr(app, box, "notification")
    for old in known:
        now = {f["name"]: f.get("value") for f in old["fields"]}
        if other == "ntfy" and old["implementation"] == "Ntfy" and now.get("topics") and set(now["topics"]) <= set(box.channel["former"]) and now["topics"] != values["topics"] and now.get("serverUrl") == box.url(other, app):
            arr(app, box, f"notification/{old['id']}?forceSave=true", "PUT", fields(old, values), timeout=60)  # OneClickarr made this one, and the topic is another one now
            return
        if old["implementation"] == TELLS[other] and (box.there(app) or now.get("host") == host or now.get("serverUrl") == box.url(other, app)):
            return
    new = next(s for s in arr(app, box, "notification/schema") if s["implementation"] == TELLS[other])
    new.update(name=box.name(other), **{k: True for k in events if k in new})
    arr(app, box, "notification?forceSave=true", "POST", fields(new, {"host": host, "port": port, **over_there(box, other), **values}), timeout=60)


def link_library(app, player, box):
    """New files show up in Jellyfin, Emby, Plex or Navidrome right away instead of after its next look."""
    same_folder(box, app, player, SORTS[app][2] if not box.there(app) else media_of(app, box))
    key = {"navidrome": lambda: dict(zip(("username", "password"), box.login("navidrome"))), "plex": lambda: {"authToken": key_of("plex", box)}}.get(player, lambda: {"apiKey": key_of(player, box)})()
    tell(app, player, box, {**key, "updateLibrary": True, "notify": False}, NEW_FILES)


def link_messages(app, box):
    """A message on the phone when something new has arrived or when something is wrong."""
    tell(app, "ntfy", box, {"serverUrl": box.url("ntfy", app), "topics": [box.channel["topic"]], "priority": 3, **({"accessToken": box.channel["token"]} if box.channel["token"] else {})}, ("onDownload", "onReleaseImport", "onHealthIssue", "onManualInteractionRequired"))


def link_prowlarr_download(tool, box):
    """For files that are picked by hand on Prowlarr's own search page."""
    what = SERVARR[tool]
    host, port = box.address(tool, "prowlarr")
    values = {"host": host, "port": port, "category": "*" if tool == "sabnzbd" else "", **over_there(box, tool), **way_in(tool, box)}
    for old in arr("prowlarr", box, "downloadclient"):
        if old["implementation"] == what:
            now = {f["name"]: f.get("value") for f in old["fields"]}
            if not box.there("prowlarr") and (now.get("host"), now.get("port")) != (host, port):
                arr("prowlarr", box, f"downloadclient/{old['id']}?forceSave=true", "PUT", fields(old, values), timeout=60)
            return
    new = next(s for s in arr("prowlarr", box, "downloadclient/schema") if s["implementation"] == what)
    new.update(enable=True, name=box.name(tool), priority=1)
    arr("prowlarr", box, "downloadclient?forceSave=true", "POST", fields(new, values), timeout=60)


def link_bazarr(app, box):
    host, port = box.address(app, "bazarr")
    if box.there("bazarr") and ask(f"{box.url('bazarr')}/api/system/settings", headers={"X-API-KEY": key_of("bazarr", box)}).json()["general"].get(f"use_{app}"):
        return
    same_folder(box, "bazarr", app, media_of(app, box))
    ask(f"{box.url('bazarr')}/api/system/settings", "POST", headers={"X-API-KEY": key_of("bazarr", box)}, timeout=60, form=[
        (f"settings-general-use_{app}", "true"), (f"settings-{app}-ip", host), (f"settings-{app}-port", port), (f"settings-{app}-base_url", box.base(app) or "/"), (f"settings-{app}-ssl", str(bool((box.there(app) or {}).get("safe"))).lower()), (f"settings-{app}-apikey", key_of(app, box))])


def seerr(box, path, method="GET", data=None):
    return ask(f"{box.url('seerr')}/api/v1/{path}", method, data, headers={"X-Api-Key": key_of("seerr", box)}, timeout=40).json()


def link_seerr_player(player, box):
    """Seerr belongs to one media server. The first one that is there gets it."""
    url = f"{box.url('seerr')}/api/v1"
    now = ask(f"{url}/settings/public").json()
    if now["initialized"]:
        return now.get("mediaServerType") in (None, {"plex": 1, "jellyfin": 2, "emby": 3}[player])
    host, port = box.address(player, "seerr")
    if player == "plex":
        ask(f"{url}/auth/plex", "POST", {"authToken": key_of("plex", box)}, timeout=60)
        seerr(box, "settings/plex", "POST", {"ip": host, "port": port, "useSsl": False})
        kind = "plex"
    else:
        login = {**dict(zip(("username", "password"), box.login(player))), "email": box.email}
        if (box.there(player) or {}).get("safe"):
            raise Snag(f"Connect Seerr to {box.name(player)} yourself: open Seerr and follow its first page.")
        try:
            ask(f"{url}/auth/jellyfin", "POST", {**login, "hostname": host, "port": port, "useSsl": False, "urlBase": box.base(player), "serverType": {"jellyfin": 2, "emby": 3}[player]}, timeout=40)
        except Refused as e:
            if "already configured" not in e.text:
                raise
            ask(f"{url}/auth/jellyfin", "POST", login, timeout=40)  # it knows the server from an earlier try
        kind = "jellyfin"  # Seerr uses the same word for Emby
    try:
        libraries = seerr(box, f"settings/{kind}/library/sync", "POST") or []
    except Refused as e:
        if "NO_LIBRARIES" not in e.text:
            raise
        raise Later(f"{box.name(player)} has no libraries yet. Add your movies or shows there first.") from e
    for library in libraries:
        seerr(box, f"settings/{kind}/library/{library['id']}", "PUT", {"enabled": True})
    seerr(box, "settings/initialize", "POST")


def link_seerr_messages(box):
    if not ask(f"{box.url('seerr')}/api/v1/settings/public").json()["initialized"]:
        raise Later("Seerr waits for its first sign-in.")
    now, c = seerr(box, "settings/notifications/ntfy"), box.channel
    old = (now.get("options") or {}).get("topic")
    if not now.get("enabled") or old in c["former"] and old != c["topic"]:
        # 2 = somebody asks for something, 8 = it has arrived, 16 = it failed
        seerr(box, "settings/notifications/ntfy", "POST", {**now, "enabled": True, "types": 2 | 8 | 16, "options": {**(now.get("options") or {}), "url": box.url("ntfy", "seerr"), "topic": c["topic"], **({"authMethodToken": True, "token": c["token"]} if c["token"] else {})}})


def sign_in_tailscale(box):
    """Asks Tailscale for a sign-in page and waits for the person in the background, for as long as it takes.

    The image's own start script gives up after a minute, so the app starts without it. An auth key, if there is one, is tried first.
    """
    up = "tailscale up --accept-dns=false $TS_EXTRA_ARGS"  # the network settings of this computer stay as they are
    worked, text = box.run("tailscale", [], ["tailscale", "debug", "prefs"], None)  # when signing in again, it wants to hear what it already offers
    routes = []
    with contextlib.suppress(ValueError):
        routes = [r for r in (json.loads(text).get("AdvertiseRoutes") or [] if worked else []) if re.fullmatch(r"[0-9a-f.:]+/\d+", r)]
    if any(r.endswith("/0") for r in routes):
        up += " --advertise-exit-node"
    if any(not r.endswith("/0") for r in routes):
        up += f" --advertise-routes={','.join(r for r in routes if not r.endswith('/0'))}"
    box.run("tailscale", ["-d"], ["sh", "-c", f'[ -n "$TS_AUTHKEY" ] && {up} --auth-key="$TS_AUTHKEY" --timeout=40s || {up}'], None)


def set_up_tailscale(box):
    worked, text = box.run("tailscale", [], ["tailscale", "status", "--json", "--peers=false"], None)
    if worked and json.loads(text).get("BackendState") == "NeedsLogin" and not json.loads(text).get("AuthURL"):
        sign_in_tailscale(box)


def tailnet_names(box):
    """The names this server has: in Tailscale, and the easy address of the app."""
    return [*box.desk.state.get("tailnet_names", []), *(n for n in [*box.desk.state.get("names", {}).get("told", {}), *box.desk.state.get("locks", {}).get("mine", {})] if n.split(".")[0] in ("nextcloud", "sabnzbd"))]


def occ_of(box):
    """Nextcloud's own program: (flags for docker exec, how it is called). Its images keep it in different places."""
    there = box.there("nextcloud")
    if not there:
        return ["-u", "www-data"], ["php", "occ"]
    if "occ" not in there:
        for flags, words in ((["-u", "www-data"], ["php", "occ"]), ([], ["occ"]), (["-u", "abc"], ["php", "/app/www/public/occ"])):
            worked, text = box.run("nextcloud", flags, [*words, "status", "--output=json"], {})
            if worked and '"installed":true' in text:
                there["occ"] = [flags, words]
                break
        else:
            raise Snag("OneClickarr can't use the settings program of this Nextcloud.")
    return there["occ"]


def next_words(box, *words, text=None, timeout=60, env=None):
    """Asks Nextcloud's own program. It says no while an update runs, which then takes a moment."""
    flags, occ = occ_of(box)
    for n in range(4):
        worked, said = engine.command(["exec", *(["-i"] if text else []), *[x for k in env or {} for x in ("-e", k)], *flags, box.desk.container("nextcloud"), *occ, "--no-ansi", *words], timeout=timeout, env=env, text=text)
        if worked or not re.search(r"maintenance mode|require upgrade|needs? (an )?upgrade", said, re.I) or n == 3:
            break
        time.sleep(6)
    if not worked:
        raise Snag(f"Nextcloud said: {next((x.strip() for x in reversed(said.splitlines()) if x.strip()), 'nothing')[:240]}")
    return said


def country(zone):
    """'America/New_York' -> 'US'. For phone numbers that are typed without a country."""
    try:
        with open("/usr/share/zoneinfo/zone.tab", encoding="utf-8") as f:
            return next(line.split("\t")[0] for line in f if line.rstrip("\n").split("\t")[2:3] == [zone])
    except (OSError, StopIteration):
        return None


def set_up_nextcloud(box):
    """What its own check list of a new Nextcloud asks for, and that it notices files which others put into its folder."""
    s = box.desk.state["settings"]
    try:
        away = datetime.datetime.now(zoneinfo.ZoneInfo(s["timezone"])).utcoffset().total_seconds() / 3600
    except (KeyError, ValueError, OSError):
        away = 0
    set_ = {"maintenance_window_start": int(2 - away) % 24, "filesystem_check_changes": 1}  # its heavy work begins at two at night
    if country(s["timezone"]):
        set_["default_phone_region"] = country(s["timezone"])
    now = json.loads("{" + next_words(box, "config:list", "system", "--output=json").split("{", 1)[1])["system"]
    set_ = {k: v for k, v in set_.items() if k == "filesystem_check_changes" and now.get(k) != v or k not in now}  # what the person set stays
    if set_:
        next_words(box, "config:import", text=json.dumps({"system": set_}))
    next_words(box, "background:cron")  # its own container does the work every 5 minutes
    if box.has_email:
        next_words(box, "user:setting", box.user, "settings", "email", box.email)
    next_words(box, "db:add-missing-indices", timeout=900)
    if not box.own("nextcloud").get("tidied"):
        next_words(box, "maintenance:repair", "--include-expensive", timeout=900)
        box.own("nextcloud")["tidied"] = True
    next_key(box)
    link_nextcloud_tailscale(box)


def next_key(box, new=False):
    """(name, key) to ask Nextcloud with. A key of its own, so it goes on working when the password is changed there."""
    own = box.own("nextcloud")
    if box.there("nextcloud"):
        return box.login("nextcloud")
    if new or not own.get("key"):
        for one in json.loads("[" + next_words(box, "user:auth-tokens:list", box.user, "--output=json").split("[", 1)[1]) if new else []:
            if one.get("name") == "OneClickarr":
                next_words(box, "user:auth-tokens:delete", box.user, str(one["id"]))
        found = re.findall(r"^[A-Za-z0-9]{40,}$", next_words(box, "user:auth-tokens:add", box.user, "--name", "OneClickarr", "--password-from-env", env={"NC_PASS": box.password}), re.M)
        if not found:
            raise Snag("Nextcloud gave OneClickarr no key.")
        with box.desk.lock:
            own["key"] = found[-1]
            box.desk.save()
    return box.user, own["key"]


def next_names(box):
    """Every name and address Nextcloud may be opened with. It refuses all others."""
    names = tailnet_names(box)
    if not box.there("nextcloud"):
        try:
            with open(os.path.join(os.environ.get("HOST_ROOT", "/host"), "etc/hostname"), encoding="utf-8") as f:
                called = f.read().strip().lower()
        except OSError:
            called = ""
        names += [box.desk.state["settings"]["host"], *box.desk.home_addresses(), *([called, f"{called.split('.')[0]}.local"] if re.fullmatch(r"[a-z0-9][a-z0-9.-]*", called) else [])]
    return list(dict.fromkeys(names))


def link_nextcloud_tailscale(box):
    """Nextcloud only answers to names it knows: Tailscale's, the easy ones, and the addresses at home, which a router can change."""
    text = next_words(box, "config:system:get", "trusted_domains", "--output=json")
    known = json.loads(text.splitlines()[-1]) if text else []
    known = known if isinstance(known, list) else list(known.values())
    names = next_names(box)
    more = [n for n in names if n not in known]
    if more:
        next_words(box, "config:import", text=json.dumps({"system": {"trusted_domains": known + more}}))
    box.own("nextcloud")["told"] = names


def link_sabnzbd_tailscale(box):
    known = sab(box, mode="get_config", section="misc", keyword="host_whitelist")["config"]["misc"]["host_whitelist"]
    new = known + [n for n in tailnet_names(box) if n not in known]
    if new != known:
        sab(box, mode="set_config", section="misc", keyword="host_whitelist", value=",".join(new))


MOONBASE = "8c5d0e914f2a4b6d9e3f1a7c8d9e0f2b"


def set_up_moonfin(box):
    """Moonfin's plugin in Jellyfin: turns on the shared settings and connects Seerr, when both are there."""
    there = [p for p in jelly(box, "/Plugins") if p["Id"].replace("-", "") == MOONBASE and p["Status"] != "Deleted"]
    if not there:
        return
    if all(p["Status"] != "Active" for p in there):
        raise Snag(f"Jellyfin can't use Moonfin's plugin right now (it says {there[0]['Status']}). Updating Jellyfin often helps.")
    now = jelly(box, f"/Plugins/{MOONBASE}/Configuration")
    with_seerr = "seerr" in box.desk.state["apps"] and ask(f"{box.url('seerr')}/api/v1/settings/public").json()["initialized"]
    new = {**now, **({} if box.there("jellyfin") and now.get("SeerrUrl") else {"EnableSettingsSync": True})}
    if with_seerr and not now.get("SeerrUrl"):
        everyone = now.get("DefaultUserSettings") or {}
        new.update(SeerrEnabled=True, SeerrUrl=box.url("seerr", "jellyfin"), DefaultUserSettings={**everyone, "seerrEnabled": True})
    if new != now:
        jelly(box, f"/Plugins/{MOONBASE}/Configuration", "POST", new)
    if with_seerr and new.get("SeerrEnabled"):
        # Moonfin reads the calendar of Sonarr and Radarr through the one who runs Seerr, so that person is signed in here
        signed = jelly_sign_in(box)
        if not ask(f"{box.url('jellyfin')}/Moonfin/Seerr/Status", headers=signed).json().get("authenticated"):
            ask(f"{box.url('jellyfin')}/Moonfin/Seerr/Login", "POST", {**dict(zip(("Username", "Password"), box.login("jellyfin"))), "AuthType": "jellyfin"}, headers=signed, timeout=40)


def link_seerr(app, box):
    if not ask(f"{box.url('seerr')}/api/v1/settings/public").json()["initialized"]:
        raise Later("Seerr waits for its first sign-in.")
    there = seerr(box, f"settings/{app}")
    if there and box.there("seerr"):
        return
    want = box.own(app).get("options", {}).get("quality") or "HD-1080p"
    apart = anime_of(box) if app == "sonarr" and box.desk.care("anime")["on"] else None
    for one in there if apart else ():  # requests for anime go to its own folder. What somebody picked there stays
        if one["isDefault"] and not one["is4k"] and not one.get("activeAnimeDirectory"):
            one.update(activeAnimeDirectory=apart, activeAnimeProfileId=one["activeProfileId"], activeAnimeProfileName=one["activeProfileName"], animeSeriesType="anime")
            seerr(box, f"settings/{app}/{one['id']}", "PUT", {k: v for k, v in one.items() if k != "id"})
    if there and box.own(app).get("quality", "HD-1080p") == want:
        return
    profiles = arr(app, box, "qualityprofile")
    good = next((p for p in profiles if p["name"] == want), profiles[0])
    box.own(app)["quality"] = want
    if there:  # the person picked another quality
        for one in there:
            if one["isDefault"] and not one["is4k"]:
                seerr(box, f"settings/{app}/{one['id']}", "PUT", {**{k: v for k, v in one.items() if k != "id"}, "activeProfileId": good["id"], "activeProfileName": good["name"]})
        return
    host, port = box.address(app, "seerr")
    body = {"name": box.name(app), "hostname": host, "port": port, "apiKey": key_of(app, box), "useSsl": bool((box.there(app) or {}).get("safe")), "baseUrl": box.base(app), "activeProfileId": good["id"], "activeProfileName": good["name"],
            "activeDirectory": media_of(app, box), "is4k": False, "isDefault": True, "syncEnabled": True, "preventSearch": False}
    body.update({"minimumAvailability": "released"} if app == "radarr" else {"enableSeasonFolders": True})
    if apart:
        body.update(activeAnimeDirectory=apart, activeAnimeProfileId=good["id"], activeAnimeProfileName=good["name"], animeSeriesType="anime")
    seerr(box, f"settings/{app}", "POST", body)


def set_up_komga(box):
    url = box.url("komga")
    if not ask(f"{url}/api/v1/claim").json()["isClaimed"]:
        ask(f"{url}/api/v1/claim", "POST", headers={"X-Komga-Email": box.mail("komga"), "X-Komga-Password": box.password})
    signed = {"Authorization": basic(*box.login("komga"))["Authorization"]}
    try:
        known = {library["root"] for library in ask(f"{url}/api/v1/libraries", headers=signed).json()}
    except Refused as e:
        raise Snag("Komga was set up before with another password.") from e
    if "/data/media/comics" not in known:
        ask(f"{url}/api/v1/libraries", "POST", {
            "name": "Comics", "root": "/data/media/comics", "importComicInfoBook": True, "importComicInfoSeries": True, "importComicInfoCollection": True, "importComicInfoReadList": True, "importComicInfoSeriesAppendVolume": True,
            "importEpubBook": True, "importEpubSeries": True, "importMylarSeries": True, "importLocalArtwork": True, "importBarcodeIsbn": False, "scanForceModifiedTime": False, "scanInterval": "HOURLY", "scanOnStartup": False, "scanCbx": True,
            "scanPdf": True, "scanEpub": True, "scanDirectoryExclusions": [], "repairExtensions": False, "convertToCbz": False, "emptyTrashAfterScan": False, "seriesCover": "FIRST", "hashFiles": True, "hashPages": False, "hashKoreader": False, "analyzeDimensions": True}, headers=signed)


def set_up_portainer(box):
    try:
        # Portainer prints a word in its log that proves the first account is made by the owner
        word = re.findall(r"setup_token=(\w+)", box.log("portainer"))
        ask(f"{box.url('portainer')}/api/users/admin/init", "POST", {"Username": box.user, "Password": box.password}, headers={"X-Setup-Token": word[-1]} if word else {})
    except Refused as e:
        if e.status != 409:  # 409 = there is an account already
            raise


ALONE = {"emby": set_up_emby, "plex": set_up_plex, "romm": set_up_romm, "uptime-kuma": set_up_uptime_kuma, "nextcloud": set_up_nextcloud, "tailscale": set_up_tailscale, "jellystat": set_up_jellystat, "lingarr": set_up_lingarr, "adguard": set_up_adguard, "calibre-web": set_up_calibre_web, "bindery": set_up_bindery, "komga": set_up_komga, "portainer": set_up_portainer, "jellyfin": set_up_jellyfin, "navidrome": set_up_navidrome, "audiobookshelf": set_up_audiobookshelf, "kavita": set_up_kavita, "sabnzbd": set_up_sabnzbd,
         "qbittorrent": set_up_qbittorrent, "bazarr": set_up_bazarr, "immich": set_up_immich, **{a: (lambda box, a=a: set_up_arr(a, box)) for a in ARR}}


# ---- Outgoing e-mail. m: the settings of the person, or None to switch it off ----

def mail_nextcloud(box, m):
    host = m and f"{m['address'].split('@')[1]}"
    values = {"mail_smtpmode": "smtp", "mail_smtphost": m["host"], "mail_smtpport": str(m["port"]), "mail_smtpsecure": "ssl" if m["security"] == "ssl" else "", "mail_smtpauth": "true" if m["password"] else "false", "mail_smtpname": m["user"],
              "mail_smtppassword": m["password"], "mail_from_address": m["address"].split("@")[0], "mail_domain": host} if m else dict.fromkeys(("mail_smtphost", "mail_smtpport", "mail_smtpsecure", "mail_smtpauth", "mail_smtpname", "mail_smtppassword", "mail_from_address", "mail_domain"))
    for key, value in values.items():  # through the environment, so the password is not in the list of running programs
        what = 'exec php occ config:system:delete "$K"' if value is None else 'exec php occ config:system:set "$K" --value="$V" --type="$T"'
        worked, text = box.run("nextcloud", ["-u", "www-data", "-e", "K", "-e", "V", "-e", "T"], ["sh", "-c", what], {"K": key, "V": value or "", "T": "boolean" if key == "mail_smtpauth" else "string"})
        if not worked:
            raise Snag(f"Nextcloud did not take the mail settings: {text[-160:]}")


def mail_vaultwarden(box, m):
    box.give("vaultwarden", "mail", {"SMTP_HOST": m["host"], "SMTP_PORT": str(m["port"]), "SMTP_FROM": m["address"], "SMTP_FROM_NAME": "Vaultwarden", "SMTP_SECURITY": {"ssl": "force_tls", "starttls": "starttls", "none": "off"}[m["security"]],
                                     **({"SMTP_USERNAME": m["user"], "SMTP_PASSWORD": m["password"]} if m["password"] else {})} if m else {})


def mail_seerr(box, m):
    if not ask(f"{box.url('seerr')}/api/v1/settings/public").json()["initialized"]:
        raise Later("Seerr waits for its first sign-in.")
    now = seerr(box, "settings/notifications/email")
    if m:
        now["options"].update(emailFrom=m["address"], smtpHost=m["host"], smtpPort=m["port"], secure=m["security"] == "ssl", requireTls=m["security"] == "starttls", ignoreTls=m["security"] == "none", authUser=m["user"] if m["password"] else "", authPass=m["password"], senderName=box.desk.state["settings"]["name"])
    seerr(box, "settings/notifications/email", "POST", {**now, "enabled": bool(m)})


def mail_kavita(box, m):
    url = box.url("kavita")
    signed = {"Authorization": f"Bearer {ask(f'{url}/api/Account/login', 'POST', dict(zip(('username', 'password'), box.login('kavita')))).json()['token']}"}
    now = ask(f"{url}/api/Settings", headers=signed).json()
    now["smtpConfig"] = {**now["smtpConfig"], "senderAddress": m["address"] if m else "", "senderDisplayName": "Kavita" if m else "", "userName": m["user"] if m else "", "password": m["password"] if m else "", "host": m["host"] if m else "", "port": m["port"] if m else 0, "enableSsl": bool(m) and m["security"] != "none"}
    now["hostName"] = now.get("hostName") or f"http://{box.host}:{box.own('kavita')['port']}"  # its messages have links in them
    ask(f"{url}/api/Settings", "POST", now, headers=signed)


def mail_audiobookshelf(box, m):
    url = box.url("audiobookshelf")
    user = ask(f"{url}/login", "POST", dict(zip(("username", "password"), box.login("audiobookshelf")))).json()["user"]
    ask(f"{url}/api/emails/settings", "PATCH", {"host": m["host"] if m else None, "port": m["port"] if m else 465, "secure": not m or m["security"] == "ssl", "user": m["user"] if m and m["password"] else None, "pass": m["password"] or None if m else None, "fromAddress": m["address"] if m else None, "testAddress": m["address"] if m else None},
        headers={"Authorization": f"Bearer {user.get('accessToken') or user['token']}"})


def mail_immich(box, m):
    signed = {"x-api-key": key_of("immich", box)}
    now = immich(box, "system-config", signed=signed)
    smtp = now["notifications"]["smtp"]
    smtp["enabled"] = bool(m)
    if m:
        smtp.update({"from": f"Immich <{m['address']}>", "replyTo": m["address"]})
        smtp["transport"].update(host=m["host"], port=m["port"], username=m["user"] if m["password"] else "", password=m["password"], **({"secure": m["security"] == "ssl"} if "secure" in smtp["transport"] else {}))
    immich(box, "system-config", "PUT", now, signed)


BOOK_MAIL = """
import json, os, sqlite3
from cryptography.fernet import Fernet
m = json.loads(os.environ["MAIL"])
with open("/config/.key", "rb") as f:
    secret = Fernet(f.read()).encrypt(m["password"].encode())
db = sqlite3.connect("/config/app.db", timeout=20)
db.execute("update settings set mail_server_type = 0, mail_server = ?, mail_port = ?, mail_use_ssl = ?, mail_login = ?, mail_password_e = ?, mail_from = ?", (m["host"], m["port"], {"none": 0, "starttls": 1, "ssl": 2}[m["security"]], m["user"], secret, m["address"]))
db.commit()
"""


def mail_calibre_web(box, m):
    m = m or {"host": "mail.example.org", "port": 25, "security": "none", "user": "mail@example.com", "password": "", "address": "automailer <mail@example.com>"}  # what it starts with
    worked, text = box.run("calibre-web", ["-e", "MAIL"], ["python3", "-c", BOOK_MAIL], {"MAIL": json.dumps(m)})
    if not worked:
        raise Snag(f"Calibre-Web did not take the mail settings: {text[-160:]}")
    box.again("calibre-web")


MAIL = {"nextcloud": mail_nextcloud, "vaultwarden": mail_vaultwarden, "seerr": mail_seerr, "kavita": mail_kavita, "audiobookshelf": mail_audiobookshelf, "immich": mail_immich, "calibre-web": mail_calibre_web}


def pairs():
    """Every link OneClickarr can make: (app that is changed, app it learns about, how). how gives False when the app is linked to another one instead."""
    out = [(a, t, lambda box, a=a, t=t: link_download(a, t, box)) for a in SORTS for t in DOWN]
    out += [("bindery", t, lambda box, t=t: link_bindery_download(t, box)) for t in DOWN]
    out += [("unpackerr", a, lambda box, a=a: link_unpackerr(a, box)) for a in SORTS]
    out += [("lingarr", a, lambda box, a=a: link_lingarr(a, box)) for a in ("sonarr", "radarr")]
    out += [("komf", a, lambda box, a=a: link_komf(a, box)) for a in ("komga", "kavita")]
    out += [("maintainerr", a, lambda box, a=a: link_maintainerr(a, box)) for a in ("jellyfin", "emby", "plex", "sonarr", "radarr", "seerr", "tautulli")]
    out += [("jellystat", p, lambda box, p=p: link_jellystat(p, box)) for p in ("jellyfin", "emby")]
    out += [("bindery", "prowlarr", link_bindery_search), ("adguard", "unbound", link_unbound)]
    out += [("prowlarr", a, lambda box, a=a: link_search(a, box)) for a in SORTS]
    out.append(("prowlarr", "flaresolverr", link_flaresolverr))
    out += [("prowlarr", t, lambda box, t=t: link_prowlarr_download(t, box)) for t in DOWN]
    out += [(a, p, lambda box, a=a, p=p: link_library(a, p, box)) for a in SORTS for p in ("jellyfin", "emby", "plex")]
    out += [("lidarr", "navidrome", lambda box: link_library("lidarr", "navidrome", box)), ("tautulli", "plex", link_tautulli), ("bindery", "calibre-web", lambda box: link_bindery_books("calibre-web", box))]
    out += [("bazarr", a, lambda box, a=a: link_bazarr(a, box)) for a in ("sonarr", "radarr")]
    out.append(("bazarr", "jellyfin", link_bazarr_player))
    out += [("seerr", p, lambda box, p=p: link_seerr_player(p, box)) for p in ("jellyfin", "emby", "plex")]
    out += [("seerr", a, lambda box, a=a: link_seerr(a, box)) for a in ("sonarr", "radarr")]
    out.append(("jellyfin", "seerr", set_up_moonfin))
    out += [(a, "ntfy", lambda box, a=a: link_messages(a, box)) for a in ARR]
    out += [("seerr", "ntfy", link_seerr_messages), ("scrutiny", "ntfy", link_scrutiny_messages), ("maintainerr", "ntfy", link_maintainerr_messages), ("watchtower", "ntfy", link_watchtower_messages), ("diun", "ntfy", link_diun_messages), ("tautulli", "ntfy", link_tautulli_messages)]
    out.append(("immich-kiosk", "immich", link_kiosk))
    out += [("nextcloud", "tailscale", link_nextcloud_tailscale), ("sabnzbd", "tailscale", link_sabnzbd_tailscale)]
    return out + MORE


def try_arr(app, box):
    mine = next((n for n in arr(app, box, "notification") if n["implementation"] == "Ntfy"), None)
    if not mine:
        raise Snag("It has no connection to ntfy.")
    arr(app, box, "notification/test", "POST", mine, timeout=60)


def try_seerr(box):
    now = seerr(box, "settings/notifications/ntfy")
    ask(f"{box.url('seerr')}/api/v1/settings/notifications/ntfy/test", "POST", now, headers={"X-Api-Key": key_of("seerr", box)}, timeout=40)


def try_tautulli(box):
    mine = next(n for n in tautulli(box, "get_notifiers") if n["agent_name"] == "ntfy")
    tautulli(box, "notify", notifier_id=mine["id"], subject="Tautulli: this is a test", body="Messages from Tautulli arrive here.")


def try_diun(box):
    worked, text = box.run("diun", [], ["diun", "notif", "test"], {})
    if not worked:
        raise Snag(f"Diun said: {text[-200:]}")


# How each app sends a test to ntfy. Watchtower and Maintainerr can't without having something to say
TRIES = {**{a: lambda box, a=a: try_arr(a, box) for a in ARR}, "seerr": try_seerr, "tautulli": try_tautulli, "diun": try_diun, "uptime-kuma": lambda box: uptime_kuma(box, "test"),
         "scrutiny": lambda box: ask(f"{box.url('scrutiny')}/api/health/notify", "POST", timeout=60)}


def why(a, b):
    """What a link is for, in a word that fits from both sides (texts in catalog/features.json)."""
    if b in DOWN:
        return "downloads"
    if b in ("ntfy", "tailscale", "prowlarr", "unbound", "calibre-web", "authelia"):
        return {"ntfy": "messages", "tailscale": "far", "prowlarr": "search", "unbound": "names", "calibre-web": "books", "authelia": "login"}[b]
    if (a, b) == ("jellyfin", "seerr"):
        return "requests"
    first = {"unpackerr": "unpack", "lingarr": "translate", "komf": "comics", "maintainerr": "clean", "jellystat": "numbers", "tautulli": "numbers", "bazarr": "subtitles", "seerr": "requests", "immich-kiosk": "photos"}
    return first.get(a) or WHY.get(a) or ("blocks" if b == "flaresolverr" else "search" if a == "prowlarr" else "library")


def plain(error):
    """The useful sentence in an app's own error answer."""
    text = getattr(error, "text", "") or str(error)
    try:
        got = json.loads(text)
        got = got[0] if isinstance(got, list) and got else got
        for key in ("errorMessage", "message", "error", "title", "detail"):
            if isinstance(got, dict) and isinstance(got.get(key), str):
                return got[key]
    except ValueError:
        pass
    if re.match(r"\s*<(!doctype|html|\?xml)", text, re.I):  # a whole page. Its title says it
        title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
        text = html.unescape(title[1] if title and title[1].strip() else re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", text, flags=re.I | re.S))
    if "Traceback (most recent call last)" in text:  # only the end of it says something
        text = next((x for x in reversed(text.splitlines()) if x.strip()), "")
    return " ".join(text.split())


def attempt(work, box, tries=4):
    """Runs one step. Apps are often still busy right after they start, so it tries a few times."""
    end = time.time() + 240
    left = tries
    while True:
        left -= 1
        try:
            return work(box)
        except Snag as e:
            if not left or isinstance(e, Later) and not isinstance(e, Soon):
                raise
            if isinstance(e, Stranger):
                left = min(left, 1)
        except (Refused, KeyError, StopIteration, ValueError, TypeError, IndexError) as e:
            if getattr(e, "status", None) == 503 and time.time() < end:  # it says itself that it is still starting
                left += 1
            elif not left:
                raise Silent(plain(e)[:240]) if getattr(e, "status", None) == 0 else Snag(f"The app said: {plain(e)[:240]}") from e
        time.sleep(4)


# ---- Numbers for the status page, and what is still to do ----

kept = {}  # {question: (until, answer)}


def rarely(question, find, least=30, most=900, empty=True):
    """An answer that is needed often and seldom changes. The longer it took, the longer it is kept, so that an app with a
    library of thousands of films spends less than half a percent of its time on it. empty: also keep one that says nothing."""
    until, answer = kept.get(question, (0, None))
    if time.time() >= until:
        began = time.time()
        answer = find()
        if answer or empty:
            kept[question] = (time.time() + max(least, min(most, 200 * (time.time() - began))), answer)
    return answer


def sessions(app, box):
    """Who is signed in to Jellyfin or Emby now, and what they watch."""
    return rarely(("sessions", app), lambda: jelly(box, "/Sessions?activeWithinSeconds=300") if app == "jellyfin" else emby(box, "/Sessions"), 2, 2)


def playing(app, box):
    """How many people watch or listen to something in Jellyfin, Emby or Plex now."""
    if app == "plex":
        got = ask(f"{box.url(app)}/status/sessions", headers={"X-Plex-Token": key_of(app, box), "Accept": "application/json"})
        return got.json()["MediaContainer"]["size"]
    return sum(1 for s in sessions(app, box) if s.get("NowPlayingItem"))


def facts(app, box):
    """A few live numbers of one app, and things the person still has to do there."""
    show, todo = [], []
    if app in SORTS:
        show = [("Titles", rarely((app, "titles"), lambda: len(arr(app, box, {"sonarr": "series", "radarr": "movie", "lidarr": "artist"}[app])))), ("Downloading", arr(app, box, "queue?pageSize=1")["totalRecords"]), ("Missing", rarely((app, "missing"), lambda: arr(app, box, "wanted/missing?pageSize=1&monitored=true")["totalRecords"]))]
        if not rarely((app, "clients"), lambda: len(arr(app, box, "downloadclient")), 300, empty=False):
            here = [box.name(d) for d in DOWN if d in box.desk.state["apps"]]
            todo.append(f"Is not connected to a download app yet. Add {' or '.join([', '.join(here[:-1])] * bool(here[1:]) + here[-1:])} there under Settings, Download Clients." if here else "Has no download app yet. Install qBittorrent or SABnzbd.")
    elif app == "prowlarr":
        sites = rarely("sites", lambda: [s["enable"] for s in arr(app, box, "indexer")], 60, empty=False)
        show = [("Sites", len(sites)), ("Switched on", sum(sites))]
        if not sites:
            todo.append("Has no sites to search yet. Add your first one.")
    elif app == "jellyfin":
        count = rarely((app, "count"), lambda: jelly(box, "/Items/Counts"))
        show = [("Movies", count["MovieCount"]), ("Episodes", count["EpisodeCount"]), ("Playing", playing(app, box))]
    elif app == "sabnzbd":
        queue = sab_queue(box)
        show = [("In line", int(queue["noofslots_total"])), ("Speed", f"{float(queue['kbpersec']) / 1024:.1f} MB/s"), ("Left", queue["timeleft"] if queue["noofslots_total"] else "0:00:00")]
        if not rarely("sab servers", lambda: len(sab(box, mode="get_config", section="servers")["config"].get("servers") or []), 300, empty=False):
            todo.append("Has no Usenet provider yet. Add yours.")
    elif app in ("transmission", "nzbget"):
        show, todo = loaders.facts(app, box)
    elif app == "qbittorrent":
        items, info = torrents(box)
        show = [("Torrents", len(items)), ("Download", f"{info['dl_info_speed'] / 1048576:.1f} MB/s"), ("Upload", f"{info['up_info_speed'] / 1048576:.1f} MB/s")]
    elif app == "bazarr":
        head = {"X-API-KEY": key_of(app, box)}
        badges = rarely("subtitles", lambda: ask(f"{box.url(app)}/api/badges", headers=head).json())
        show = [("Shows missing", badges.get("episodes", 0)), ("Movies missing", badges.get("movies", 0))]
        own = {"embeddedsubtitles", "tvsubtitles"}
        if not rarely("subtitle sites", lambda: set(ask(f"{box.url(app)}/api/system/settings", headers=head).json()["general"].get("enabled_providers") or []) - own, 300, empty=False):
            todo.append("Finds subtitles for shows only. For movies too, make a free OpenSubtitles account and type it in the settings here.")
    elif app == "seerr":
        if ask(f"{box.url(app)}/api/v1/settings/public").json()["initialized"]:
            count = seerr(box, "request/count")
            show = [("Requests", count["total"]), ("To approve", count["pending"])]
        else:
            todo.append("Waits for its first sign-in.")
    elif app == "plex":
        if 'claimed="0"' in ask(f"{box.url(app)}/identity", headers={"Accept": "text/xml"}).body:
            todo.append("Is not linked to your Plex account yet.")
    elif app == "emby":
        count = rarely((app, "count"), lambda: emby(box, "/Items/Counts"))
        show = [("Movies", count["MovieCount"]), ("Episodes", count["EpisodeCount"]), ("Playing", playing(app, box))]
    return [{"label": a, "value": str(b)} for a, b in show], todo


from . import loaders  # noqa: E402  needs what is above
