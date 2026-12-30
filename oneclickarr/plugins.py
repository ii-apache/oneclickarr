"""Plugins that live inside an app: looks which ones are there, adds them and takes them away.

Each app has its own way. The list of plugins is in catalog/<app>/plugins.json. Larger additions that run
as a container of their own are normal apps in the catalog, marked with "addon_to".
"""
import io
import json
import os
import re
import shutil
import tempfile
import time
import urllib.request
import zipfile

from . import connect
from .connect import Snag

SOURCES = ("https://github.com/",)


def download(url, limit=60_000_000):
    """Fetches a plugin from its maker's own release page."""
    if not url.startswith(SOURCES):
        raise Snag("This plugin does not come from a known place.")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "OneClickarr"}), timeout=60) as got:
            data = got.read(limit + 1)
    except OSError as e:
        raise Snag(f"The download did not work ({e}). Check this server's internet connection and try again.") from e
    if len(data) > limit:
        raise Snag("The download is larger than expected, so it was thrown away.")
    return data


def plain_id(text):
    return re.sub(r"[^0-9a-f]", "", text.lower())


class Way:
    """What every way has in common."""
    restart = False

    @staticmethod
    def extra(box, known):
        """Plugins the person added without OneClickarr: [{id, name, version}]"""
        return []

    @staticmethod
    def extra_out(box, plugin):
        raise Snag("Take this one out in the app itself.")


# ---- Jellyfin: its own catalogue, through its own installer ----

class Jellyfin(Way):
    restart = True

    @staticmethod
    def there(box, known):
        have = {plain_id(p["Id"]): p for p in connect.jelly(box, "/Plugins") if p.get("Status") != "Deleted"}
        return {p["id"] for p in known if plain_id(p["guid"]) in have}

    @staticmethod
    def add(box, plugin):
        if plugin.get("repository"):
            repositories = connect.jelly(box, "/Repositories")
            if not any(r["Url"] == plugin["repository"] for r in repositories):
                connect.jelly(box, "/Repositories", "POST", [*repositories, {"Name": plugin["name"], "Url": plugin["repository"], "Enabled": True}])
        found = None
        for _ in range(5):  # Jellyfin fetches its catalogue again after a change
            found = next((p for p in connect.jelly(box, "/Packages") if plain_id(p["guid"]) == plain_id(plugin["guid"])), None)
            if found:
                break
            time.sleep(3)
        if not found:
            raise Snag("Jellyfin can't find this plugin for its version. Check this server's internet connection, or try again after a Jellyfin update.")
        connect.jelly(box, f"/Packages/Installed/{urllib.request.quote(found['name'])}?assemblyGuid={plain_id(plugin['guid'])}", "POST", timeout=900)
        for _ in range(60):
            if Jellyfin.there(box, [plugin]):
                return
            time.sleep(1)
        raise Snag("Jellyfin did not finish installing it. Its log says why.")

    @staticmethod
    def extra(box, known):
        ours = {plain_id(p["guid"]) for p in known}
        return [{"id": plain_id(p["Id"]), "name": p["Name"], "version": p["Version"], "by": p.get("Status") if p.get("Status") not in ("Active", "Restart") else ""} for p in connect.jelly(box, "/Plugins") if p.get("CanUninstall") and p.get("Status") not in ("Deleted", "Superceded", "Superseded") and plain_id(p["Id"]) not in ours]

    @staticmethod
    def extra_out(box, plugin):
        Jellyfin.remove(box, {"guid": plugin["id"]})

    @staticmethod
    def after(box, plugin):
        """Once Jellyfin runs again: what the plugin still needs."""
        if plugin["id"] == "moonfin":
            connect.attempt(connect.set_up_moonfin, box)

    @staticmethod
    def remove(box, plugin):
        for p in connect.jelly(box, "/Plugins"):
            if plain_id(p["Id"]) == plain_id(plugin["guid"]):
                connect.jelly(box, f"/Plugins/{p['Id']}/{p['Version']}", "DELETE")


# ---- Nextcloud: its own app store ----

class Nextcloud(Way):
    restart = False

    @staticmethod
    def occ(box, *words):
        flags, occ = connect.occ_of(box)
        worked, text = box.run("nextcloud", flags, [*occ, "--no-ansi", *words], {}, timeout=300)
        if not worked:
            raise Snag(f"Nextcloud said: {text.splitlines()[-1][:240] if text else 'nothing'}")
        return text

    @staticmethod
    def apps(box):
        text = Nextcloud.occ(box, "app:list", "--output=json")
        return json.loads(text[text.index("{"):])

    @staticmethod
    def there(box, known):
        on = Nextcloud.apps(box)["enabled"]
        return {p["id"] for p in known if p["id"] in on}

    @staticmethod
    def add(box, plugin):
        if plugin["id"] in Nextcloud.apps(box)["enabled"]:
            return
        Nextcloud.occ(box, "app:enable" if plugin["id"] in Nextcloud.apps(box)["disabled"] else "app:install", plugin["id"])

    @staticmethod
    def remove(box, plugin):
        Nextcloud.occ(box, "app:disable", plugin["id"])  # keeps what the person wrote in it

    @staticmethod
    def extra(box, known):
        text = Nextcloud.occ(box, "app:list", "--shipped=false", "--enabled", "--output=json")
        ours = {p["id"] for p in known}
        return [{"id": i, "name": i.replace("_", " ").capitalize(), "version": v if isinstance(v, str) else ""} for i, v in (json.loads(text[text.index("{"):]).get("enabled") or {}).items() if i not in ours]

    extra_out = remove


# ---- AdGuard Home: blocklists from AdGuard's own registry ----

class AdGuard(Way):
    restart = False

    @staticmethod
    def there(box, known):
        have = {f["url"] for f in connect.adguard(box, "filtering/status").json()["filters"] or [] if f["enabled"]}
        return {p["id"] for p in known if p["url"] in have}

    @staticmethod
    def add(box, plugin):
        if any(f["url"] == plugin["url"] for f in connect.adguard(box, "filtering/status").json()["filters"] or []):
            connect.adguard(box, "filtering/set_url", {"url": plugin["url"], "whitelist": False, "data": {"name": plugin["name"], "url": plugin["url"], "enabled": True}})
        else:
            connect.adguard(box, "filtering/add_url", {"name": plugin["name"], "url": plugin["url"], "whitelist": False})

    @staticmethod
    def remove(box, plugin):
        connect.adguard(box, "filtering/remove_url", {"url": plugin["url"], "whitelist": False})

    @staticmethod
    def extra(box, known):
        ours = {p["url"] for p in known}
        return [{"id": str(f["id"]), "name": f["name"], "version": "", "url": f["url"]} for f in connect.adguard(box, "filtering/status").json()["filters"] or [] if f["enabled"] and f["url"] not in ours]

    extra_out = remove


# ---- qBittorrent: another look for its page ----

class QBittorrent(Way):
    restart = False

    @staticmethod
    def there(box, known):
        return {p["id"] for p in known if os.path.isfile(box.file("qbittorrent", f"{p['folder']}/public/index.html"))}

    @staticmethod
    def extra(box, known):
        """Another page that the person switched on, wherever it came from."""
        if not box.there("qbittorrent"):
            return []
        now = connect.qbit(box)("app/preferences").json()
        path = now.get("alternative_webui_path", "").rstrip("/")
        if not now.get("alternative_webui_enabled") or path in {f"/config/{p['folder']}" for p in known if p["id"] in QBittorrent.there(box, known)}:
            return []
        return [{"id": "page", "name": next((p["name"] for p in known if p["folder"] in path.lower()), path.rsplit("/", 1)[-1] or "Another page"), "version": ""}]

    @staticmethod
    def extra_out(box, plugin):
        connect.qbit(box)("app/setPreferences", {"json": json.dumps({"alternative_webui_enabled": False})})

    @staticmethod
    def add(box, plugin):
        before = box.there("qbittorrent")
        base = tempfile.mkdtemp() if before else box.config("qbittorrent")
        with zipfile.ZipFile(io.BytesIO(download(plugin["url"]))) as pack:
            names = [n for n in pack.namelist() if not n.endswith("/")]
            if not names or any(not n.startswith(plugin["folder"] + "/") or ".." in n.split("/") for n in names) or sum(i.file_size for i in pack.infolist()) > 200_000_000:
                raise Snag("The download does not look like this plugin, so it was thrown away.")
            shutil.rmtree(f"{base}/{plugin['folder']}", ignore_errors=True)
            pack.extractall(base, names)
        if before:
            box.put("qbittorrent", "/config/", f"{base}/{plugin['folder']}")
            shutil.rmtree(base, ignore_errors=True)
        else:
            box.hand_over(f"{base}/{plugin['folder']}")
        connect.qbit(box)("app/setPreferences", {"json": json.dumps({"alternative_webui_enabled": True, "alternative_webui_path": f"/config/{plugin['folder']}"})})

    @staticmethod
    def remove(box, plugin):
        connect.qbit(box)("app/setPreferences", {"json": json.dumps({"alternative_webui_enabled": False})})
        if box.there("qbittorrent"):
            box.run("qbittorrent", ["-u", "0"], ["rm", "-rf", f"/config/{plugin['folder']}"], {})
        else:
            shutil.rmtree(f"{box.config('qbittorrent')}/{plugin['folder']}", ignore_errors=True)


# ---- Navidrome: one file per plugin ----

class Navidrome(Way):
    restart = False  # it starts again by itself, because its environment changes

    @staticmethod
    def command(box, *words):
        worked, text = box.run("navidrome", [], ["/app/navidrome", "--nobanner", "plugin", *words], {})
        if not worked:
            told = re.findall(r'error="([^"]+)"', text)
            raise Snag(f"Navidrome said: {(told or text.splitlines() or ['nothing'])[-1][:240]}")

    @staticmethod
    def file(box, plugin):
        return box.file("navidrome", f"plugins/{plugin['id']}.ndp")

    @staticmethod
    def there(box, known):
        return {p["id"] for p in known if os.path.isfile(Navidrome.file(box, p))}

    @staticmethod
    def extra(box, known):
        folder, ours = box.file("navidrome", "plugins"), {p["id"] for p in known}
        return [{"id": f[:-4], "name": f[:-4].replace("-", " ").capitalize(), "version": ""} for f in sorted(os.listdir(folder) if os.path.isdir(folder) else []) if f.endswith(".ndp") and f[:-4] not in ours]

    @staticmethod
    def extra_out(box, plugin):
        Navidrome.command(box, "disable", plugin["id"])

    @staticmethod
    def from_before(box):
        if box.there("navidrome"):
            raise Snag("Navidrome reads its plugin settings only from the place where you made it. Its own guide says how: navidrome.org/docs/usage/plugins")

    @staticmethod
    def add(box, plugin):
        Navidrome.from_before(box)
        data = download(plugin["url"])
        if not zipfile.is_zipfile(io.BytesIO(data)):
            raise Snag("The download does not look like a plugin, so it was thrown away.")
        box.write(Navidrome.file(box, plugin), data)
        try:
            Navidrome.command(box, "rescan")
            if plugin.get("allow"):
                Navidrome.command(box, "edit", plugin["id"], *plugin["allow"])
            Navidrome.command(box, "enable", plugin["id"])
        except Snag:
            os.unlink(Navidrome.file(box, plugin))
            raise
        box.give("navidrome", f"plugin-{plugin['id']}", plugin["env"])

    @staticmethod
    def remove(box, plugin):
        Navidrome.from_before(box)
        Navidrome.command(box, "disable", plugin["id"])
        os.unlink(Navidrome.file(box, plugin))
        box.own("navidrome").get("env", {}).pop(f"plugin-{plugin['id']}", None)
        box.restart("navidrome")


WAYS = {"jellyfin": Jellyfin, "nextcloud": Nextcloud, "adguard": AdGuard, "qbittorrent": QBittorrent, "navidrome": Navidrome}
