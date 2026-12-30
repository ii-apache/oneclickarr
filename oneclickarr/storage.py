"""The part of the helper that looks after folders, network drives and the file explorer."""
import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
import socket
import threading
import time

from . import catalog, connect, drives, engine, snmp
from .drives import No

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
NAME = re.compile(r"[A-Za-z0-9.-]{1,253}")


def program(flags, module, *args, network="none", text=None, timeout=60):
    """Runs one of OneClickarr's own small programs in a container that sees nothing else."""
    return engine.command(["run", "--rm", "-i", "--network", network, *flags, "--entrypoint", "python3", IMAGE, "-m", f"oneclickarr.{module}", *args], timeout=timeout, text=text)


class Storage:
    tried = 0
    not_whole = False  # the whole computer can't be shown in the file explorer here
    missing = frozenset()  # drives the file explorer goes without for now
    # ---- Volumes for drives ----

    def volume(self, drive_id, web=False):
        """The Docker volume of a drive. Made when it is not there yet."""
        drive = self.state.get("drives", {}).get(drive_id)
        if not drive:
            raise No("This drive is not connected any more. Connect it again on the Files page.")
        uid, gid = self.owner() if self.state["settings"] else (int(os.environ.get("OWNER_UID") or 1000), int(os.environ.get("OWNER_GID") or 1000))
        return self.make_volume(drive_id, drives.options(drive, uid, gid, web))

    @staticmethod
    def make_volume(drive_id, wanted):
        name = drives.volume_name(drive_id, wanted)
        try:
            engine.call("GET", f"/volumes/{name}")
        except engine.EngineError:
            engine.call("POST", "/volumes/create", data={"Name": name, "Driver": "local", "DriverOpts": wanted, "Labels": {"oneclickarr.drive": drive_id}})
        return name

    def volumes(self):
        """For the compose file: {"abc123": volume, "abc123/web": volume}"""
        out = {}
        for d in self.state.get("drives", {}):
            out[d], out[f"{d}/web"] = self.volume(d), self.volume(d, web=True)
        return out

    def mount(self, path, web=False, at="/x"):
        """How a short-lived container gets a folder."""
        d, sub = drives.split(path)
        if not d:
            return ["-v", f"{path}:{at}"]
        return ["--mount", f"type=volume,src={self.volume(d, web)},dst={at},volume-nocopy" + (f',"volume-subpath={sub}"' if sub else "")]

    def look_in(self, path):
        """The folders in a folder of a drive."""
        d, sub = drives.split(path)
        worked, text = program(self.mount(f"@{d}"), "folders", *map(str, self.owner() if self.state["settings"] else (1000, 1000)), "look", sub)
        if not worked:
            raise No(drives.explain(text, self.state["drives"][d]))
        return json.loads(text.splitlines()[-1])

    def make_place(self, path, kind):
        """A folder has to be there before a container can use it."""
        d, sub = drives.split(path)
        uid, gid = (33, 33) if kind == "cloud" else self.owner() if self.state["settings"] else (int(os.environ.get("OWNER_UID") or 1000), int(os.environ.get("OWNER_GID") or 1000))
        if d and sub:
            worked, text = program(self.mount(f"@{d}", kind == "cloud"), "folders", str(uid), str(gid), "base", sub)
            if not worked:
                raise No(drives.explain(text, self.state["drives"][d]))
        elif not d and not os.path.isdir(HOST + os.path.realpath(HOST + path).removeprefix(HOST)):
            above = os.path.dirname(path)
            if not os.path.isdir(HOST + above):
                raise No(f"The folder {above} does not exist. Check the name, or whether the drive is connected.")
            worked, text = program(["-v", f"{above}:/x"], "folders", str(uid), str(gid), "base", os.path.basename(path))
            if not worked:
                raise No(f"The folder {path} could not be made: {text[-200:]}")

    def spoken(self, path):
        """'@abc123/Films' -> 'Films on NAS'"""
        d, sub = drives.split(path)
        name = self.state.get("drives", {}).get(d, {}).get("name", "a drive")
        return path if not d else f"{sub} on {name}" if sub else name

    def on_network(self):
        """Are media on a network drive? Such a drive does not tell apps when something is new."""
        s = self.state["settings"]
        return any(self.state.get("drives", {}).get(drives.split(p)[0], {}).get("kind") in ("smb", "nfs") for p in [s["data"], *s.get("places", {}).values()])

    # ---- Another place for one kind of thing ----

    def op_place(self, ask_):
        """Keeps movies, photos or another kind of thing in another folder, and takes along what is there."""
        kind, s = ask_.get("kind"), self.state["settings"]
        if kind not in catalog.SPOTS or not s:
            raise No("Unknown kind of folder.")
        spot, places = catalog.SPOTS[kind], s.get("places", {})
        main = f"{s['data']}/{spot}"
        old, new = places.get(kind, main), self.usable(ask_["path"]) if str(ask_.get("path") or "").strip() else main
        if new == old:
            raise No("That is where they are now.")
        if new != main and (new + "/").startswith(s["data"] + "/"):
            raise No("This folder is a part of your main folder, which has its own order. Pick one outside of it.")
        if (new + "/").startswith(old + "/") or (old + "/").startswith(new + "/"):
            raise No("Pick a folder of its own, not one inside the folder they are in now, or around it.")
        if any(new == p for k, p in places.items() if k != kind):
            raise No("Another kind of thing is in that folder already. Pick a folder of its own.")
        if self.state.get("look_only"):
            return self.look_place(ask_, kind, new, main)
        self.make_place(new, kind)
        web = kind == "cloud"
        with contextlib.suppress(OSError):
            for config in ("files/config", "config"):
                with open(f"{os.environ.get('ONECLICKARR_FOLDER', '/opt/oneclickarr')}/config/nextcloud/{config}/config.php", encoding="utf-8") as f:
                    if web and "'sqlite" in f.read() and self.state.get("drives", {}).get(drives.split(new)[0], {}).get("kind") in ("smb", "nfs"):
                        raise No("This Nextcloud is from an older OneClickarr and keeps its database between your files. On a network drive that can break. Delete Nextcloud and install it again first: your files stay, and the new one has a better database.")
        worked, text = program([*self.mount(old, web, "/from"), *self.mount(new, web)], "folders", "0", "0", "count")
        if not worked:
            raise No(f"These folders could not be opened: {text[-200:]}")
        there, inside = json.loads(text.splitlines()[-1])
        note = self.check_place(new, kind, *self.owner())
        if note and not ask_.get("look") and kind != "cloud":
            with contextlib.suppress(No, engine.EngineError):
                s["places"] = {**places, kind: new}
                try:
                    self.fit_owner()
                finally:
                    s["places"] = places
                note = self.check_place(new, kind, *self.owner())
        if ask_.get("look"):
            return {"there": there, "inside": inside, "note": note, "place": self.spoken(new)}
        apps = [a for a in self.state["apps"] if kind in catalog.holds(self.apps[a]) and not self.brought(a)]
        if note and kind in ("photos", "cloud", "games"):
            raise No(note)
        name = {"tv": "shows", "cloud": "Nextcloud files"}.get(kind, kind)
        return {"job": self.queue(f"Moving your {name} to {self.spoken(new)}", lambda job: self.do_place(job, kind, old, new, main, there and ask_.get("bring") is not False, apps), apps)}

    def look_place(self, ask_, kind, new, main):
        """While OneClickarr only looks: it remembers the folder and shows it. Nothing is made or moved."""
        used = [self.apps[a]["name"] for a in self.state["apps"] if kind in catalog.holds(self.apps[a]) and not self.brought(a)]
        if used:
            raise No(f"{' and '.join(used[:3])} would have to start again for this. Switch Look only off first.")
        d, inside = drives.split(new)[0], 0
        if not d and new != main:
            try:
                inside = len([n for n in os.listdir(HOST + self.real(new)) if not n.startswith((".", "lost+found"))])
            except FileNotFoundError:
                raise No(f"There is no folder {new}. While Look only is on, pick one that is there already.") from None
            except OSError:
                raise No(f"{new} could not be opened. Is its drive connected?") from None
        if ask_.get("look"):
            return {"there": 0, "inside": inside, "note": "", "place": self.spoken(new)}
        with self.lock:
            places = self.state["settings"].setdefault("places", {})
            places.pop(kind, None)
            if new != main:
                places[kind] = new
            self.save()
        self.show_files()
        return {}

    def do_place(self, job, kind, old, new, main, bring, apps):
        both = [*self.mount(old, kind == "cloud", "/from"), *self.mount(new, kind == "cloud")]

        def carry(how):
            def heard(line):
                if line.isdigit():
                    job["steps"][-1]["percent"] = int(line)
            worked, last = engine.follow(["run", "--rm", "--network", "none", *both, "--entrypoint", "python3", IMAGE, "-m", "oneclickarr.folders", "0", "0", "carry", how], heard)
            if not worked:
                raise No(f"{last.split(': the folder')[0][:300]}. Nothing was lost: everything is still in its old place.")
            return int(last.split()[-1])

        still = kind in ("photos", "cloud", "games")  # these apps keep a list of every file, so nothing may change meanwhile
        cids = [c["Id"] for (a, _), c in engine.mine().items() if a in apps and c["State"] == "running"]
        try:
            if bring:
                if still and cids:
                    self.step(job, "Stopping the app for a moment")
                    engine.command(["stop", *cids], timeout=200)
                self.step(job, "Copying the files")
                carry("copy")
            with self.lock:
                places = self.state["settings"].setdefault("places", {})
                places.pop(kind, None)
                if new != main:
                    places[kind] = new
                self.save()
            for a in apps:
                self.own_folders(a)
        finally:
            self.step(job, "Starting your apps with the new place")
            self.start_files()
            if any(not self.state["apps"][a].get("off") for a in apps):
                self.do_refresh(job)
        if bring:
            self.step(job, "Clearing the old place, now that everything has arrived")
            left = carry("clear")
            if left:
                raise No(f"Your apps use the new place now. {left} files could not be moved and are still in {self.spoken(old)}.")
        self.scan(kind)

    # ---- New files ----

    def op_scan(self, ask_):
        """Somebody put files in a folder by hand: the apps look at once instead of tonight."""
        kind = ask_.get("kind")
        if kind not in catalog.SPOTS:
            raise No("Unknown kind of folder.")
        return {"asked": self.scan(kind)}

    def scan(self, kind):
        asked = []
        for a, own in self.state["apps"].items():
            if kind in catalog.holds(self.apps[a]) and not own.get("off") and connect.rescan(a, kind, self.box()):
                asked.append(self.apps[a]["name"])
        return asked

    # ---- Requests from the page ----

    def op_drive(self, ask_):
        what = ask_.get("what")
        if what == "find":  # looks at every address of the home network, which takes a few seconds
            worked, text = program([], "nas", network="host", text='{"what": "find"}', timeout=90)
            try:
                found = json.loads(text.splitlines()[-1])["found"] if worked else []
            except (ValueError, KeyError, IndexError):
                found = []
            return {"nas": found, "disks": self.spare_disks()}
        if what == "shares":
            worked, text = program([], "nas", network="host", text=json.dumps({k: str(ask_.get(k) or "") for k in ("kind", "host", "user", "password")}), timeout=60)
            try:
                said = json.loads(text.splitlines()[-1]) if worked else {"error": "away"}
                return {"error_kind": said["error"]} if said.get("error") else said
            except (ValueError, IndexError):
                return {"error_kind": "away"}
        if what == "add":
            return self.add_drive(ask_)
        if what == "speed":
            return self.speed(str(ask_.get("id")))
        if what == "health":  # lets the NAS tell how it is doing
            return self.let_tell(str(ask_.get("host")), str(ask_.get("word") or "").strip())
        if what == "forget":
            d = str(ask_.get("id"))
            if d not in self.state.get("drives", {}):
                raise No("This drive is not connected any more.")
            s = self.state["settings"] or {}
            used = [p for p in [s.get("data", ""), *s.get("places", {}).values()] if drives.split(p)[0] == d]
            if used:
                raise No("Your apps use a folder on this drive. Pick another folder in Settings first.")
            with self.lock:
                self.state["drives"].pop(d)
                self.save()
            self.start_files()
            self.drop_volumes()
            return {}
        raise No("Unknown request.")

    def spare_disks(self, **how):
        numbers = set()
        with contextlib.suppress(OSError):
            with open(f"{HOST}/proc/1/mountinfo", encoding="utf-8", errors="replace") as f:  # a desktop opens every USB disk by itself, which does not make it taken
                numbers = {line.split()[2] for line in f if not line.split()[4].startswith(("/media/", "/run/media/"))}
        have = {d.get("uuid") for d in self.state.get("drives", {}).values()}
        return [d for d in drives.spare(numbers, **how) if d["uuid"] not in have]

    @staticmethod
    def too_old():
        """A folder on a drive can only be handed to an app by Docker 26 or newer. The version when it is older, else None."""
        with contextlib.suppress(engine.EngineError, ValueError, KeyError):
            now = engine.call("GET", "/version")
            if [int(x) for x in now["ApiVersion"].split(".")] < [1, 45]:
                return now["Version"]
        return None

    def add_drive(self, ask_):
        kind = ask_.get("kind")
        old = self.too_old()
        if old:
            raise No(f"For this OneClickarr needs Docker 26 or newer, and this computer has {old}. Update Docker first. On a NAS its Docker app does that. Folders of the computer itself work as they are.")
        if kind == "disk":
            one = next((d for d in self.spare_disks(least=0) if d["uuid"] == ask_.get("uuid")), None)
            if not one:
                raise No("This disk is not there any more.")
            tries = [{"kind": "disk", "uuid": one["uuid"], "system": one["system"], "name": one["name"], **({"disks": one["disks"], "each": one["each"]} if one["disks"] > 1 else {}), **({"array": True} if one["raid"] else {}), **({"lvm": one["lvm"]} if one["lvm"] else {})}]
        elif kind in ("smb", "nfs"):
            host, share = str(ask_.get("host", "")).strip(), str(ask_.get("share", "")).strip()
            user, password = str(ask_.get("user") or "").strip(), str(ask_.get("password") or "")
            if not NAME.fullmatch(host):
                raise No("The address of the NAS can only have letters, numbers, dots and dashes.")
            share = share.replace("\\", "/")
            share = "/" + share.strip("/") if kind == "nfs" else share.strip("/")
            if not share.strip("/") or not re.fullmatch(r"[^,:\"\r\n]{1,200}", share) or ".." in share.split("/"):
                raise No("Pick or type the name of the shared folder.")
            if not (drives.WHOLE.fullmatch(user) and drives.WHOLE.fullmatch(password)):
                raise No("A name or password with a comma in it can't be used for a network drive. Make a user for this on the NAS, with a password without a comma.")
            base = {"kind": kind, "host": host, "share": share, "name": str(ask_.get("name") or "").strip()[:40] or host, **({"user": user, "password": password} if user else {})}
            # the newest way first. An old NAS may only know an older one
            tries = [{**base, "version": v} for v in (("3.1.1", "3.0", "2.1") if kind == "smb" else ("4.2", "4", "3"))]
        else:
            raise No("Unknown kind of drive.")
        d, last = secrets.token_hex(3), ""
        uid, gid = self.owner() if self.state["settings"] else (int(os.environ.get("OWNER_UID") or 1000), int(os.environ.get("OWNER_GID") or 1000))
        for drive in tries:
            volume = self.make_volume(d, drives.options(drive, uid, gid))
            worked, text = program(["--mount", f"type=volume,src={volume},dst=/x,volume-nocopy"], "folders", str(uid), str(gid), "probe", timeout=45)
            if worked:
                break
            engine.command(["volume", "rm", volume])
            last = last if "ermission" in last else text
            if "needed shared library" in text and self.lacks_letters():
                self.aside("letters", self.add_letters)
                raise No("Your Mac is still getting a small part that it needs for a NAS. Try again in two minutes.")
        else:
            log.warning("A drive could not be connected: %s", last[-300:])
            raise No(drives.explain(last, tries[0]))
        room = json.loads(text.splitlines()[-1])
        with self.lock:
            self.state.setdefault("drives", {})[d] = drive
            self.save()
        self.start_files()
        return {"id": d, **room}

    # ---- How a NAS is doing ----

    def speed(self, d):
        """Writes a file on the drive, reads it back and throws it away."""
        if d not in self.state.get("drives", {}):
            raise No("This drive is not connected any more.")
        worked, text = program(self.mount(f"@{d}"), "folders", *map(str, self.owner()), "speed", timeout=90)
        if not worked:
            raise No("The test did not work. " + drives.explain(text, self.state["drives"][d]))
        got = {**json.loads(text.splitlines()[-1]), "when": int(time.time())}
        with self.lock:
            self.state["drives"][d]["speed"] = got
            self.save()
        return got

    def let_tell(self, host, word):
        if host not in {d.get("host") for d in self.state.get("drives", {}).values()}:
            raise No("This NAS is not connected any more.")
        if not word:
            with self.lock:
                self.state.get("nas", {}).pop(host, None)
                self.save()
            self.nas.get(host, {}).pop("health", None)
            return {}
        try:
            nas = snmp.Nas(host, word[:60])
            try:
                self.nas.setdefault(host, {})["health"] = snmp.health(nas)
            finally:
                nas.close()
        except (OSError, ValueError, IndexError) as e:
            raise No("The NAS does not tell anything yet. Switch SNMP on in its settings (version 1 or 2c), check that the community name is the same, and that its firewall lets this computer ask.") from e
        with self.lock:
            self.state.setdefault("nas", {})[host] = {"word": word[:60]}
            self.save()
        return {}

    def watch_nas(self):
        """Asks every NAS how it is doing: often while somebody looks at the page, and otherwise once a minute."""
        last = 0
        while True:
            time.sleep(5)
            if time.time() - self.watched > 30 and time.time() - last < 60:
                continue
            last = time.time()
            for host, kind in {(d["host"], d["kind"]) for d in self.state.get("drives", {}).values() if d.get("host")}:
                with contextlib.suppress(Exception):
                    self.look_at_nas(host, 445 if kind == "smb" else 2049)
            hosts = {d.get("host") for d in self.state.get("drives", {}).values()}
            self.nas = {h: v for h, v in self.nas.items() if h in hosts}

    def look_at_nas(self, host, port):
        now, began = self.nas.setdefault(host, {}), time.time()
        try:
            socket.create_connection((host, port), 3).close()
            now["answer"], now["away"] = round(1000 * (time.time() - began), 1), False
        except OSError:
            now["away"] = True
            now.pop("health", None)
            return
        word = self.state.get("nas", {}).get(host, {}).get("word")
        if not word:
            return
        try:
            nas = snmp.Nas(host, word)
            try:
                got = snmp.health(nas)
            finally:
                nas.close()
        except (OSError, ValueError, IndexError):
            now["quiet"] = now.get("quiet", 0) + 1
            if now["quiet"] > 3:
                now.pop("health", None)
            return
        moved, before = got.pop("moved", None), now.get("moved")
        if moved and before and time.time() > before[0]:
            got["net_down"], got["net_up"] = (max(0, int((a - b) / (time.time() - before[0]))) for a, b in zip(moved, before[1]))
        now.update(health=got, quiet=0, moved=(time.time(), moved) if moved else None)

    def nas_view(self):
        """Every NAS once, also when several of its folders are connected."""
        out = {}
        for d, one in self.state.get("drives", {}).items():
            if one.get("host"):
                seen = self.nas.get(one["host"], {})
                nas = out.setdefault(one["host"], {"host": one["host"], "name": one["name"], "drives": [], "asks": one["host"] in self.state.get("nas", {}), **{k: seen[k] for k in ("answer", "away", "health") if k in seen}})
                nas["drives"].append({"id": d, "share": one["share"].strip("/"), "speed": one.get("speed"), **self.rooms.get(f"@{d}", {})})
        return list(out.values())

    def drop_volumes(self):
        """Takes away the volumes of drives that are not used any more. What is on the drives stays."""
        keep = set(self.volumes().values())
        for v in (engine.call("GET", "/volumes", {"filters": '{"label":["oneclickarr.drive"]}'}) or {}).get("Volumes") or []:
            if v["Name"] not in keep:
                engine.command(["volume", "rm", v["Name"]])

    # ---- The file explorer ----

    def show_files(self):
        """After somebody picked other folders"""
        with contextlib.suppress(Exception):
            self.look_at_shelves(start=False)
        self.start_files()

    def start_files(self):
        """Its container sees the media folders and the drives, and has no internet and no way to Docker."""
        if not self.state["settings"]:
            return
        uid, gid = self.owner()
        with contextlib.suppress(OSError):
            os.chown("/files", uid, gid)
        self.missing, self.files_for = frozenset(d for d, one in self.state.get("drives", {}).items() if one.get("away")), self.cloud_is_ours()
        worked, text = self.files_up()
        if not worked and self.state.get("drives"):  # one drive that is off must not take the others with it
            self.missing = frozenset(d for d in self.state["drives"] if not self.is_there(d))
            if self.missing:
                worked, text = self.files_up()
        if not worked and self.care("whole")["on"] and not self.not_whole:  # looking at the whole computer is an extra, and your media has to open anyway
            log.warning("The file explorer can't show the whole computer: %s", text[-300:])
            self.not_whole = True
            worked, text = self.files_up()
            self.not_whole = worked  # when that was not the reason, the next start tries it again
        if not worked:
            log.warning("The file explorer did not start: %s", text[-300:])

    def op_files(self, _):
        """Somebody looks at files: wakes the file explorer. The first press then waits for about a second."""
        if not self.state["settings"]:
            raise No("OneClickarr is not set up yet.")
        with self.waking:
            if engine.ask_files({"op": "room"}):
                return {}
            if not engine.command(["start", "oneclickarr-files"], timeout=40)[0]:
                self.start_files()
            for _ in range(40):
                if engine.ask_files({"op": "room"}):
                    return {}
                time.sleep(0.2)
        raise No("The file explorer did not start.")

    def files_up(self):
        with self.files_lock:  # two at once would take the container away from each other
            self.write_compose()
            return engine.command(["compose", "-f", f"{os.environ.get('ONECLICKARR_FOLDER', '/opt/oneclickarr')}/apps/compose.yaml", "up", "-d", "--no-build", "-V", "files"], timeout=120)  # -V: without it, a new container inherits the drives of the old one, also one that was unplugged

    def is_there(self, d):
        try:
            return program(self.mount(f"@{d}"), "folders", "0", "0", "look", "", timeout=25)[0]
        except (No, engine.EngineError):
            return False

    def cloud_is_ours(self):
        """Is there a Nextcloud that keeps its files in the cloud folder?"""
        own = self.state["apps"].get("nextcloud")
        return bool(own) and not own.get("there")

    def fit_files(self):
        """The file explorer needs its second worker as soon as there is a Nextcloud, and not any longer."""
        if self.state["settings"] and self.files_for != self.cloud_is_ours():
            if self.files_for is None:
                with contextlib.suppress(engine.EngineError):
                    self.files_for = any(v.startswith("CLOUD_AS=") for v in engine.inspect("oneclickarr-files")["Config"]["Env"])
            if self.files_for != self.cloud_is_ours():
                self.start_files()

    def tell_nextcloud(self):
        """The router can give this computer another address. Nextcloud only answers to those it knows."""
        own = self.state["apps"].get("nextcloud")
        if self.cloud_is_ours() and not self.state.get("look_only") and self.health.get("nextcloud", {}).get("state") == "running":
            box = self.box()
            if own.get("told") != connect.next_names(box) and time.time() > own.get("names_at", 0) and not self.half_made("nextcloud"):
                own["names_at"] = time.time() + 600  # when it does not work, not again every minute
                self.aside("nextcloud names", connect.link_nextcloud_tailscale, box)

    def op_cloud_seen(self, ask_):
        """Something changed in the cloud folder through the file explorer, so Nextcloud looks there again: ["anna/files/Trip"]"""
        if self.cloud_is_ours():
            with self.scanning:
                self.scans |= {str(p) for p in ask_.get("paths") or [] if p}
            threading.Thread(target=self.scan_cloud, daemon=True).start()
        return {}

    def scan_cloud(self):
        time.sleep(1.5)  # many files at once are one round
        with self.scanning:
            paths, self.scans = self.scans, set()
            whole = {p for p in paths if not p.endswith("/")}
            for p in [p for p in sorted(paths) if not any(p.startswith(q + "/") for q in whole)][:60]:  # a folder brings what is in it
                try:
                    connect.next_words(self.box(), "files:scan", *(["--shallow"] if p.endswith("/") else []), f"--path=/{p.rstrip('/')}", timeout=1800)
                except (connect.Snag, engine.EngineError) as e:
                    log.warning("Nextcloud did not look at its files again: %s", e)

    def files_service(self):
        """The file explorer, for the compose file."""
        s, volumes = self.state["settings"], self.volumes()
        out = {"image": IMAGE, "container_name": "oneclickarr-files", "restart": "no", "pull_policy": "never", "command": ["python3", "-m", "oneclickarr.files"], "user": f"{s['uid']}:{s['gid']}", "network_mode": "none", "read_only": True,
               "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "mem_limit": "256m", "pids_limit": 128, "labels": {"oneclickarr.app": "files/files", "com.centurylinklabs.watchtower.enable": "false"}, "environment": {"TZ": s["timezone"], "SAME": s["data"] if s["data"].startswith("@") else ""}}
        if self.cloud_is_ours():  # two workers, see files.py. It starts as root only to become those two users, and may do nothing else
            out.update(user="0:0", cap_add=["SETUID", "SETGID", "KILL"])
            out["environment"].update(FILES_AS=f"{s['uid']}:{s['gid']}", CLOUD_AS="33:33")

        def place(path, target):
            if drives.split(path)[0] in self.missing:  # a closed door instead of an empty folder, or new files would land behind it
                return {"type": "tmpfs", "target": target, "tmpfs": {"mode": 0, "size": 4096}}
            return drives.bind(path, target, volumes)
        if self.shelf_groups:  # films often belong to a group such as "media". Who is in it may look at them
            if self.cloud_is_ours():
                out["environment"]["FILES_GROUPS"] = ",".join(map(str, self.shelf_groups))
            else:
                out["group_add"] = [str(g) for g in self.shelf_groups]
        out["labels"]["oneclickarr.on"] = hashlib.sha256(self.shelf_marks.encode()).hexdigest()[:12]  # another drive below a folder means another container
        if self.shelf_ids():
            out["security_opt"].append("label=disable")  # for Fedora and others with SELinux
        out["volumes"] = [*self.shelf_volumes(volumes, place), *(drives.bind(f"@{d}", f"/drives/{d}", volumes) for d in self.state.get("drives", {}) if d not in self.missing),
                          {"type": "volume", "source": "oneclickarr-files", "target": "/files"}]
        if self.care("whole")["on"] and not self.not_whole:  # only for looking. The worker is no root, so Linux decides what it may read
            follows = drives.follows()  # drives that are plugged in later show up too, and one that is taken out is let go
            out["volumes"].append({"type": "bind", "source": "/", "target": "/drives/computer", "read_only": True, **({"bind": {"propagation": "rslave"}} if follows else {})})
            out["security_opt"] = [*dict.fromkeys([*out["security_opt"], "label=disable"])]
        return out

    def watch_drives(self):
        """How much room each drive has, and whether it is there. In a thread of its own, because a NAS that is off can keep one waiting."""
        with contextlib.suppress(Exception):
            if self.state["settings"] and not self.state.get("look_only"):  # then they are made when it is switched off
                self.make_folders(self.state["settings"]["data"], *self.owner())  # a newer version may want more folders
        with contextlib.suppress(Exception):
            self.look_at_shelves(start=False)
        self.start_files()
        with contextlib.suppress(Exception):
            self.look_at_loads()
        with contextlib.suppress(Exception):
            self.look_at_anime()
        turn = 0
        while True:
            try:
                self.watch_disks()
                self.watch_places()
            except Exception:
                log.exception("Looking after the disks went wrong")
            if turn % 3 and self.disks_mine():
                turn += 1
                time.sleep(5)
                continue
            turn = 1
            with contextlib.suppress(Exception):
                if self.state["settings"] and self.state.get("drives") and time.time() - self.watched < 60:  # without one nobody keeps the file explorer awake
                    said = engine.ask_files({"op": "room"})
                    if said:
                        self.rooms = {**{r["path"].split("/")[0]: {k: r[k] for k in ("free", "size", "away") if k in r} for r in said["drives"] if r["path"].startswith("@")}, **{f"@{d}": {"away": True} for d in self.missing}}
                    elif self.state.get("drives") and time.time() - self.tried > 60:  # it was asleep, or a drive keeps it from starting
                        self.tried = time.time()
                        self.start_files()
                    elif self.state.get("drives"):
                        self.rooms = {f"@{d}": {"away": True} for d in self.state["drives"]}
                self.bring_back()
            time.sleep(5 if self.disks_mine() else 15)

    def bring_back(self):
        """After a power cut a NAS is often slower than this computer. Apps that could not start without it start as soon as it is there."""
        s = self.state["settings"]
        if not s or not self.state.get("drives") or self.state.get("look_only") or self.active():
            return
        found = engine.mine(engine.recent())
        down = [a for a, own in self.state["apps"].items() if not own.get("off") and not own.get("there") and found.get((a, a), {}).get("State") in ("exited", "created")]
        if (down or self.missing) and time.time() - self.tried > 60:
            self.tried = time.time()
            if any(self.is_there(d) for d in self.missing):
                self.start_files()
            for a in down:
                if a == "immich" and self.photos_away():
                    continue
                worked, text = engine.command(["start", found[(a, a)]["Id"]], timeout=60)
                log.info("Starting %s again: %s", a, "it runs" if worked else text[-160:])

    def drive_view(self):
        """What the page shows of the drives. No passwords."""
        used = {}
        s = self.state["settings"] or {}
        for kind, path in [("everything", s.get("data", "")), *s.get("places", {}).items()]:
            used.setdefault(drives.split(path)[0], []).append(kind)
        return [{"id": d, **{k: v for k, v in one.items() if k in ("name", "kind", "host", "share", "system")}, "used": used.get(d, []), **({"gone": one["away"], "waits": one.get("waits", []), "plugged": one["uuid"] in self.here_now or bool(one.get("below")) and self.still_plugged(one["below"])} if one.get("away") else {}), **({"disks": one["disks"], "degraded": bool(one.get("degraded"))} if one.get("disks", 1) > 1 else {}), **({"array": True, "short": self.array_of(one["uuid"])[1]} if one.get("array") else {}), **self.rooms.get(f"@{d}", {})} for d, one in self.state.get("drives", {}).items()]
