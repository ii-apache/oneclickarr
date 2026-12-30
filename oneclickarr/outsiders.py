"""Containers that OneClickarr did not make, in the nightly backup. They are never stopped for it, moved or changed.

Files are copied as they are. Databases need more care, because half of a change could end up in the copy:
SQLite is copied by still.py, and database servers are asked for a copy of everything they hold."""
import contextlib
import fnmatch
import json
import logging
import os
import re
import shutil
import subprocess
import time

from . import engine
from .drives import No
from .storage import IMAGE, program

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
HOST = os.environ.get("HOST_ROOT", "/host")
SAFE = f"{HOME}/backups/still"
GB = 1 << 30
MOST = 2 * GB  # a folder with more in it holds films or photos rather than settings, so the person decides
NETWORK = ("nfs", "cifs", "smb", "fuse.sshfs", "fuse.rclone", "9p", "ceph", "glusterfs")
SYSTEM = ("/proc", "/sys", "/dev", "/run", "/var/run", "/boot", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/var/lib/docker", "/var/lib/containers", "/var/log", "/tmp", "/var/tmp", "/lost+found")
WHOLE = ("/", "/home", "/root", "/mnt", "/media", "/srv", "/opt", "/var", "/var/lib", "/volume1", "/volume2", "/share")
# How a database server hands over everything it holds. Each ends with a line or a mark that shows that nothing is missing
READ = 'v() { eval "x=\\${$1:-}; f=\\${$1_FILE:-}"; [ -z "$x" ] && [ -n "$f" ] && x=$(cat "$f"); printf %s "$x"; }; '
SERVERS = {
    "postgres": {"images": ("*postgres*", "*pgvect*", "*timescale*", "*postgis*"), "at": ("/var/lib/postgresql", "/bitnami/postgresql", "/config"), "file": "postgres.sql",
                 "ask": READ + 'u=$(v POSTGRES_USER); export PGPASSWORD="$(v POSTGRES_PASSWORD)"; exec pg_dumpall --clean --if-exists -U "${u:-postgres}"', "end": b"PostgreSQL database cluster dump complete"},
    "mysql": {"images": ("*mariadb*", "*mysql*", "*percona*"), "at": ("/var/lib/mysql", "/bitnami/mariadb", "/bitnami/mysql", "/config"), "file": "mysql.sql",
              "ask": READ + 'd=mysqldump; command -v mariadb-dump >/dev/null && d=mariadb-dump; r="$(v MARIADB_ROOT_PASSWORD)"; [ -z "$r" ] && r="$(v MYSQL_ROOT_PASSWORD)"; '
                     'if [ -n "$r" ]; then MYSQL_PWD="$r" exec $d -uroot --all-databases --single-transaction --quick --routines --events; fi; '
                     'u="$(v MARIADB_USER)"; [ -z "$u" ] && u="$(v MYSQL_USER)"; p="$(v MARIADB_PASSWORD)"; [ -z "$p" ] && p="$(v MYSQL_PASSWORD)"; b="$(v MARIADB_DATABASE)"; [ -z "$b" ] && b="$(v MYSQL_DATABASE)"; '
                     'MYSQL_PWD="$p" exec $d "-u$u" --single-transaction --quick --no-tablespaces --databases "$b"', "end": b"-- Dump completed"},
    "mongo": {"images": ("*mongo", "*mongodb*", "*mongo-*"), "at": ("/data/db", "/bitnami/mongodb"), "file": "mongo.archive",
              "ask": READ + 'u="$(v MONGO_INITDB_ROOT_USERNAME)"; if [ -n "$u" ]; then exec mongodump --quiet --archive --authenticationDatabase admin -u "$u" -p "$(v MONGO_INITDB_ROOT_PASSWORD)"; fi; exec mongodump --quiet --archive', "end": b""},
}


def server_kind(image):
    name = image.split("@")[0].rsplit("/", 1)[-1].split(":")[0].lower()
    if any(w in name for w in ("express", "exporter", "backup", "pgadmin", "client", "admin")):
        return None
    return next((k for k, s in SERVERS.items() if any(fnmatch.fnmatch(name, p) for p in s["images"])), None)


def kinds_of_mounts():
    """Every place where something is mounted on this computer, with its file system. The longest one first."""
    out = {}
    with contextlib.suppress(OSError), open(f"{HOST}/proc/1/mountinfo", encoding="utf-8", errors="replace") as f:
        for line in f:
            left, _, right = line.partition(" - ")
            out[re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), left.split()[4])] = right.split()[0]
    return dict(sorted(out.items(), key=lambda i: -len(i[0])))


def under(path, tops):
    return any(path == t or path.startswith(t.rstrip("/") + "/") for t in tops)


def judge(mount, media, seen, volumes=None):
    """Is this folder of a container one with settings? Returns the reason when it is not, or None."""
    source, kind = mount.get("Source") or "", next((fs for at, fs in seen.items() if under(mount.get("Source") or "", [at])), "")
    options = (volumes or {}).get(mount.get("Name"), {})
    if mount["Type"] == "volume" and (mount.get("Driver") not in (None, "", "local") or any(w in str(options.get("type", "")) for w in ("nfs", "cifs", "smb"))):
        return "far"
    if mount["Type"] not in ("bind", "volume") or not source or source.endswith(".sock") or any(c in source for c in ",\n\""):
        return "system"
    if mount["Type"] == "bind" and (source in WHOLE or under(source, SYSTEM)):
        return "system"
    if under(source, [HOME]):
        return "own"
    if under(source, media):
        return "media"
    if kind.startswith(NETWORK):
        return "far"
    if not os.path.isfile(HOST + source) and not os.path.isdir(HOST + source):
        return "system"
    return None


def escape(path):
    """For the list of what the backup program leaves out. It also puts in variables."""
    return re.sub(r"([*?\[\]\\])", r"\\\1", path).replace("$", "$$")


def only(source, to, write=False):
    """One folder for a container, without the drives that may be mounted somewhere inside it."""
    return ["--mount", f"type=bind,src={source},dst={to},bind-recursive=disabled{'' if write else ',ro'}"]


class Outsiders:
    """The part of the helper for them. In state: "other", for each name what the person chose and what the last night brought."""

    def others_own(self, name):
        return self.state.get("other", {}).get(name, {})

    def others_set(self, name, **new):
        with self.lock:
            own = self.state.setdefault("other", {}).setdefault(name, {})
            own.update(new)
            for k in [k for k, v in own.items() if v is None]:
                own.pop(k)
            self.save()

    def media_roots(self):
        s = self.state["settings"] or {}
        return [p for p in {s.get("data"), *(s.get("places") or {}).values()} if p and p.startswith("/")]

    def other_folders(self, about, seen=None):
        """What a container keeps outside itself, and whether that comes along: yes, or the reason why not."""
        seen, volumes = kinds_of_mounts() if seen is None else seen, {}
        own = self.others_own(about["Name"].lstrip("/"))
        for m in about.get("Mounts", []):
            if m["Type"] == "volume" and m.get("Driver") in (None, "", "local"):
                with contextlib.suppress(engine.EngineError):
                    volumes[m["Name"]] = engine.call("GET", f"/volumes/{m['Name']}").get("Options") or {}
        out = []
        for m in sorted(about.get("Mounts", []), key=lambda m: m["Destination"]):
            if m["Type"] not in ("bind", "volume"):
                continue
            why = judge(m, self.media_roots(), seen, volumes)
            if why == "system" or why == "own":
                continue
            last = next((f for f in own.get("folders", []) if f["inside"] == m["Destination"]), {})
            chosen = own.get("pick", {}).get(m["Destination"])
            if why is None and last.get("why") == "large" and chosen is not True:
                why = "large"
            if chosen is False:
                why = "off"
            elif chosen is True:
                why = None
            out.append({"source": m["Source"], "inside": m["Destination"], "name": m["Name"] if m["Type"] == "volume" else "", "chosen": chosen is True, "why": why, "size": last.get("size")})
        return out

    def ask_server(self, name, kind, out):
        """Everything in a database server, in one file. It goes on working meanwhile."""
        spec, part = SERVERS[kind], f"{out}.part"
        os.makedirs(os.path.dirname(out), mode=0o700, exist_ok=True)
        try:
            with open(part, "wb") as f:
                run = subprocess.run(["docker", "exec", name, "sh", "-c", spec["ask"]], stdout=f, stderr=subprocess.PIPE, timeout=3600)
            with open(part, "rb") as f:
                f.seek(max(0, os.path.getsize(part) - 400))
                whole = run.returncode == 0 and os.path.getsize(part) > 100 and spec["end"] in f.read()
        except (OSError, subprocess.TimeoutExpired) as e:
            log.info("No copy of the database in %s: %s", name, e)
            whole = False
        if whole:
            os.replace(part, out)
            return True
        with contextlib.suppress(OSError):
            os.unlink(part)
        return False

    def copy_databases(self, key, folders):
        """still.py for some folders. Returns what it said, by their number."""
        flags, wanted = ["--cpu-shares", "128", "-v", f"{SAFE}/{key}:/out"], {}
        for n, f in enumerate(folders):
            flags += only(f["source"], f"/in/{n}")
            wanted[str(n)] = {"most": f.get("most", MOST)}
        os.makedirs(f"{SAFE}/{key}", mode=0o700, exist_ok=True)
        worked, text = program(flags, "still", text=json.dumps(wanted), timeout=3600)
        if not worked:
            raise No(text[-200:])
        return json.loads(text.splitlines()[-1])

    def prepare_still(self):
        """Before a backup. Returns [(mount, path in the copy)] and what must not be copied as it is."""
        shutil.rmtree(SAFE, ignore_errors=True)
        os.makedirs(SAFE, mode=0o700)
        mounts, leave, book, seen = [], [], {}, kinds_of_mounts()
        for a in list(self.state["apps"]):  # apps from before, which OneClickarr looks after
            folders = [{"source": s, "inside": i} for s, i in self.config_folders(a)] if self.brought(a) else []
            if folders:
                self.one_still(f"app-{a}", [{**f, "most": 1 << 60} for f in folders], a, None, mounts, leave, book)
        if self.care("others")["backup"]:
            for name, o in sorted(self.others.items()):
                own = self.others_own(name)
                if own.get("backup") is False or o["state"] == "stopped" and not own.get("backup"):
                    continue
                try:
                    about = engine.inspect(o["id"])
                    folders = [f for f in self.other_folders(about, seen) if not f["why"] or f["why"] == "large"]
                    folders = [{**f, "most": 1 << 60 if f["chosen"] else MOST} for f in folders]
                    if folders:
                        self.one_still(name, folders, None, server_kind(o["image"]) if o["state"] != "stopped" else None, mounts, leave, book)
                except (No, engine.EngineError, OSError, ValueError) as e:
                    log.info("%s is not in the backup: %s", name, e)
                    self.others_set(name, last={"when": int(time.time()), "error": "It could not be read."})
        with open(f"{SAFE}/book.json", "w", encoding="utf-8") as f:
            json.dump(book, f)
        with open(f"{SAFE}/leave.txt", "w", encoding="utf-8") as f:
            f.write("".join(escape(p) + "\n" for p in leave))
        return [(source, to) for source, to in mounts if os.path.exists(HOST + source)]

    def one_still(self, key, folders, app, server, mounts, leave, book):
        dump = SERVERS[server]["file"] if server and self.ask_server(self.others[key]["name"], server, f"{SAFE}/{key}/{SERVERS[server]['file']}") else None
        if dump:
            folders = [f for f in folders if not under(f["inside"], SERVERS[server]["at"])]
        said = self.copy_databases(key, folders) if folders else {}
        kept, bad = [], []
        for n, f in enumerate(folders):
            s = said[str(n)]
            f.update(size=s["size"], n=n, why="large" if s["more"] else None)
            if s["more"]:
                continue
            kept.append(f)
            at = f"/b/others/{key}/{n}"  # by number, because one folder may be inside another one
            mounts.append((f["source"], at))
            single = os.path.isfile(HOST + f["source"])
            for db in s["good"]:
                leave.extend(f"{at}{'' if single else '/' + db}{end}" for end in ("", "-wal", "-shm", "-journal"))
            bad += [f["inside"] if single else f"{f['inside']}/{db}" for db in s["bad"]]
        if server and not dump:
            bad.append("its database")
        book[key] = {"app": app, "name": key, "image": "" if app else self.others[key]["image"], "dump": dump, "server": server, "folders": [{"n": f["n"], "inside": f["inside"], "single": os.path.isfile(HOST + f["source"]), "databases": said[str(f["n"])]["good"]} for f in kept]}
        if not app:
            self.others_set(key, folders=[{k: f.get(k) for k in ("inside", "size", "why")} for f in folders], last={"when": int(time.time()), "dump": bool(dump), "unsure": bad[:5], "kept": len(kept)})

    # ---- What the page shows ----

    def other_backup(self, one):
        about, own = engine.inspect(one["id"]), self.others_own(one["name"])
        server = server_kind(one["image"])
        return {"on": own.get("backup", True) is not False and self.care("others")["backup"], "all": self.care("others")["backup"], "ready": bool(self.state.get("backups")), "last": own.get("last"),
                "folders": [{**{k: f[k] for k in ("inside", "why", "size", "chosen")}, "outside": f"Docker volume {f['name'][:40]}" if f["name"] else f["source"], "database": bool(server) and under(f["inside"], SERVERS[server]["at"])} for f in self.other_folders(about)]}

    def other_choose(self, one, ask_):
        """In the backup or not: all of it, or one folder."""
        inside, on = ask_.get("folder"), ask_.get("on") is True
        if inside is None:
            return self.others_set(one["name"], backup=on)
        if inside not in [f["inside"] for f in self.other_folders(engine.inspect(one["id"]))]:
            raise No("This folder is gone.")
        return self.others_set(one["name"], pick={**self.others_own(one["name"]).get("pick", {}), inside: on})

    # ---- Putting back ----

    def the_book(self, place, copy, key=None):
        """Which other containers are in a copy, and what of them."""
        worked, text = self.restic(place, ["dump", copy, "/b/still/book.json"], key=key, timeout=180)
        with contextlib.suppress(ValueError):
            return json.loads(text[text.index("{"):]) if worked else {}
        return {}

    def in_the_book(self, book):
        """For the page: apps by their name, with the database that belongs to them."""
        out = []
        for name, b in sorted(book.items()):
            if b["app"]:
                continue
            now = self.others.get(name)
            if now and now.get("helps") in book:
                continue
            out.append({"name": name, "here": bool(now), "with": [n for n, o in self.others.items() if o.get("helps") == name and n in book]})
        return out

    def backup_other(self, ask_):
        """An other container from a copy: into a folder of its own, or back to where it was."""
        back, copy, name, home = self.the_backup(ask_), self.snapshot(ask_), str(ask_.get("name")), ask_.get("home") is True
        if self.saving:
            raise No("A backup is being made just now. Try it again when that is done.")
        one = self.other(name) if home else self.others.get(name)
        title = self.said_name(one) if one else name
        stamp = time.strftime("%Y-%m-%d", time.localtime(int(ask_.get("when") or time.time())))
        return {"job": self.queue(f"Getting {title} back", lambda job: self.do_other_back(job, back["place"], copy, name) if home else self.do_other_beside(job, back["place"], copy, name, stamp), other=name)}

    def group_of(self, book, name):
        if name not in book:
            raise No(f"{name} is not in this copy.")
        return [book[name], *(book[n] for n, o in self.others.items() if o.get("helps") == name and n in book)]

    def fill(self, job, place, copy, b, f, flags, to):
        """One folder of a container from a copy, with the good copies of its databases on top. It has to be empty first:
        changes that wait in a file next to an old database would be written into the one from the copy, and break it."""
        engine.command(["run", "--rm", "--network", "none", "--user", "0", "--entrypoint", "sh", *flags, IMAGE, "-c", f"find {to} -xdev -mindepth 1 -delete"], timeout=1800)
        worked, left = engine.command(["run", "--rm", "--network", "none", "--user", "0", "--entrypoint", "sh", *flags, IMAGE, "-c", f"find {to} -xdev -type f | head -n 3"], timeout=600)
        if not worked or left:
            raise No(f"The files of now could not be cleared away. {left[-160:]}")
        self.put_back(job, place, f"{copy}:/b/others/{b['name']}/{f['n']}", to, flags)
        if f["databases"]:
            self.put_back(job, place, f"{copy}:/b/still/{b['name']}/{f['n']}", to, flags)

    def do_other_beside(self, job, place, copy, name, stamp):
        book = self.the_book(place, copy)
        target = f"{self.state['settings']['data']}/Restored {stamp}"
        self.make_place(target, None)
        flags, names = self.mount(target, False, "/out"), {}
        for b in self.group_of(book, name):
            self.step(job, f"Copying the files of {b['name']}")
            for f in b["folders"]:
                to, single = f"/out/{b['name']}{f['inside']}", f.get("single")
                if single:  # one file: the backup program only hands over folders
                    self.put_back(job, place, f"{copy}:/b/{'still' if f['databases'] else 'others'}/{b['name']}{'/' + str(f['n']) if f['databases'] else ''}", os.path.dirname(to), flags, ["--include", "/file" if f["databases"] else f"/{f['n']}"])
                    names[f"{b['name']}{os.path.dirname(f['inside'])}/{'file' if f['databases'] else f['n']}"] = f"{b['name']}{f['inside']}"
                    continue
                self.put_back(job, place, f"{copy}:/b/others/{b['name']}/{f['n']}", to, flags)
                if f["databases"]:
                    self.put_back(job, place, f"{copy}:/b/still/{b['name']}/{f['n']}", to, flags)
            if b["dump"]:
                self.put_back(job, place, f"{copy}:/b/still/{b['name']}", f"/out/{b['name']}", flags, ["--include", f"/{b['dump']}"])
        for was, name_ in names.items():
            engine.command(["run", "--rm", "--network", "none", "--user", "0", "--entrypoint", "mv", *flags, IMAGE, f"/out/{was}", f"/out/{name_}"], timeout=60)
        program(self.mount(target), "folders", *map(str, self.owner()), "mine", timeout=600)
        job["steps"][-1]["text"] = f"Everything is in the folder Restored {stamp}"

    def do_other_back(self, job, place, copy, name):
        """Back to where it was. What is there now is kept until the app runs again, and comes back when it does not."""
        self.step(job, "Reading the copy")
        self.other(name)
        group, now = self.group_of(self.the_book(place, copy), name), self.others
        plan, aside = [], f"{HOME}/backups/before-other-{int(time.time())}"
        for b in group:
            if b["name"] not in now:
                raise No(f"{b['name']} is not on this computer now. Make it again first, or get its files into a folder.")
            if b["dump"]:
                continue  # all of it is in what the database handed over
            here = {f["inside"]: f for f in self.other_folders(engine.inspect(now[b["name"]]["id"]))}
            for f in b["folders"]:
                spot = here.get(f["inside"])
                if not spot:
                    raise No(f"{b['name']} has no folder {f['inside']} any more. Get its files into a folder instead.")
                if os.path.isfile(HOST + spot["source"]):
                    continue  # one single file, such as its settings, stays as the person has it now
                plan.append((b, f, spot["source"]))
        servers = [b for b in group if b["dump"]]
        if any(now[b["name"]]["state"] == "stopped" for b in servers):
            raise No("Its database is stopped. Start it first.")
        files = {b["name"] for b, *_ in plan}
        team = [o for o in now.values() if o["state"] != "stopped" and o["name"] not in {b["name"] for b in servers} - files and (o["name"] in files or o["name"] == name or o.get("helps") == name or o["project"] and o["project"] == now[name]["project"] and not server_kind(o["image"]))]
        os.makedirs(aside, mode=0o700)
        done, loaded = [], []
        try:
            for b in servers:
                self.step(job, f"Keeping the database as it is now, in {b['name']}")
                if not self.ask_server(b["name"], b["server"], f"{aside}/{b['name']}.now"):
                    raise No("The database did not give a copy of how it is now, so nothing was changed.")
            self.step(job, "Stopping it for a moment")
            engine.command(["stop", *(o["id"] for o in team)], timeout=300) if team else None
            for n, (b, f, source) in enumerate(plan):
                self.step(job, f"Putting back the files of {b['name']}")
                os.makedirs(f"{aside}/{n}")
                worked, text = self.move_all(source, f"{aside}/{n}", "cp -a /out/. /aside/")
                if not worked:
                    raise No(f"There was no room to keep the files of now, so nothing was changed. {text[-160:]}")
                done.append((source, n))
                self.fill(job, place, copy, b, f, only(source, "/out", True), "/out")
            for b in servers:
                self.step(job, f"Putting back the database in {b['name']}")
                os.makedirs(f"{aside}/old", exist_ok=True)
                self.put_back(job, place, f"{copy}:/b/still/{b['name']}", "/out", ["-v", f"{aside}/old:/out"], ["--include", f"/{b['dump']}"])
                loaded.append(b)
                self.load_server(b, f"{aside}/old/{b['dump']}")
            self.step(job, "Starting it again")
            self.start_team(team, name)
        except (No, engine.EngineError) as e:
            self.step(job, "Going back to how it was")
            engine.command(["stop", *(o["id"] for o in team)], timeout=300) if team and (done or loaded) else None
            for source, n in done:
                self.move_all(source, f"{aside}/{n}", "find /out -xdev -mindepth 1 -delete; cp -a /aside/. /out/")
            kept = True
            for b in loaded:
                try:
                    self.load_server(b, f"{aside}/{b['name']}.now")
                except No:
                    kept = False
            engine.command(["start", *(o["id"] for o in team)], timeout=300) if team else None
            if not kept:  # never thrown away then
                raise No(f"{e} The database could not be set back by itself. A copy of how it was is in {aside}.") from e
            shutil.rmtree(aside, ignore_errors=True)
            raise
        shutil.rmtree(aside, ignore_errors=True)

    @staticmethod
    def move_all(source, aside, how):
        return engine.command(["run", "--rm", "--network", "none", "--user", "0", "--entrypoint", "sh", *only(source, "/out", True), "-v", f"{aside}:/aside", IMAGE, "-c", how], timeout=3600)

    def start_team(self, team, name):
        if not team:
            return
        worked, text = engine.command(["start", *(o["id"] for o in team)], timeout=300)
        if not worked:
            raise No(f"It does not start with these files. Docker said: {text[-200:]}")
        time.sleep(20)
        for o in team:
            now = engine.inspect(o["id"])
            if not now["State"]["Running"] or now["State"].get("Restarting") or now["RestartCount"] > 2:
                raise No(f"{o['name']} does not start with these files.")

    @staticmethod
    def load_server(b, file):
        """Gives a database server everything from a copy. Anything it does not like counts as a failure."""
        how = {"postgres": READ + 'u=$(v POSTGRES_USER); export PGPASSWORD="$(v POSTGRES_PASSWORD)"; exec psql -q -d template1 -U "${u:-postgres}" -f - 2>&1 >/dev/null',
               "mysql": READ + 'd=mysql; command -v mariadb >/dev/null && d=mariadb; r="$(v MARIADB_ROOT_PASSWORD)"; [ -z "$r" ] && r="$(v MYSQL_ROOT_PASSWORD)"; if [ -n "$r" ]; then MYSQL_PWD="$r" exec $d -uroot; fi; '
                                'u="$(v MARIADB_USER)"; [ -z "$u" ] && u="$(v MYSQL_USER)"; p="$(v MARIADB_PASSWORD)"; [ -z "$p" ] && p="$(v MYSQL_PASSWORD)"; MYSQL_PWD="$p" exec $d "-u$u"',
               "mongo": READ + 'u="$(v MONGO_INITDB_ROOT_USERNAME)"; if [ -n "$u" ]; then exec mongorestore --quiet --drop --archive --authenticationDatabase admin -u "$u" -p "$(v MONGO_INITDB_ROOT_PASSWORD)"; fi; exec mongorestore --quiet --drop --archive'}[b["server"]]
        try:
            with open(file, "rb") as f:
                run = subprocess.run(["docker", "exec", "-i", b["name"], "sh", "-c", how], stdin=f, capture_output=True, timeout=3600)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise No("The database did not take the copy.") from e
        said = (run.stdout + run.stderr).decode(errors="replace")
        wrong = [x for x in said.splitlines() if re.search(r"\b(ERROR|FATAL)\b", x) and not re.search(r"current user cannot be dropped|cannot be dropped because some objects depend on it|role \S+ already exists|cannot drop the currently open database|database \"template1\" already exists", x)]
        if run.returncode or wrong:
            log.warning("Loading the database of %s: %s", b["name"], "\n".join(wrong or [said[-300:]]))
            raise No(f"The database did not take the copy. It said: {(wrong or [said])[0][-160:]}")
