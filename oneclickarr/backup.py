"""Backups: copies of settings, photos, files and media on a USB disk, a NAS or with an online provider.

The work is done by restic, a free and well-known backup program. Only what changed travels, and everything is
locked with the recovery key before it leaves this computer.
"""
import base64
import contextlib
import datetime
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
import urllib.error
import urllib.request
import zoneinfo

from . import catalog, connect, drives, engine
from .bring import BIG
from .drives import No
from .outsiders import SAFE, only
from .storage import program

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
HOST = os.environ.get("HOST_ROOT", "/host")
IMAGE = "restic/restic:latest"
CACHE = f"{HOME}/backups/restic"
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
WORKER = "oneclickarr-backup"
OWN_FOLDER = "OneClickarr backup"
KEEP = ["--keep-daily", "7", "--keep-weekly", "4", "--keep-monthly", "6"]
OWN = ("photos", "cloud")  # what only this server has. Its apps keep a list of every file, so both are saved together
LIVE = {"adguard", "unbound", "tailscale", "vpn", "proxy", "flaresolverr", "watchtower", "portainer"}  # others in the house need these at night too
SKIP = [f"/b/settings/*/{n}" for n in ("cache", "Cache", "log", "logs", "transcode", "transcodes", "transcoding-temp", "MediaCover")] + [f"/b/settings/*/config/{n}" for n in ("cache", "log", "logs", "transcodes")] + [f"/b/settings/plex/config/Library/Application Support/Plex Media Server/{n}" for n in ("Cache", "Logs", "Crash Reports")] + [f"/b/others/app-*/*/{n}" for n in ("cache", "Cache", "log", "logs", "transcodes", "MediaCover")] + [f"/b/others/app-plex/*/Library/Application Support/Plex Media Server/{n}" for n in ("Cache", "Logs", "Crash Reports")] + ["/b/settings/immich/models", "/b/files/**/.oneclickarr-trash"]
zoneinfo.reset_tzpath([f"{HOST}/usr/share/zoneinfo", "/usr/share/zoneinfo"])


def new_key():
    return "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(6))


def tidy_key(text):
    plain = re.sub(r"[^A-Z0-9]", "", str(text).upper())
    return "-".join(plain[i:i + 4] for i in range(0, len(plain), 4))


def explain(text, place):
    """What restic said, in words that help."""
    low = text.lower()
    if "no space left" in low or "disk quota" in low or "quota exceeded" in low or "storage cap" in low:
        return "There is no room left for the backup. Make room there, save less, or use a larger place."
    if place["kind"] == "s3":
        if any(w in low for w in ("signaturedoesnotmatch", "signature we calculated", "invalidaccesskeyid", "access key", "accessdenied", "access denied", "unauthorized", "forbidden")):
            return "The provider did not accept these keys, or they are not allowed to write in this bucket."
        if "bucket" in low and ("not exist" in low or "nosuchbucket" in low):
            return "There is no bucket with this name. Make it on the page of your provider first."
    if place["kind"] == "sftp" and ("permission denied" in low or "too many authentication" in low):
        return "The server did not accept this user and password."
    if "host key verification failed" in low or "identification has changed" in low:
        return "This server is not the one it was the last time. If it was set up anew, disconnect this backup and connect it again."
    if any(w in low for w in ("no such host", "could not resolve", "server misbehaving", "name does not resolve")):
        return "There is no server with this address. Check it for typing mistakes."
    if any(w in low for w in ("timed out", "timeout", "no route", "refused", "unreachable", "connection reset", "unable to start the sftp session")):
        return "It does not answer. Check the address, and whether this computer is online."
    if place["kind"] == "disk" and "mount" in low and any(w in low for w in ("no such device", "special device", "no such file")):
        return f"{place['name']} is not plugged in."
    if "repository does not exist" in low or "unable to open config file" in low:
        return f"The backup is not in {place['name']} any more. Is the right disk connected, and is the folder still there?"
    if "already mounted" in low or "device or resource busy" in low:
        return f"The desktop of this computer has {place['name']} open. Close it there (Unmount, without unplugging it) and try again."
    if "read-only file system" in low or "permission denied" in low:
        return "OneClickarr can't write there. Is it protected against writing?"
    if text.startswith(engine.SLOW):
        return "It does not answer in time. Check the address, and whether this computer is online."
    lines = [x for x in text.splitlines() if x.strip()]
    said = lines[-1] if lines else "nothing"
    with contextlib.suppress(ValueError, AttributeError):
        said = json.loads(said).get("message", said)
    return f"The backup program said: {said[-240:]}"


def b2(user, key):
    """Asks Backblaze where the buckets of this key are. Makes one when there is none."""
    def call(url, headers, data=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data and json.dumps(data).encode(), headers), timeout=20) as answer:
                return json.loads(answer.read())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise No("Backblaze did not accept these two. Copy the keyID and the applicationKey again. The applicationKey is shown only once, so make a new one if you no longer have it.") from None
            raise No(f"Backblaze refused: {e.read().decode(errors='replace')[:200]}") from None
        except (OSError, ValueError):
            raise No("Backblaze does not answer. Is this computer online?") from None
    home = os.environ.get("ONECLICKARR_B2", "https://api.backblazeb2.com")
    got = call(f"{home}/b2api/v3/b2_authorize_account", {"Authorization": "Basic " + base64.b64encode(f"{user}:{key}".encode()).decode()})
    if user == got["accountId"]:
        raise No("This is the master key, which can do everything in your account. Make a key of its own for OneClickarr with Add a New Application Key.")
    api = got["apiInfo"]["storageApi"]
    bucket = api.get("bucketName")
    if not bucket:
        head = {"Authorization": got["authorizationToken"], "Content-Type": "application/json"}
        have = [b["bucketName"] for b in call(f"{api['apiUrl']}/b2api/v3/b2_list_buckets", head, {"accountId": got["accountId"]})["buckets"]]
        bucket = next((b for b in have if b.startswith("oneclickarr-")), None)
        if not bucket:
            bucket = f"oneclickarr-{secrets.token_hex(6)}"
            call(f"{api['apiUrl']}/b2api/v3/b2_create_bucket", head, {"accountId": got["accountId"], "bucketName": bucket, "bucketType": "allPrivate"})
    return {"endpoint": api["s3ApiUrl"], "bucket": bucket}


def read_only(flags):
    return [flags[0], f"{flags[1]}:ro" if flags[0] == "-v" else f"{flags[1]},readonly"]


def moment(back, zone, now=None):
    """The last time this backup should have been made: today at 4:00, or last Sunday when it is a weekly one."""
    try:
        zone = zoneinfo.ZoneInfo(zone)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, OSError):
        zone = datetime.UTC
    now = datetime.datetime.fromtimestamp(now or time.time(), zone)
    at = now.replace(hour=back["hour"], minute=0, second=0, microsecond=0)
    if back["every"] == "week":
        at -= datetime.timedelta(days=(at.weekday() + 1) % 7)
        return (at if at <= now else at - datetime.timedelta(days=7)).timestamp()
    return (at if at <= now else at - datetime.timedelta(days=1)).timestamp()


class Backup:
    """The part of the helper that makes backups and puts them back."""

    def begin_backups(self):
        self.saving, self.plugged, self.halt, self.sizes, self.began = None, {}, False, {}, time.time()
        engine.command(["rm", "-f", WORKER])
        if "waiting" in self.state:  # the power went away while everything was being brought back: the person can begin again
            self.start_over(self.state.get("drives", {}))
        self.wake_up()

    def wake_up(self):
        """Starts what was stopped for a backup. Also after a power cut in the middle of one."""
        asleep = self.state.get("asleep")
        if not asleep:
            return
        worked, text = engine.command(["start", *asleep], timeout=300)
        if not worked:  # one that is gone must not keep the others down
            for c in asleep:
                engine.command(["start", c], timeout=120)
            log.info("Starting the apps after a backup: %s", text[-300:])
        with self.lock:
            self.state.pop("asleep", None)
            self.save()

    # ---- Talking to restic ----

    def reach(self, place):
        """How the backup program gets there: (docker flags, secrets, options, repository)"""
        kind = place["kind"]
        if kind == "disk":
            volume = self.make_volume("backup", drives.options(place, 0, 0))
            return ["--network", "none", "--mount", f"type=volume,src={volume},dst=/to,volume-nocopy"], {}, ["--no-cache"], "/to/OneClickarr backup"
        if kind == "folder":
            if place.get("mount") and place["mount"] not in self.mounts():
                raise No(f"{place['name']} is not plugged in.")
            self.make_place(place["path"], None)
            return ["--network", "none", *self.mount(place["path"], at="/to")], {}, ["--no-cache"], "/to"
        if kind == "s3":
            return [], {"AWS_ACCESS_KEY_ID": place["user"], "AWS_SECRET_ACCESS_KEY": place["password"]}, [], f"s3:{place['endpoint']}/{place['bucket']}/oneclickarr"
        with open(f"{CACHE}/askpass", "w", encoding="ascii") as f:
            f.write('#!/bin/sh\nprintf "%s\\n" "$SFTP_PASSWORD"\n')
        os.chmod(f"{CACHE}/askpass", 0o700)
        ssh = f"ssh -p {place['port']} -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=/cache/hosts -o NumberOfPasswordPrompts=1 -o ConnectTimeout=15 -o ServerAliveInterval=60 -o ServerAliveCountMax=5 {place['user']}@{place['host']} -s sftp"
        return ["-e", "SSH_ASKPASS=/cache/askpass", "-e", "SSH_ASKPASS_REQUIRE=force"], {"SFTP_PASSWORD": place["password"]}, ["-o", f"sftp.command={ssh}"], f"sftp:{place['user']}@{place['host']}:{place['folder']}"

    @staticmethod
    def mounts():
        with open(f"{HOST}/proc/1/mountinfo", encoding="utf-8", errors="replace") as f:
            return {line.split()[4].replace("\\040", " ") for line in f}

    def restic(self, place, args, flags=(), key=None, each=None, name=None, timeout=300):
        """Runs the backup program once. Returns (worked, what it said)."""
        os.makedirs(CACHE, mode=0o700, exist_ok=True)
        if not engine.image_id(IMAGE):
            engine.pull(IMAGE, lambda _: None)
        way, env, more, there = self.reach(place)
        env = {**env, "RESTIC_PASSWORD": key or self.state["backup_key"]}
        full = ["run", "--rm", *(["--name", name] if name else []), "--hostname", "oneclickarr", "--label", "oneclickarr.app=backup/backup", "--cpu-shares", "256", "-v", f"{CACHE}:/cache", "-e", "RESTIC_CACHE_DIR=/cache/data", "-e", "RESTIC_PROGRESS_FPS=1",
                *(x for n in env for x in ("-e", n)), *way, *flags, IMAGE, "--json", "--retry-lock", "2m", *more, "-r", there, *args]
        if each:
            return engine.follow(full, each, env=env)
        full[2:2] = [] if name else ["--name", (name := f"{WORKER}-{secrets.token_hex(4)}")]
        worked, text = engine.command(full, timeout=timeout, env=env)
        if not worked and text.startswith(engine.SLOW):  # it goes on trying for a quarter of an hour, also with a wrong password
            engine.command(["rm", "-f", name], timeout=60)
        return worked, text

    def open_place(self, place, key):
        """"new", "ready" when a backup is there that this key opens, or "locked"."""
        worked, text = self.restic(place, ["cat", "config"], key=key, timeout=25 if place["kind"] in ("s3", "sftp") else 60)
        if worked:
            return "ready"
        code = re.search(r'"exit_error","code":(\d+)', text)
        if code and code[1] == "12":
            return "locked"
        if code and code[1] == "10":
            return "new"
        raise No(explain(text, place))

    def result(self, text):
        """The JSON lines of an answer."""
        out = []
        for line in text.splitlines():
            with contextlib.suppress(ValueError):
                out.append(json.loads(line))
        return out

    # ---- What the page asks ----

    def op_backup(self, ask_):
        what = ask_.get("what")
        work = getattr(self, f"backup_{what}", None) if isinstance(what, str) and re.fullmatch(r"[a-z]+", what) else None
        if not work:
            raise No("Unknown request.")
        return work(ask_)

    def op_backup_key(self, _):
        """Only after the password was checked, see page.py."""
        return {"key": self.state.get("backup_key", "")}

    def the_backup(self, ask_):
        back = self.state.get("backups", {}).get(str(ask_.get("id")))
        if not back:
            raise No("This backup is not connected any more.")
        return back

    def backup_find(self, _):
        """Disks that can take a backup, those from USB first."""
        taken = {b["place"].get("uuid") for b in self.state.get("backups", {}).values()}
        return {"disks": sorted((d for d in self.spare_disks() if d["uuid"] not in taken), key=lambda d: not d["usb"])}

    def read_place(self, ask_):
        """The answers of the person about where the backup goes."""
        kind, text = ask_.get("kind"), lambda k, most=300: str(ask_.get(k) or "").strip()[:most]
        name = text("name", 40)
        if kind == "disk":
            one = next((d for d in self.spare_disks() if d["uuid"] == ask_.get("uuid")), None)
            if not one:
                raise No("This disk is not there any more. Plug it in again.")
            return {"kind": "disk", "uuid": one["uuid"], "system": one["system"], "name": one["name"]}
        if kind == "folder":
            path = self.usable(text("path"))
            if not drives.split(path)[0]:
                mount = max((m for m in self.mounts() if m == "/" or path == m or path.startswith(m + "/")), key=len)
                data = (self.state["settings"] or {}).get("data", "/")
                if path == data or path.startswith((data + "/", HOME + "/")):
                    raise No("That is inside the folder the backup is for. Pick a place on another disk.")
                return {"kind": "folder", "path": path, "name": path, **({"mount": mount} if mount != "/" else {"same": True})}
            return {"kind": "folder", "path": path, "name": self.spoken(path)}
        user, password = text("user"), str(ask_.get("password") or "").strip()
        if not user or not password:
            raise No("Fill in both fields for signing in.")
        if any(c in user + password for c in "\r\n\0"):
            raise No("This does not look right. Copy it again.")
        if kind == "b2":
            return {"kind": "s3", "name": "Backblaze B2", "user": user, "password": password, **b2(user, password)}
        if kind == "s3":
            end, bucket = text("endpoint").rstrip("/"), text("bucket")
            end = end if re.match(r"https?://", end) else f"https://{end}"
            if not re.fullmatch(r"https?://[A-Za-z0-9.-]+(:\d+)?", end):
                raise No("The endpoint looks like s3.example.com, without anything after it.")
            if not re.fullmatch(r"[A-Za-z0-9._-]{3,63}", bucket):
                raise No("The name of the bucket has 3 to 63 letters, numbers and dashes.")
            return {"kind": "s3", "name": name or "Online storage", "user": user, "password": password, "endpoint": end, "bucket": bucket}
        if kind == "sftp":
            host, folder = text("host"), text("folder").strip("/") or "oneclickarr"
            try:
                port = int(ask_.get("port") or 22)
            except (TypeError, ValueError):
                port = 0
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", host) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}", user) or not 0 < port < 65536:
                raise No("Check the address, the port and the username for typing mistakes.")
            if not re.fullmatch(r"[A-Za-z0-9 ._/-]{1,200}", folder) or ".." in folder.split("/"):
                raise No("The folder can only have letters, numbers, dots and dashes in its name.")
            return {"kind": "sftp", "name": name or host, "user": user, "password": password, "host": host, "port": port, "folder": folder}
        raise No("Unknown kind of place.")

    def backup_add(self, ask_):
        if not self.state["settings"]:
            raise No("Finish the first setup page first.")
        place = self.read_place(ask_)
        key, typed = self.state.get("backup_key") or new_key(), tidy_key(ask_.get("key") or "")
        now = self.open_place(place, typed or key)
        if ask_.get("apart") is True or self.used_by_others(place, now, typed or key):  # a folder of its own in there, so the copies of another program never meet these
            place = self.inside_it(place)
            now = self.open_place(place, typed or key)
        if now == "locked":
            if typed:
                raise No("The backup there does not open with this recovery key.")
            return {"locked": True}
        if typed and now == "ready" and typed != self.state.get("backup_key"):
            if self.state.get("backups"):
                raise No("This backup has another recovery key than the ones you have here already. Pick an empty folder instead.")
            key = typed
        if now == "new":
            worked, text = self.restic(place, ["init"], key=key, timeout=120)
            if not worked:
                raise No(explain(text, place))
        b, fresh = secrets.token_hex(3), not self.state.get("backups")
        with self.lock:
            self.state["backup_key"] = key
            self.state.setdefault("backups", {})[b] = {"place": place, "what": [k for k in OWN if self.keeper(k)], "hour": 4, "every": "day", "limit": 0, "last": None, "good": None, "misses": 0, "since": int(time.time())}
            self.save()
        return {"id": b, "key": key if fresh else None, "again": now == "ready"}

    def used_by_others(self, place, now, key):
        """Is something in this place that OneClickarr did not put there, such as the copies of another backup program?"""
        if now == "ready":  # one of restic: whose copies are in it?
            worked, text = self.restic(place, ["snapshots"], key=key, timeout=120)
            if not worked:
                raise No(explain(text, place))
            return any(s.get("hostname") != "oneclickarr" for x in self.result(text) if isinstance(x, list) for s in x)
        if place["kind"] != "folder":
            return False
        way, *_ = self.reach(place)
        worked, text = engine.command(["run", "--rm", *way, "--entrypoint", "ls", IMAGE, "-A", "/to"], timeout=60)
        if not worked:
            raise No(explain(text, place))
        there = set(text.split("\n")) - {"", "lost+found", ".DS_Store", "Thumbs.db", "@eaDir", "#recycle"}
        return bool(there) if now == "new" else "keys" not in there

    @staticmethod
    def inside_it(place):
        if place["kind"] == "folder":
            return {**place, "path": f"{place['path'].rstrip('/')}/{OWN_FOLDER}", "name": f"{place['name']}/{OWN_FOLDER}"}
        if place["kind"] == "sftp":
            return {**place, "folder": f"{place['folder']}/{OWN_FOLDER}"}
        raise No("Another program keeps its copies there. Pick another place, so the two never meet.")

    def keeper(self, kind):
        return any(kind in catalog.holds(self.apps[a]) for a in self.state["apps"])

    def backup_change(self, ask_):
        back, new = self.the_backup(ask_), {}
        if "kinds" in ask_:
            new["what"] = [k for k in catalog.SPOTS if k in ask_["kinds"]]
        for name, fits in (("hour", range(24)), ("every", ("day", "week")), ("limit", range(100001))):
            if name in ask_:
                if ask_[name] not in fits:
                    raise No("This does not fit.")
                new[name] = ask_[name]
        with self.lock:
            back.update(new)
            self.save()
        return {}

    def backup_forget(self, ask_):
        self.the_backup(ask_)
        if self.saving and self.saving["id"] == ask_["id"]:
            raise No("This backup is being made just now. Stop it first.")
        with self.lock:
            self.state["backups"].pop(ask_["id"])
            if not self.state["backups"]:
                self.state.pop("backup_key", None)
            self.save()
        self.drop_volumes()
        return {}

    def backup_run(self, ask_):
        self.the_backup(ask_)
        self.start_backup(ask_["id"])
        return {}

    def backup_stop(self, _):
        self.halt = True
        engine.command(["stop", "-t", "20", WORKER], timeout=60)
        return {}

    def backup_sizes(self, _):
        """How much there is of each kind. Counting can take a while, so this answers with what is known."""
        if not self.sizes.get("busy") and time.time() - self.sizes.get("when", 0) > 600:
            self.sizes["busy"] = True

            def count():
                try:
                    flags, _ = self.sources(catalog.SPOTS, "/x")
                    worked, text = program([*flags, "-v", f"{HOME}/config:/x/settings:ro"], "folders", "0", "0", "sizes", timeout=1800)
                    if worked:
                        self.sizes.update(json.loads(text.splitlines()[-1]), when=time.time())
                except Exception as e:
                    log.info("Counting the files did not work: %s", e)
                finally:
                    self.sizes["busy"] = False
            threading.Thread(target=count, daemon=True).start()
        return {"sizes": {k: v for k, v in self.sizes.items() if k not in ("busy", "when")}, "busy": self.sizes.get("busy", False)}

    def backups_view(self):
        out = []
        for b, back in self.state.get("backups", {}).items():
            place = back["place"]
            running = self.saving and self.saving["id"] == b and {k: self.saving.get(k) for k in ("text", "percent", "left", "since")}
            out.append({"id": b, **{k: back.get(k) for k in ("what", "hour", "every", "limit", "last", "good", "error", "room", "trial")}, "name": place["name"], "kind": place["kind"], "at": place.get("path") or place.get("bucket") or place.get("folder"), "same": place.get("same", False), "away": self.plugged.get(b) is False, "running": running or None})
        return out

    # ---- Making one ----

    def sources(self, kinds, at="/b/files", web=True):
        """Mounts for the folders of these kinds, read only. Leaves out what is on a drive that is off."""
        s, flags, off = self.state["settings"], [], []
        for kind in kinds:
            path = catalog.home_of(catalog.SPOTS[kind], s["data"], s.get("places", {}))
            d, _ = drives.split(path)
            if d and not self.is_there(d):
                off.append(kind)
                continue
            if not d and not os.path.isdir(HOST + path):
                continue
            with contextlib.suppress(No):  # nothing of this kind yet
                if d:
                    self.make_place(path, kind)
                flags += read_only(self.mount(path, kind == "cloud", f"{at}/{kind}"))
        return flags, off

    def start_backup(self, b):
        with self.lock:
            if self.saving:
                raise No("A backup is being made already.")
            self.saving = {"id": b, "text": "Getting ready", "percent": None, "since": int(time.time())}
            self.halt = False
        threading.Thread(target=self.make_backup, args=(b,), daemon=True).start()

    def make_backup(self, b):
        back, began, error, added, size = self.state["backups"][b], time.time(), None, 0, 0
        try:
            if not engine.image_id(IMAGE):
                self.saving["text"] = "Downloading the backup program"
                engine.pull(IMAGE, lambda p: self.saving.update(percent=p))
            now = self.open_place(back["place"], self.state["backup_key"])
            if now == "locked":
                raise No("There is a backup with another recovery key in this place now. Connect it again on the Backups page.")
            if now == "new":  # the disk was formatted, or the folder thrown away
                worked, text = self.restic(back["place"], ["init"], timeout=120)
                if not worked:
                    raise No(explain(text, back["place"]))
                back["pruned"] = int(began)
            self.restic(back["place"], ["unlock", "--remove-all"])  # left over when the power went away in the middle of one
            media = [k for k in back["what"] if k not in OWN]
            run, notes = f"run-{int(began)}", []
            own = [k for k in back["what"] if k in OWN]
            self.saving["text"] = "Getting ready"
            others = self.prepare_still()
            first, _ = self.copy(back, own, "first", run, "Saving your settings" + (", photos and files" if own else ""), still=others)  # while everything runs, so the apps are off only for a moment afterwards
            added += first["data_added"]
            done = {}
            job = self.queue("Backing up your apps", lambda job: done.update(zip(("sum", "off"), self.copy_still(job, back, own, run, others))), quiet=True)
            while True:
                now = next((j for j in self.jobs if j["id"] == job), None)
                if not now or now["state"] in ("done", "failed"):
                    break
                time.sleep(1)
            if "sum" not in done:
                raise No((now or {}).get("error") or "It was interrupted.")
            added, size = added + done["sum"]["data_added"], done["sum"]["total_bytes_processed"]
            notes += done["off"]
            if media:
                got, off = self.copy(back, media, "media", run, "Saving your " + ", ".join({"tv": "shows"}.get(k, k) for k in media))
                added, size, notes = added + got["data_added"], size + got["total_bytes_processed"], notes + off
            self.saving.update(text="Tidying up old copies", percent=None, left=None)
            self.restic(back["place"], ["forget", "--host", "oneclickarr", "--tag", "first", "--unsafe-allow-remove-all"], timeout=600)
            prune = time.time() - back.get("pruned", 0) > 6.5 * 86400
            for tag in ("settings", "media"):
                self.restic(back["place"], ["forget", "--host", "oneclickarr", "--tag", tag, "--group-by", "host", *KEEP], timeout=600)
            if prune:
                for step in (["prune", "--max-unused", "10%"], ["check"]):
                    worked, text = self.restic(back["place"], step, name=WORKER, timeout=6 * 3600)
                    if not worked and step[0] == "check":
                        raise No("The copies there are damaged. Is the disk getting old? Use another place for your backups. The program said: " + explain(text, back["place"])[-200:])
                back["pruned"] = int(time.time())
            if notes:
                error = "Saved, but without your " + ", ".join(sorted(set(notes))) + ", because that drive does not answer."
        except (No, engine.EngineError) as e:
            error = "You stopped it. What was saved so far is used the next time." if self.halt else str(e)
        except Exception as e:
            log.exception("The backup failed")
            error = f"Something went wrong that OneClickarr did not expect ({type(e).__name__}: {e})."
        self.wake_up()
        good = error is None or error.startswith("Saved")
        with self.lock:
            back["last"] = int(time.time())
            back["error"], back["misses"] = error, 0 if good else back.get("misses", 0) + (not self.halt)
            if good:
                back["good"] = {"when": int(time.time()), "took": int(time.time() - began), "added": added, "size": size}
            with contextlib.suppress(Exception):
                back["room"] = self.room_left(back["place"])
            self.saving = None
            self.save()
        shutil.rmtree(SAFE, ignore_errors=True)
        log.info("Backup %s: %s", b, error or "done")
        if not good and not self.halt and back["misses"] == 3:
            self.tell_owner("Your backup does not work", f"OneClickarr tried three times to save a copy to {back['place']['name']}. {error}")

    def room_left(self, place):
        if place["kind"] not in ("disk", "folder"):
            return None
        way, *_ = self.reach(place)
        flags = way[2:]
        worked, text = program([x.replace(",dst=/to", ",dst=/x").replace(":/to", ":/x") for x in flags], "folders", "0", "0", "room", timeout=45)
        return json.loads(text.splitlines()[-1]) if worked else None

    def copy(self, back, kinds, tag, run, text, job=None, still=()):
        flags, off = self.sources(kinds)
        paths = [flags[i + 1].split("dst=")[-1].split(",")[0] if flags[i] == "--mount" else flags[i + 1].split(":")[-2] for i in range(0, len(flags), 2)]
        if tag != "media":
            flags += ["-v", f"{HOME}/config:/b/settings:ro", "-v", f"{HOME}/helper:/b/state:ro"]
            paths = ["/b/settings", "/b/state", *paths]
            for source, to in [x for x in still if os.path.exists(HOST + x[0])]:  # what OneClickarr did not make, see outsiders.py
                flags += only(source, to)
                paths.append(to)
            flags += ["-v", f"{SAFE}:/b/still:ro"]
            paths.append("/b/still")
        if not paths:
            return {"data_added": 0, "total_bytes_processed": 0}, off
        self.saving.update(text=text, percent=None, left=None)
        found = {}

        def heard(line):
            try:
                said = json.loads(line)
            except ValueError:
                found["said"] = line
                return
            if said.get("message_type") == "status":
                self.saving.update(percent=int(100 * said.get("percent_done", 0)), left=said.get("seconds_remaining"))
                if job:
                    job["steps"][-1]["percent"] = self.saving["percent"]
            elif said.get("message_type") == "summary":
                found["sum"] = said
            elif said.get("message_type") in ("error", "exit_error"):
                found.setdefault("said", line)
        limit = ["--limit-upload", str(int(back["limit"]) * 125)] if back.get("limit") else []  # typed in megabits, restic wants kilobytes
        self.restic(back["place"], [*limit, "backup", "--host", "oneclickarr", "--tag", tag, "--tag", run, *(x for s in SKIP for x in ("--exclude", s)), *(["--exclude-file", "/b/still/leave.txt"] if tag != "media" else []), *paths], flags, each=heard, name=WORKER)
        if self.halt or "sum" not in found:
            raise No(explain(found.get("said", "It was interrupted."), back["place"]))
        return found["sum"], off

    def copy_still(self, job, back, kinds, run, others):
        """The apps are off for a moment, so the copy is exactly right. Databases are never copied while they are being written."""
        if self.halt:
            raise No("Stopped.")
        off = {a for a, own in self.state["apps"].items() if own.get("off")}
        still = [c["Id"] for (a, _), c in sorted(engine.mine().items(), key=lambda i: i[0][0] == i[0][1]) if a in self.state["apps"] and a not in LIVE | off and c["State"] == "running" and not self.brought(a)]  # databases first. What OneClickarr did not make is never stopped
        try:
            if still:
                self.step(job, "Stopping your apps for a moment")
                with self.lock:
                    self.state["asleep"] = still
                    self.save()
                engine.command(["stop", *still], timeout=300)
            self.step(job, "Copying what changed")
            return self.copy(back, kinds, "settings", run, "Copying what changed while your apps are off for a moment", job, others)
        finally:
            if still:
                self.step(job, "Starting your apps again")
                self.wake_up()

    # ---- By itself ----

    def watch_backups(self):
        while True:
            time.sleep(20)
            try:
                self.look_at_backups()
            except Exception:
                log.exception("Looking at the backups failed")

    def look_at_backups(self):
        if self.state.get("look_only"):
            return
        for b, back in list(self.state.get("backups", {}).items()):
            self.plugged[b] = self.is_plugged(back["place"])
            if self.saving or self.out_since or time.time() - self.began < 300:
                continue
            want = moment(back, self.state["settings"]["timezone"])
            good = (back.get("good") or {}).get("when") or back.get("since", 0)  # a new one begins the first night, unless the person starts it sooner
            if good >= want or time.time() - (back.get("last") or 0) < 3600 * min(8, 1 + back.get("misses", 0)):
                continue
            if self.plugged[b] is False or self.active():
                continue
            if time.time() - want < 4 * 3600 and self.somebody_watches():
                continue
            log.info("Time for the backup to %s", back["place"]["name"])
            self.start_backup(b)

    def is_plugged(self, place):
        if place["kind"] == "disk":
            return place["uuid"] in drives.present()
        if place.get("mount"):
            return place["mount"] in self.mounts()
        return None

    def somebody_watches(self):
        """True, False, or None when a player does not tell."""
        known = True
        for a in ("jellyfin", "emby", "plex"):
            if a in self.state["apps"] and self.health.get(a, {}).get("state") == "running":
                try:
                    if connect.playing(a, self.box()):
                        return True
                except Exception:
                    known = False
        return False if known else None

    # ---- Looking into one ----

    def copies(self, place, key=None):
        worked, text = self.restic(place, ["snapshots"], key=key, timeout=120)
        if not worked:
            raise No(explain(text, place))
        runs = {}
        for one in next((x for x in self.result(text) if isinstance(x, list)), []):
            tags = one.get("tags") or []
            run = next((t for t in tags if t.startswith("run-")), None)
            if run and "first" not in tags:
                got = runs.setdefault(run, {"when": int(run[4:]), "parts": {}, "size": 0, "own": [], "kinds": []})
                part = "media" if "media" in tags else "settings"
                got["parts"][part] = one["short_id"]
                got["size"] += (one.get("summary") or {}).get("total_bytes_processed", 0)
                got["kinds" if part == "media" else "own"] += [p.rsplit("/", 1)[1] for p in one["paths"] if p.startswith("/b/files/")]
        return sorted(runs.values(), key=lambda r: -r["when"])

    def backup_copies(self, ask_):
        return {"copies": self.copies(self.the_backup(ask_)["place"])}

    @staticmethod
    def snapshot(ask_, field="copy"):
        one = str(ask_.get(field))
        if not re.fullmatch(r"[0-9a-f]{8,64}", one):
            raise No("This copy is not there any more.")
        return one

    def old_state(self, place, copy, key=None):
        worked, text = self.restic(place, ["dump", copy, "/b/state/state.json"], key=key, timeout=180)
        try:
            return json.loads(text[text.index("{"):]) if worked else {}["no"]
        except (ValueError, KeyError):
            raise No("The settings in this copy can't be read. " + ("" if worked else explain(text, place))) from None

    def backup_apps(self, ask_):
        """The apps in a copy."""
        old = self.old_state(self.the_backup(ask_)["place"], self.snapshot(ask_))
        return {"apps": [a for a, own in old["apps"].items() if (a in self.apps or a in old.get("mine", {})) and (not own.get("there") or self.brought(a) and a not in BIG)], "others": self.in_the_book(self.the_book(self.the_backup(ask_)["place"], ask_["copy"]))}

    def backup_inside(self, ask_):
        """What is in a folder of a copy."""
        path = self.clean(ask_.get("path"))
        worked, text = self.restic(self.the_backup(ask_)["place"], ["ls", self.snapshot(ask_), path], timeout=180)
        if not worked:
            raise No(explain(text, self.the_backup(ask_)["place"]))
        out = [{"name": x["name"], "folder": x["type"] == "dir", "size": x.get("size", 0)} for x in self.result(text) if isinstance(x, dict) and x.get("path") and x["path"] != path and os.path.dirname(x["path"]) == path and x.get("type") in ("dir", "file")]
        return {"things": sorted(out, key=lambda x: (not x["folder"], x["name"].lower()))[:3000]}

    @staticmethod
    def clean(path):
        path = str(path or "")
        kind = path.split("/")[0]
        if kind not in catalog.SPOTS or ".." in path.split("/") or "\0" in path or path.endswith("/"):
            raise No("Unknown folder.")
        return f"/b/files/{path}"

    # ---- Putting back ----

    def backup_get(self, ask_):
        """Files and folders from a copy: into a folder of their own, or whatever is missing back to its place."""
        back, copy, home = self.the_backup(ask_), self.snapshot(ask_), ask_.get("home") is True
        paths = [self.clean(p) for p in (ask_.get("paths") or [])[:500]]
        if not paths:
            raise No("Pick something first.")
        kind = paths[0].split("/")[3]
        if any(os.path.dirname(p) != os.path.dirname(paths[0]) for p in paths) and not home:
            raise No("Pick things from one folder at a time.")
        stamp = datetime.datetime.fromtimestamp(int(ask_.get("when") or time.time())).strftime("%Y-%m-%d")
        return {"job": self.queue("Getting files back", lambda job: self.do_get(job, back["place"], copy, paths, kind, home, stamp))}

    def do_get(self, job, place, copy, paths, kind, home, stamp):
        s = self.state["settings"]
        if home:
            target, web = catalog.home_of(catalog.SPOTS[kind], s["data"], s.get("places", {})), kind == "cloud"
            top = f"/b/files/{kind}"
        else:
            target, web, top = f"{s['data']}/Restored {stamp}", False, os.path.dirname(paths[0])
        self.make_place(target, kind if home else None)
        self.step(job, "Copying the files back")
        for path in paths:
            above = top if path == top else os.path.dirname(path)
            here = "/out" + above[len(top):]
            what = [] if path == top else ["--include", "/" + re.sub(r"([*?\[\]\\])", r"\\\1", os.path.basename(path))]
            self.put_back(job, place, f"{copy}:{above if path != top else top}", here, self.mount(target, web, "/out"), [*what, "--overwrite", "never" if home else "always"])
        if not home:  # so the person can open them
            program(self.mount(target), "folders", *map(str, self.owner()), "mine", timeout=600)
        elif not web:
            self.scan(kind)
        job["steps"][-1]["text"] = "Put back what was missing" if home else f"Everything is in the folder Restored {stamp}"

    def put_back(self, job, place, what, target, flags, more=(), key=None):
        found = {}

        def heard(line):
            with contextlib.suppress(ValueError):
                said = json.loads(line)
                if said.get("message_type") == "status":
                    job["steps"][-1]["percent"] = int(100 * said.get("percent_done", 0))
                elif said.get("message_type") in ("error", "exit_error"):
                    found["said"] = line
                return
            found.setdefault("said", line)
        worked, _ = self.restic(place, ["restore", what, "--target", target, *more], flags, each=heard, name=WORKER, key=key)
        if not worked and self.saving is None or not worked and "said" in found:
            raise No("Not everything could be put back. " + explain(found.get("said", ""), place))

    def backup_app(self, ask_):
        back, copy, a = self.the_backup(ask_), self.snapshot(ask_), ask_.get("app")
        if a not in self.apps:
            raise No("Unknown app.")
        if self.saving:
            raise No("A backup is being made just now. Try it again when that is done.")
        return {"job": self.queue(f"Putting back {self.apps[a]['name']}", lambda job: self.do_app_back(job, back["place"], copy, a), [a])}

    def do_there_back(self, job, place, copy, a):
        """The settings of an app from before go back into its own folders, while it is stopped. How it is made does not change."""
        name, folders, aside = self.apps[a]["name"], self.config_folders(a), f"{HOME}/backups/before-{a}"
        if not folders:
            raise No(f"The settings of {name} are not in the backup.")
        book = self.the_book(place, copy)
        self.step(job, f"Stopping {name}")
        self.power_there(a, "stop")
        shutil.rmtree(aside, ignore_errors=True)
        done = []
        try:
            for n, (source, inside) in enumerate(folders):
                self.step(job, f"Putting back the settings of {name}")
                both = ["--mount", f"type=bind,src={source},dst=/out"]
                os.makedirs(f"{aside}/{n}")
                worked, text = engine.command(["run", "--rm", "--network", "none", "--user", "0", "--entrypoint", "sh", *both, "-v", f"{aside}/{n}:/aside", "oneclickarr:local", "-c", "cp -a /out/. /aside/"], timeout=1800)
                if not worked:
                    raise No(f"There was no room to keep the settings of now, so nothing was changed. {text[-160:]}")
                done.append((both, n))
                f = next((f for f in book.get(f"app-{a}", {}).get("folders", []) if f["inside"] == inside), None)
                if f:
                    self.fill(job, place, copy, book[f"app-{a}"], f, both, "/out")
                else:  # a copy from before 0.9.7
                    self.put_back(job, place, f"{copy}:/b/brought/{a}{inside}", "/out", both, ["--delete"])
            self.power_there(a, "start")
            self.step(job, "Waiting for an answer")
            if not self.wait_for(a, 200):
                raise No(f"{name} does not start with these settings.")
        except (No, engine.EngineError):
            self.step(job, "Going back to how it was")
            engine.command(["stop", self.container(a)], timeout=120)
            for both, n in done:
                engine.command(["run", "--rm", "--network", "none", "--user", "0", "--entrypoint", "sh", *both, "-v", f"{aside}/{n}:/aside:ro", "oneclickarr:local", "-c", "find /out -mindepth 1 -delete; cp -a /aside/. /out/"], timeout=1800)
            self.power_there(a, "start")
            raise
        shutil.rmtree(aside, ignore_errors=True)
        self.do_connect(job, [a])

    def do_app_back(self, job, place, copy, a):
        if self.brought(a):
            return self.do_there_back(job, place, copy, a)
        name = self.apps[a]["name"]
        self.step(job, "Reading the copy")
        old = self.old_state(place, copy)
        own = old["apps"].get(a)
        if not own:
            raise No(f"{name} is not in this copy.")
        if own.get("there"):
            raise No(f"In this copy {name} is one that was made outside of OneClickarr. Bring it in again first.")
        now = self.state["apps"].get(a)
        own = {**own, "port": now["port"] if now else self.pick_port(a, None, self.ports_taken()), "off": False, "snags": []}
        own.pop("images", None)
        aside, here = f"{HOME}/backups/before-{a}", f"{HOME}/config/{a}"
        self.fetch(job, a)
        self.step(job, f"Putting back the settings of {name}")
        with self.lock:
            self.state["apps"].setdefault(a, own)
        try:
            for (app, _), c in engine.mine().items():
                if app == a:
                    engine.command(["stop", c["Id"]], timeout=90)
                    engine.command(["rm", "-f", c["Id"]])
            shutil.rmtree(aside, ignore_errors=True)
            if os.path.isdir(here):
                os.rename(here, aside)
            os.makedirs(here, exist_ok=True)
            os.chown(here, *self.owner())  # restic brings back what is inside, not whose folder it is
            if os.path.isdir(aside):
                shutil.copystat(aside, here)
                os.chown(here, os.stat(aside).st_uid, os.stat(aside).st_gid)
            self.put_back(job, place, f"{copy}:/b/settings/{a}", "/out", ["-v", f"{here}:/out"])
            with self.lock:
                self.state["apps"][a] = own
                self.state.setdefault("remembered", {})[a] = {s: own["secrets"][s] for s in self.apps[a].get("secrets", []) if s in own.get("secrets", {})}
            self.rise(job, [a])
            if not self.wait_for(a, 240):
                raise No(f"{name} does not start with these settings.")
        except (No, engine.EngineError):
            self.step(job, "Going back to how it was")
            if os.path.isdir(aside):
                shutil.rmtree(here, ignore_errors=True)
                os.rename(aside, here)
            with self.lock:
                if now:
                    self.state["apps"][a] = now
                else:
                    self.state["apps"].pop(a, None)
                self.save()
            self.write_compose()
            if now and not now.get("off"):
                self.up([a])
            raise
        shutil.rmtree(aside, ignore_errors=True)
        self.people_out(a)
        self.do_connect(job, [a])

    def rise(self, job, names):
        """Starts apps whose settings were put back."""
        for a in names:
            self.own_folders(a)
            connect.prepare(a, self.box())
        self.write_compose()
        self.save()
        self.up(names)

    # ---- Everything, on a new computer ----

    @staticmethod
    def not_ours(old):
        """Apps that OneClickarr did not make are not made again on another computer, because only their owner knows how."""
        return [a for a, own in old["apps"].items() if own.get("there")]

    def backup_open(self, ask_):
        """A backup of another computer, before anything is set up here."""
        if self.state["settings"] and self.state["apps"]:
            raise No("There are apps on this computer already. A whole backup only goes on a fresh OneClickarr.")
        place, key = self.read_place(ask_), tidy_key(ask_.get("key") or "")
        if self.open_place(place, key or "-") == "new":
            raise No("There is no backup of OneClickarr in this place.")
        if not key or self.open_place(place, key) == "locked":
            return {"locked": True}
        copies = [c for c in self.copies(place, key) if "settings" in c["parts"]]
        if not copies:
            raise No("There is a backup, but no finished copy in it.")
        old = self.old_state(place, copies[0]["parts"]["settings"], key)
        media = next((c for c in copies if "media" in c["parts"]), None)
        self.opened = {"place": place, "key": key, "copy": copies[0], "media": media, "old": old}
        s = old["settings"]
        return {"name": s["name"], "when": copies[0]["when"], "data": s["data"], "apps": [a for a, own in old["apps"].items() if a in self.apps and not own.get("there")], "others": [self.apps[a]["name"] for a, own in old["apps"].items() if a in self.apps and own.get("there")], "kinds": sorted(set(copies[0]["own"] + (media["kinds"] if media else []))), "size": copies[0]["size"]}

    def backup_all(self, ask_):
        found = getattr(self, "opened", None)
        if not found:
            raise No("Open the backup first.")
        data, old = self.usable(ask_.get("data", "")), found["old"]
        s = {**old["settings"], "data": data, "host": str(ask_.get("host") or old["settings"]["host"]), "places": {}, "listen": ""}
        if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", s["host"]):
            raise No("The address of this server can only have letters, numbers, dots and dashes.")
        with self.lock:
            here = self.state.get("drives", {})
            self.state = {**{k: v for k, v in old.items() if k not in ("asleep", "version", "apps", "unseen", "fast", "shelves")}, "settings": s, "apps": {}, "drives": {**old.get("drives", {}), **here}, "waiting": {a: {**own, "snags": []} for a, own in old["apps"].items() if (a in self.apps or a in old.get("mine", {})) and not own.get("there")}}
            self.know_mine()
            self.state["backup_key"] = found["key"]
            mine = next((b for b, x in self.state.get("backups", {}).items() if {k: v for k, v in x["place"].items() if k != "name"} == {k: v for k, v in found["place"].items() if k != "name"}), secrets.token_hex(3))
            base = self.state.setdefault("backups", {}).get(mine) or {"what": found["copy"]["own"], "hour": 4, "every": "day", "limit": 0}
            self.state["backups"][mine] = {**base, "place": found["place"], "last": int(time.time()), "good": {"when": found["copy"]["when"], "took": 0, "added": 0, "size": found["copy"]["size"]}, "misses": 0, "error": None}
            for d in [d for d in old.get("drives", {}) if d not in here]:
                if not self.is_there(d):
                    self.state["drives"].pop(d)
            for kind, path in old["settings"].get("places", {}).items():  # places that are here too stay, the rest goes in the main folder
                d, _ = drives.split(path)
                if d in self.state["drives"] or not d and os.path.isdir(HOST + os.path.dirname(path)) and os.path.dirname(path) != "/":
                    s["places"][kind] = path
        try:
            self.make_folders(data, s["uid"], s["gid"])
        except No:
            with self.lock:
                self.start_over(here)
            raise
        self.save()
        return {"job": self.queue("Bringing everything back", lambda job: self.do_all(job, found))}

    def do_all(self, job, found):
        place, key, copy = found["place"], found["key"], found["copy"]
        self.step(job, "Putting back the settings of your apps")
        try:
            self.put_back(job, place, f"{copy['parts']['settings']}:/b/settings", "/out", ["-v", f"{HOME}/config:/out"], key=key)
        except No:
            self.start_over(self.state["drives"])
            raise
        failed = []
        for kind in copy["own"]:
            self.step(job, {"photos": "Putting back your photos", "cloud": "Putting back your Nextcloud files"}[kind])
            self.bring_kind(job, found, copy["parts"]["settings"], kind, failed)
        waiting = self.state["waiting"]
        for a, own in sorted(waiting.items(), key=lambda i: i[0] != "vpn"):
            own.pop("images", None)
            try:
                if own.get("port"):
                    own["port"] = own["port"] if own["port"] not in self.ports_taken() else self.pick_port(a, None, self.ports_taken())
                self.fetch(job, a)
                self.step(job, f"Starting {self.apps[a]['name']}")
                with self.lock:
                    self.state["apps"][a] = own
                if not own.get("off"):
                    self.rise(job, [a])
            except (No, engine.EngineError) as e:
                failed.append(f"{self.apps[a]['name']}: {e}")
                job["steps"][-1]["state"] = "failed"
        self.state.pop("waiting")
        self.save()
        self.start_files()
        on = [a for a, own in self.state["apps"].items() if not own.get("off")]
        self.step(job, "Waiting for your apps to answer")
        for a in on:
            self.wait_for(a, 120)
        self.do_connect(job, on)
        if found["media"]:
            for kind in found["media"]["kinds"]:
                self.step(job, f"Putting back your {'shows' if kind == 'tv' else kind}")
                self.bring_kind(job, found, found["media"]["parts"]["media"], kind, failed)
                self.scan(kind)
        others = [self.apps[a]["name"] for a in self.not_ours(found["old"]) if a in self.apps]
        if others:
            failed.append(f"{' and '.join(others)}: you made {'these' if len(others) > 1 else 'this one'} outside of OneClickarr, so make {'them' if len(others) > 1 else 'it'} here the same way, bring {'them' if len(others) > 1 else 'it'} in, and then get the settings back on the Backups page.")
        if failed:
            raise No("Almost everything is back. " + " ".join(failed))

    def start_over(self, there):
        with self.lock:
            self.state = {"settings": None, "login": None, "apps": {}, "drives": there}
            self.save()

    def bring_kind(self, job, found, copy, kind, failed):
        s = self.state["settings"]
        path = catalog.home_of(catalog.SPOTS[kind], s["data"], s.get("places", {}))
        try:
            self.make_place(path, kind)
            self.put_back(job, found["place"], f"{copy}:/b/files/{kind}", "/out", self.mount(path, kind == "cloud", "/out"), ["--overwrite", "if-changed"], key=found["key"])
        except (No, engine.EngineError) as e:  # the rest comes back all the same
            failed.append(f"Your {'shows' if kind == 'tv' else 'Nextcloud files' if kind == 'cloud' else kind}: {e}")
            job["steps"][-1]["state"] = "failed"
