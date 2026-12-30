"""Fix it, the part for apps that don't run: finds the cause, repairs just that, and only makes an app anew when nothing else helped.

The order never changes: 1. look for the cause, 2. repair it, 3. take back the change it began with, 4. make the app anew around its
settings. What touches files needs a checked copy first, and goes back when it did not help. Films, music, photos and books are never touched.
"""
import calendar
import contextlib
import glob
import json
import logging
import os
import re
import shutil
import tarfile
import time
from xml.sax.saxutils import escape

from . import catalog, connect, cures, engine, heal, outside
from .care import GB
from .drives import No

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
HOST = os.environ.get("HOST_ROOT", "/host")
RECENT = 14 * 86400  # a change this old can still be the reason

# What a log or Docker says when an app can't start, and what that means. The order is the order of the repairs.
SIGNS = [
    ("space", r"no space left on device|disk (is )?full|SQLITE_FULL|database or disk is full|ENOSPC|(not enough|insufficient) (free )?(disk )?space", "It has no room to write."),
    ("image", r"no such image|manifest unknown|layer does not exist|unable to find image|image .* not found|failed to register layer|input/output error.*overlay|content digest .* not found", "Its program is not whole on this computer."),
    ("chip", r"exec format error", "Its program does not fit the processor."),
    ("network", r"network \S+ not found|network .* has active endpoints|could not find.* network|address already allocated|endpoint with name .* already exists", "Its network was gone."),
    ("name", r"container name .* is already in use", "A leftover of it was in the way."),
    ("mount", r"not a directory: unknown: are you trying to mount|bind source path does not exist|error mounting .*(not a directory|no such file)|failed to mount", "A file it needs was missing."),
    ("device", r"error gathering device information|no such file or directory.*/dev/|/dev/\S+.*no such (file|device)|nvidia-container-cli|could not select device driver", "It looked for a part of the computer that is not there."),
    ("port", r"address already in use|EADDRINUSE|port is already allocated|bind: .*in use|failed to bind", "Another program uses its port."),
    ("rights", r"permission denied|EACCES|access to the path .* is denied|read-only file system|EROFS|operation not permitted|not writable|attempt to write a readonly database|unable to open database file", "It may not write in one of its folders."),
    ("left", r"already running|another instance|lock file .* already exists|could not (lock|acquire lock)|pid file|is locked by|database is locked|SQLITE_BUSY", "A program that did not stop well had left a mark behind."),
    ("queue", r"bad file format reading the append only file|wrong signature trying to load DB|short read or OOM loading DB|unrecoverable error reading the append only|error reading the RDB", "Its list of waiting jobs is damaged."),
    ("settings", r"root element is missing|unexpected end of (file|json)|invalid (yaml|json|xml|configuration)|(yaml|json|toml|xml)\S*( parse| syntax|:).*(error|line)|error (parsing|loading|reading) .*(config|settings)|failed to (parse|load|read) .*(config|settings)|hexadecimal value 0x00", "Its settings can't be read."),
    ("wal", r"could not locate a valid checkpoint record|invalid (primary )?checkpoint record|could not open file \"pg_(wal|logical)|invalid resource manager ID in checkpoint", "Its database was cut off while it was writing."),
    ("broken", r"database disk image is malformed|file is not a database|SQLITE_CORRUPT|SQLITE_NOTADB|invalid page in block|could not read block|malformed database schema", "Its database is damaged."),
    ("password", r"password authentication failed for user|access denied for user", "Its database did not take its password."),
    ("newer", r"database files are incompatible with server|created by a (newer|later) version|newer than (this|the (current|application|supported))|downgrade is not supported|downgrading is not supported|unsupported (database|schema) version|can't downgrade|client version [\d.]+ is too old", "Its data was made by another version."),
    ("plugin", r"(error|fail|exception)\w*.*\bplugin\b|\bplugin\b.*(error|fail|exception|malfunction)", "One of its plugins stops it."),
    ("memory", r"out of memory|OutOfMemory|cannot allocate memory|heap out of memory|ENOMEM", "This computer had no memory left for it."),
    ("six", r"address family not supported", "It wants the newer kind of address (IPv6), and this computer has that switched off."),
]
MOVING = re.compile(r"(?<!slot )migrat|upgrading (the )?(database|schema)|updating (the )?database|rebuilding|re-?indexing|vacuum|applying .*(update|patch)|running .*upgrade", re.I)
WORDS = {k: w for k, _, w in SIGNS}


def signs(text):
    """What the last part of a log points to: [(key, words)], the newest first."""
    out = []
    for line in reversed(text.splitlines()[-200:]):
        for key, pattern, words in SIGNS:
            if key not in [k for k, _ in out] and re.search(pattern, line, re.I):
                out.append((key, words))
    return out


class Stuck(Exception):
    """The cause is known, and only the person can do something about it."""

# Some images keep the database in another folder than PGDATA says, so it is looked for: the one that this version made
RESETWAL = """d="$PGDATA"; v=$(pg_resetwal --version | sed 's/.* \\([0-9]*\\).*/\\1/')
if [ ! -f "$d/global/pg_control" ]; then d=$(find /var/lib/postgresql /config /bitnami -maxdepth 6 -name PG_VERSION 2>/dev/null | while read -r f; do [ -f "${f%/*}/global/pg_control" ] && [ "$(cat "$f")" = "$v" ] && echo "${f%/*}"; done | head -n 1); fi
[ -n "$d" ] || { echo "no database found"; exit 1; }
who=$(stat -c %u:%g "$d"); as=$(command -v gosu || command -v su-exec)
rm -f "$d/postmaster.pid"; exec $as "$who" pg_resetwal -f "$d" && exit 0"""


class Repair:
    """The part of the helper that gets an app going again."""

    def causes(self, a, case):
        """{key: line of the log or None} of everything that looks wrong with an app that does not work."""
        out = {}
        texts = [case.get("docker", "")]
        for (app, _), c in engine.mine().items():
            if app == a:
                with contextlib.suppress(engine.EngineError, KeyError, ValueError):
                    if engine.inspect(c["Id"])["State"].get("OOMKilled"):
                        out["memory"] = None
                    texts.append(self.last_run(c["Id"]))
        for text in texts:
            for line in text.splitlines()[-200:]:
                for key, pattern, _ in SIGNS:
                    if re.search(pattern, line, re.I):
                        out[key] = line.strip()[-240:]
        if self.brought(a):
            return out
        top = f"{HOME}/config/{a}"
        with contextlib.suppress(OSError):
            at = outside.statvfs(HOME)
            if at.f_bavail * at.f_frsize < 0.3 * GB:
                out["space"] = None
        own = self.state["apps"][a]
        if own.get("port") and not self.goes(a) and self.ports_taken(but=(a,)).get(own["port"]):
            out["port"] = None
        if any(not engine.image_id(i) for p, i in self.images(a).items() if p in catalog.parts_of(self.apps[a], own)):
            out["image"] = None
        if "rights" not in case["done"] and any(heal.strange(top_, self.owner()[0]) for top_, person in self.config_tops(a) if person):
            out["rights"] = out.get("rights")
        if "settings" not in case["done"] and heal.ill(top, lambda path: heal.spare(path, top, [*self.own_copies(a), *self.spares(a)])):
            out["settings"] = out.get("settings")
        if "broken" not in case["done"] and any(heal.well(p) is False for p in heal.files(top) if heal.BASE.search(p)):
            out["broken"] = out.get("broken")
        return out

    def goes(self, a):
        return any(c["State"] == "running" for (app, part), c in engine.mine().items() if app == a)

    def own_copies(self, a):
        """The copies of its settings that OneClickarr made before updates and repairs, the newest first."""
        return sorted((p for p in glob.glob(f"{HOME}/backups/*.tgz") if re.fullmatch(rf"(fix-)?{re.escape(a)}-\d{{8}}-\d{{6}}\.tgz", os.path.basename(p))), key=os.path.getmtime, reverse=True)

    def stop_app(self, a):
        for (app, _), c in engine.mine().items():
            if app == a and c["State"] in ("running", "restarting", "paused"):
                engine.command(["stop", c["Id"]], timeout=90)

    def keep_safe(self, job, a, case):
        """A copy of its settings before a repair changes any of them. It is read again afterwards, and without it nothing is changed."""
        self.stop_app(a)
        if case.get("safe"):
            return
        name, top = self.apps[a]["name"], f"{HOME}/config/{a}"
        from .helper import SKIP_BACKUP
        left_out = lambda t: None if t.name.split("/")[-1] in SKIP_BACKUP or not (t.isreg() or t.isdir() or t.issym()) else t  # noqa: E731
        size = 0
        for here, folders, names in os.walk(top):
            folders[:] = [f for f in folders if f not in SKIP_BACKUP]
            for n in names:
                with contextlib.suppress(OSError):
                    size += os.lstat(os.path.join(here, n)).st_size
        at = outside.statvfs(HOME)
        if at.f_bavail * at.f_frsize < size * 0.8 + 0.2 * GB:
            raise Stuck(f"{name} can be repaired, but there is no room for a copy of its settings first ({size / GB:.1f} GB), and without one OneClickarr changes nothing. Make some room, then press Fix it again.")
        self.step(job, f"Saving a copy of {name} first")
        path = f"{HOME}/backups/fix-{a}-{time.strftime('%Y%m%d-%H%M%S')}.tgz"
        count = []
        try:
            with tarfile.open(path + ".new", "w:gz", compresslevel=3) as tar:
                tar.add(top, arcname=a, filter=lambda t: left_out(t) and (count.append(1) or t))
            os.chmod(path + ".new", 0o600)
            with tarfile.open(path + ".new") as tar:
                seen = 0
                for m in tar:
                    seen += 1
                    if m.isreg():
                        f = tar.extractfile(m)
                        while f.read(1 << 20):
                            pass
            if seen != len(count):
                raise OSError("it is not whole")
            os.replace(path + ".new", path)
        except (OSError, tarfile.TarError, EOFError) as e:
            with contextlib.suppress(OSError):
                os.unlink(path + ".new")
            raise Stuck(f"The copy of {name}'s settings could not be made ({e}), so OneClickarr changed nothing. The disk may be failing or full.") from e
        case["safe"] = path
        for old in [p for p in self.own_copies(a) if os.path.basename(p).startswith("fix-")][2:]:
            os.unlink(old)

    # ---- The repairs. Each says in words what it did, or None when there was nothing to do. ----

    def cure_space(self, job, a, case):
        at = outside.statvfs(HOME)
        free, need = at.f_bavail * at.f_frsize, self.apps[a].get("room", 0.5) * GB  # room: some don't even start with less
        if free > max(GB, need):
            return None  # it is about a drive with media, which is looked at later
        self.step(job, "Making room")
        got = heal.old_logs(f"{HOME}/config") + self.drop_old_programs()
        if free + got < need:
            raise Stuck(f"Only {(free + got) / GB:.1f} GB is free where your apps keep their settings, and {f'{self.apps[a]["name"]} does not start with less than {need / GB:.0f} GB' if need > GB else 'no app can work without room'}. Delete something there first. Files, What takes up space shows where to look.")
        return f"The disk was full. {got / GB:.1f} GB of old logs and old versions of apps are gone now." if got else None

    @staticmethod
    def drop_old_programs():
        """Old versions of apps that OneClickarr kept to go back to. Only when the disk is full."""
        before = outside.statvfs(HOME)
        for image in engine.call("GET", "/images/json"):
            for tag in image.get("RepoTags") or []:
                if tag.startswith("oneclickarr-kept/"):
                    engine.command(["rmi", tag])  # Docker refuses this for one that is in use
        after = outside.statvfs(HOME)
        return max(0, after.f_bavail - before.f_bavail) * after.f_frsize

    def cure_image(self, job, a, case):
        self.can_fetch(a)
        if case["why"].get("image"):  # it is there, but damaged
            self.cure_fresh(job, a, case)
            for image in self.images(a).values():
                engine.command(["rmi", image])
        self.fetch(job, a)
        case["fresh"] = True
        return "Its program was not whole on this computer. It was downloaded again."

    def can_fetch(self, a):
        """Nothing is thrown away before it is sure that it can be downloaded again."""
        try:
            for image in self.images(a).values():
                engine.call("GET", f"/distribution/{image}/json", timeout=20)
        except engine.EngineError as e:
            log.info("%s can't be downloaded: %s", a, e)
            raise No(f"{self.apps[a]['name']} has to be downloaded again, and the place where apps come from does not answer.") from e

    def cure_chip(self, job, a, case):
        here = engine.call("GET", "/version").get("Arch")
        made = {engine.call("GET", f"/images/{i}/json").get("Architecture") for i in self.images(a).values() if engine.image_id(i)}
        if made - {here}:
            raise Stuck(f"{self.apps[a]['name']} is not made for the processor of this computer ({here}).")
        case["why"]["image"] = "again"
        return self.cure_image(job, a, case)

    def cure_fresh(self, job, a, case):
        for (app, _), c in engine.mine().items():
            if app == a:
                engine.command(["rm", "-f", c["Id"]], timeout=90)
        return None if case.get("fresh") else case.update(fresh=True) or "What Docker had around it was not right any more. It was made anew, with the same settings."

    def cure_name(self, job, a, case):
        for c in engine.containers():
            called = (c.get("Names") or ["/"])[0].lstrip("/")
            if re.fullmatch(rf"([0-9a-f]{{12}}_)?oneclickarr-{re.escape(a)}(-[\w-]+)?", called):
                if not (c.get("Labels") or {}).get(engine.LABEL):
                    raise Stuck(f"There is another container called {called}, which OneClickarr did not make. Rename or remove it, then press Fix it again.")
                engine.command(["rm", "-f", c["Id"]], timeout=90)
        return "A leftover of an earlier try was in the way. It is gone."

    def cure_mount(self, job, a, case):
        """Docker makes an empty folder when a file it should hand in is missing. Then the file can never be written."""
        self.stop_app(a)
        for spec in self.apps[a]["services"].values():
            for v in spec.get("volumes", []):
                here = v.split(":")[0].replace("{config}", f"{HOME}/config/{a}")
                if here.startswith(HOME) and os.path.splitext(here)[1] and os.path.isdir(here) and not os.listdir(here):
                    os.rmdir(here)
        self.own_files(a)
        connect.prepare(a, self.box())
        return self.cure_fresh(job, a, case)

    def cure_port(self, job, a, case):
        own, name = self.state["apps"][a], self.apps[a]["name"]
        taken = self.ports_taken(but=(a,))
        other = taken.get(own.get("port"))
        if other:
            old, new = own["port"], self.pick_port(a, None, taken)
            with self.lock:
                own["port"] = new
                self.save()
            if a in connect.PREPARE:
                connect.PREPARE[a](self.box())
            self.write_compose()
            case["fresh"] = True
            return f"Its port {old} is used by {other}, so {name} moved to port {new}. The Open button and your other apps know that already."
        asked = {int(x) for x in re.findall(r":(\d{2,5})\b", " ".join(filter(None, [case["why"].get("port"), case.get("docker")])))}
        for port in sorted(asked):
            if port in taken:
                raise Stuck(f"{name} needs port {port}, and that is used by {taken[port]}. Stop that first, then press Fix it again.")
        return self.cure_left(job, a, case)

    def config_tops(self, a):
        """The folders with its settings: [(path, does the app use them as the person, and not as a user of its own?)]"""
        out = []
        for s in self.apps[a]["services"].values():
            person = "{uid}" in str(s.get("user", "")) or "PUID" in json.dumps(s.get("environment", ""))
            for v in s.get("volumes", []):
                top = v.split(":")[0].replace("{config}", f"{HOME}/config/{a}")
                if v.startswith("{config}") and os.path.isdir(top):
                    out.append((top, person))
        return out

    def cure_rights(self, job, a, case):
        self.stop_app(a)
        count = sum(heal.give_back(top, *(self.owner() if person else (None, None))) for top, person in self.config_tops(a))
        return f"{count} of its files belonged to another user, so it could not use them. They belong to it again." if count else None

    def cure_left(self, job, a, case):
        self.stop_app(a)
        marks = heal.leftovers(f"{HOME}/config/{a}")
        for m in marks:
            with contextlib.suppress(OSError):
                os.unlink(m)
        return "It had not stopped well the last time and thought it was still running. That mark is gone." if marks else None

    def cure_queue(self, job, a, case):
        self.keep_safe(job, a, case)
        gone = 0
        for p in heal.files(f"{HOME}/config/{a}", 3):
            if p.endswith((".rdb", ".aof")) or os.path.basename(os.path.dirname(p)) == "appendonlydir":
                os.replace(p, f"{p}.damaged")
                gone += 1
        case["changed"] = case["changed"] or gone > 0
        return "Its list of waiting jobs was damaged, so it starts with an empty one. Nothing of yours is in there." if gone else None

    def cure_settings(self, job, a, case):
        top, said, fresh = f"{HOME}/config/{a}", [], []
        spare = lambda path: heal.spare(path, top, [*(t for t in self.own_copies(a) if t != case.get("safe")), *self.spares(a)])  # noqa: E731
        bad = heal.ill(top, spare)
        if not bad:
            return None
        self.keep_safe(job, a, case)
        self.step(job, "Repairing its settings")
        for path in bad:
            name = os.path.basename(path)
            when = next((when for when, read in spare(path) if heal.old_one(path, read)), None)
            if when:
                said.append(f"Its settings file {name} was damaged. The one from {heal.when_text(when)} is back in place.")
            elif name == "config.xml" and a in connect.ARR and self.state["apps"][a].get("key"):
                own = self.state["apps"][a]
                with open(path + ".new", "w", encoding="utf-8") as f:
                    f.write(f"<Config>\n  <Port>{self.apps[a]['port']}</Port>\n  <BindAddress>*</BindAddress>\n  <ApiKey>{escape(own['key'])}</ApiKey>\n  <AuthenticationMethod>Forms</AuthenticationMethod>\n  <AuthenticationRequired>Enabled</AuthenticationRequired>\n  <Branch>main</Branch>\n  <LogLevel>info</LogLevel>\n</Config>\n")
                heal.trade(path + ".new", path)
                said.append(f"Its settings file {name} was damaged and is written anew. Your library and your lists are not in this file, so nothing is missing.")
            else:
                os.replace(path, f"{path}.damaged")
                fresh.append(path)
            case["changed"] = True
        connect.prepare(a, self.box())
        for path in fresh:
            who = "OneClickarr wrote it again, the way it was after the installation" if os.path.exists(path) else f"{self.apps[a]['name']} writes a new one"
            said.append(f"Its settings file {os.path.basename(path)} was damaged, and there is no older copy. {who}. What you had changed in this file yourself is missing.")
        return " ".join(said)

    def cure_broken(self, job, a, case):
        top, said = f"{HOME}/config/{a}", []
        self.stop_app(a)
        bad = [p for p in heal.files(top) if heal.BASE.search(p) and heal.well(p) is False]
        if not bad:
            return None
        self.keep_safe(job, a, case)
        self.step(job, "Repairing its database")
        for path in bad:
            done = heal.heal_base(path, heal.spare(path, top, [*(t for t in self.own_copies(a) if t != case["safe"]), *self.spares(a)]))
            if done:
                case["changed"] = True
                said.append(done)
        return " ".join(said) or None

    def database_of(self, a, kind):
        """The container with the database of an app: (container, its settings)."""
        for (app, _), c in engine.mine().items():
            if app == a:
                about = engine.inspect(c["Id"])
                env = dict(e.partition("=")[::2] for e in about["Config"].get("Env") or [])
                if kind in env:
                    return c, env, about["Config"]["Image"]
        return None, {}, None

    def cure_wal(self, job, a, case):
        c, env, image = self.database_of(a, "PGDATA")
        if not c:
            return None
        self.keep_safe(job, a, case)
        self.step(job, "Repairing its database")
        worked, text = engine.command(["run", "--rm", "--network", "none", "--volumes-from", c["Id"], "-e", "PGDATA", "--entrypoint", "sh", image, "-c", RESETWAL], timeout=300, env={"PGDATA": env["PGDATA"]})
        if not worked:
            log.warning("pg_resetwal: %s", text[-300:])
            return None
        case.update(changed=True, reindex=True)
        return "Its database was cut off while it was writing, for example by a power cut. It is whole again. At most the last few seconds before that are missing."

    def cure_password(self, job, a, case):
        name = self.apps[a]["name"]
        c, env, _ = self.database_of(a, "PGDATA")
        if c:
            who = re.search(r'for user "?([\w.@-]+)', case["why"].get("password") or "")
            user, password = env.get("POSTGRES_USER", "postgres"), env["POSTGRES_PASSWORD"]
            other, secret = who[1] if who else user, password
            if a == "nextcloud" and other != user:
                with contextlib.suppress(OSError), open(f"{HOME}/config/nextcloud/config/config.php", encoding="utf-8") as f:
                    got = re.search(r"'dbpassword' => '((?:[^'\\]|\\.)*)'", f.read())
                    secret = re.sub(r"\\(.)", r"\1", got[1]) if got else password
            engine.command(["start", c["Id"]])
            self.step(job, f"Telling the database of {name} its password again")
            for _ in range(10):
                worked, text = engine.command(["exec", "-i", "-e", "WHO", "-e", "SECRET", c["Id"], "sh", "-c", r'''exec psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "${POSTGRES_DB:-$POSTGRES_USER}" -v who="$WHO" -v secret="$SECRET"'''], timeout=30, text="ALTER ROLE :\"who\" PASSWORD :'secret';\n", env={"WHO": other, "SECRET": secret})
                if worked:
                    return "Its database did not take its password any more. They know each other again."
                time.sleep(2)
            log.warning("password of %s: %s", a, text[-200:])
            return None
        c, env, image = self.database_of(a, "MARIADB_PASSWORD")
        if not c:
            return None
        self.step(job, f"Telling the database of {name} its password again")
        self.stop_app(a)
        spot = f"oneclickarr-{a}-key"
        engine.command(["rm", "-f", spot])
        worked, text = engine.command(["run", "-d", "--name", spot, "--network", "none", "--volumes-from", c["Id"], "-e", "WHO", "-e", "SECRET", "--entrypoint", "docker-entrypoint.sh", image, "mariadbd", "--skip-grant-tables", "--skip-networking"], timeout=60, env={"WHO": env["MARIADB_USER"], "SECRET": env["MARIADB_PASSWORD"]})
        try:
            for _ in range(20 if worked else 0):
                time.sleep(2)
                worked, text = engine.command(["exec", "-i", spot, "sh", "-c", 'exec mariadb -e "FLUSH PRIVILEGES; ALTER USER \'$WHO\'@\'%\' IDENTIFIED BY \'$SECRET\'; FLUSH PRIVILEGES;"'], timeout=30)
                if worked:
                    return "Its database did not take its password any more. They know each other again."
        finally:
            engine.command(["stop", spot], timeout=60)
            engine.command(["rm", "-f", spot])
        return None

    def cure_newer(self, job, a, case):
        old = {p: engine.image_id(i) for p, i in self.images(a).items()}
        self.state["apps"][a].pop("images", None)
        self.fetch(job, a)
        if old == {p: engine.image_id(i) for p, i in self.images(a).items()}:
            return None
        self.write_compose()
        case["fresh"] = True
        return "Its data was already made for a newer version, so it got the newest one."

    def cure_plugin(self, job, a, case):
        """The plugin that the log names is put aside, and comes back with one press on the Plugins page."""
        if a != "jellyfin":
            return None
        top, line, moved = f"{HOME}/config/jellyfin/config/plugins", case["why"].get("plugin") or "", []
        for folder in sorted(glob.glob(f"{top}/*/")):
            name = os.path.basename(folder.rstrip("/"))
            plain = name.rsplit("_", 1)[0]
            if name != "configurations" and re.search(re.escape(plain).replace(r"\ ", r"[ .]?"), line, re.I):
                self.keep_safe(job, a, case)
                aside = f"{HOME}/config/jellyfin/config/plugins-aside"
                os.makedirs(aside, exist_ok=True)
                shutil.move(folder.rstrip("/"), f"{aside}/{name}-{int(time.time())}")
                moved.append(plain)
        case["changed"] = case["changed"] or bool(moved)
        return f"Its plugin {', '.join(moved)} stopped it, so that one is switched off. You can add it again on the Plugins page." if moved else None

    def cure_memory(self, job, a, case):
        with open("/proc/meminfo", encoding="ascii") as f:
            free = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in f}["MemAvailable"]
        self.stop_app(a)
        return "This computer had no memory left for it, so it was stopped. " + ("If this happens again, stop an app you don't need." if free > GB else f"Only {free / GB:.1f} GB is free now as well. Stop an app you don't need, or it will happen again.")

    # ---- The way through ----

    def go_again(self, job, a, case, seconds=150):
        """Starts it and waits. Keeps what Docker says when it can't."""
        name, case["docker"] = self.apps[a]["name"], ""
        self.step(job, f"Starting {name}")
        try:
            if self.brought(a):
                self.power_there(a, "start")
            else:
                self.own_folders(a)
                self.write_compose()
                self.up([a], fresh=case.pop("fresh", False))
        except (No, engine.EngineError) as e:
            case["docker"] = str(e)
            job["steps"][-1]["state"] = "failed"
            return False
        if self.wait_unless(a, seconds) or self.still_moving(job, a):
            return True
        job["steps"][-1]["state"] = "failed"
        return False

    def wait_unless(self, a, seconds):
        """Waits for an answer, but not any longer when it falls over again and again."""
        end = time.time() + seconds
        while time.time() < end:
            if self.wait_for(a, 8):
                return True
            for (app, _), c in engine.mine().items():
                if app == a and not self.brought(a):
                    with contextlib.suppress(engine.EngineError):
                        now = engine.inspect(c["Id"])
                        if now.get("RestartCount", 0) >= 3 or now["State"]["Status"] in ("exited", "dead"):
                            return False
        return False

    def still_moving(self, job, a, most=900):
        """After an update some apps rewrite their database, which may take long. Stopping them then is what does the damage. Waits, and says whether it answers."""
        def busy():
            parts = [c for (app, _), c in engine.mine().items() if app == a]
            with contextlib.suppress(engine.EngineError):
                if any(c["State"] != "running" or engine.inspect(c["Id"]).get("RestartCount") for c in parts):
                    return False  # one that falls over is not at work
                for c in parts:
                    lines = [x for x in self.last_run(c["Id"]).splitlines() if x.strip()][-12:]
                    if any(MOVING.search(x) for x in lines) and not re.search(r"\b(fatal|unhandled|panic|exiting|aborted)\b", " ".join(lines[-3:]), re.I):
                        return True
            return False
        if not busy():
            return False
        self.step(job, f"{self.apps[a]['name']} is working on its database. This can take a while, and nothing should disturb it")
        end = time.time() + most
        while time.time() < end:
            if self.wait_for(a, 20):
                return True
            if not busy():
                return self.wait_for(a, 60)
        return False

    def cure_six(self, job, a, case):
        if not os.path.exists(f"{HOST}/proc/1/net/if_inet6"):
            raise Stuck(f"{self.apps[a]['name']} wants the newer kind of address (IPv6) to exist, and this computer has it switched off for good. Nothing of yours is damaged. Look in the settings of your system for ipv6.disable=1 and take that out, then restart the computer.")
        return False

    CURES = {"six": cure_six, "space": cure_space, "image": cure_image, "chip": cure_chip, "network": cure_fresh, "name": cure_name, "mount": cure_mount, "device": cure_fresh, "port": cure_port, "rights": cure_rights, "left": cure_left, "queue": cure_queue,
             "settings": cure_settings, "wal": cure_wal, "broken": cure_broken, "password": cure_password, "newer": cure_newer, "plugin": cure_plugin, "memory": cure_memory}

    def start_it(self, job, a, parts):
        """Gets an app going that does not. Says whether it answers in the end."""
        name, own, there = self.apps[a]["name"], self.state["apps"][a], self.brought(a)
        case = {"done": set(), "why": {}, "docker": "", "safe": None, "changed": False}
        missing = not there and [p for p in catalog.parts_of(self.apps[a], own) if p not in parts]
        stopped = [p for p, c in parts.items() if c["State"] in ("exited", "created", "dead", "paused")]
        began = "was stopped" if stopped else "was missing" if missing else "ran, but did not answer"
        if not stopped and not missing and self.still_moving(job, a):
            self.found(job, f"{name} was working on its database. It is ready now.")
            return True
        if not stopped and not missing and self.still_young(parts):
            self.step(job, f"{name} started a moment ago. Giving it time")
            if self.wait_unless(a, 150):
                self.found(job, f"{name} was still starting. It is ready now.")
                return True
        try:
            self.step(job, f"Finding out why {name} does not work")
            said = self.cure(job, a, case) if not there else None
            if said is None:
                said = self.usual(job, a, case, began, stopped or missing, parts)
            if said is None and not there:
                said = self.back_before(job, a, case) or self.anew(job, a, case)
        except Stuck as e:
            self.put_back_safe(job, a, case)
            self.found(job, str(e), "open")
            return False
        if said is None:
            self.put_back_safe(job, a, case)
            self.give_up(job, a, case)
            return False
        self.found(job, said, "fixed")
        if case["changed"] and case["safe"]:
            job["undo"] = {"kind": "fixed", "app": a, "copy": case["safe"]}
        if case.get("reindex"):
            c, env, _ = self.database_of(a, "PGDATA")
            engine.command(["exec", c["Id"], "sh", "-c", 'psql -U "$POSTGRES_USER" -d "${POSTGRES_DB:-$POSTGRES_USER}" -c "REINDEX DATABASE"'], timeout=600)
        return True

    @staticmethod
    def still_young(parts):
        for c in parts.values():
            with contextlib.suppress(engine.EngineError, KeyError, ValueError):
                now = engine.inspect(c["Id"])
                if not now.get("RestartCount") and now["State"]["Status"] == "running" and time.time() - calendar.timegm(time.strptime(now["State"]["StartedAt"][:19], "%Y-%m-%dT%H:%M:%S")) < 120:
                    continue
            return False
        return bool(parts)

    def cure(self, job, a, case):
        """One cause after the other. Each repair is tried on its own, and what the app says then leads to the next one."""
        told = []
        for _ in range(8):
            case["why"] = {**self.causes(a, case)}
            key = next((k for k, _, _ in SIGNS if k in case["why"] and k not in case["done"]), None)
            if not key:
                return None
            case["done"].add(key)
            try:
                said = self.CURES[key](self, job, a, case)
            except (No, engine.EngineError, connect.Snag, OSError) as e:
                log.warning("Repairing %s (%s): %s", a, key, e)
                job["steps"][-1]["state"] = "failed"
                case["docker"] = str(e)
                said = None
            if said is None:
                continue
            told.append(said)
            if self.go_again(job, a, case):
                return " ".join(told)
            case["told"] = told
        return None

    def usual(self, job, a, case, began, down, parts):
        """Starting it again is all that most apps need."""
        name = self.apps[a]["name"]
        for how in ("start", "fresh") if down else ("again", "fresh"):
            if how == "fresh":
                if self.brought(a):
                    break  # how it is made is up to the person
                case["fresh"] = True
            elif how == "again":
                self.step(job, f"Starting {name} again")
                if self.brought(a):
                    with contextlib.suppress(No):
                        self.power_there(a, "restart")
                else:
                    self.stop_app(a)
            if self.go_again(job, a, case):
                return f"{name} {began}. It works again."
            said = None if self.brought(a) else self.cure(job, a, case)  # now it had the chance to say what is wrong
            if said:
                return said
        return None

    def back_before(self, job, a, case):
        """Did it begin after a change? Options and plugins go back by themselves, because nothing gets lost with them. So does an update that is so new that nothing was done since."""
        entries = self.read_history()
        for n in range(len(entries) - 1, -1, -1):
            e, u = entries[n], entries[n].get("undo") or {}
            if time.time() - e["when"] > RECENT:
                break
            if u.get("app") != a or e.get("undone") or not e["ok"]:
                continue
            if u["kind"] == "change" and self.can_undo(e, entries[:n:-1]) is None:
                own = self.state["apps"][a]
                now = {"options": dict(own.get("options", {})), "secrets": {k: own.get("secrets", {}).get(k) for k in u["secrets"]}, "port": own["port"], "via": own.get("vpn", True)}
                self.step(job, f"Taking back the last change: {e['title']}")
                with contextlib.suppress(No, engine.EngineError):
                    self.do_change(job, a, u["options"], u["secrets"], own["port"] if self.ports_taken(but=(a,)).get(u["port"]) else u["port"], u["vpn"])
                    job.pop("undo", None)
                    self.undone(e)
                    return f"It stopped working after a change: {e['title']}. That is taken back, and it works again."
                with self.lock:
                    own.update(options=now["options"], port=now["port"], vpn=now["via"])
                    own.setdefault("secrets", {}).update(now["secrets"])
                    self.save()
                job.pop("undo", None)
            elif u["kind"] == "update" and time.time() - e["when"] < 7200 and self.can_undo(e, entries[:n:-1]) is None:
                self.keep_safe(job, a, case)
                with contextlib.suppress(No, engine.EngineError):
                    self.do_old_version(job, a, u["images"], u["copy"])
                    self.undone(e)
                    return f"It stopped working after its update. The version from before is back, with its settings. {self.apps[a]['name']} is updated again when there is a better one."
                case["changed"] = True
            break
        return None

    def anew(self, job, a, case):
        """The last step: everything of it is made anew, and only its settings stay. They were copied before."""
        name = self.apps[a]["name"]
        self.keep_safe(job, a, case)
        self.step(job, f"Making {name} anew. Its settings, accounts and library stay")
        for (app, _), c in engine.mine().items():
            if app == a:
                engine.command(["rm", "-f", c["Id"]], timeout=90)
        try:
            self.can_fetch(a)
            for image in self.images(a).values():
                engine.command(["rmi", image])
            self.fetch(job, a)
        except (No, engine.EngineError) as e:
            job["steps"][-1]["state"] = "failed"
            case["docker"] = str(e)
        if self.go_again(job, a, case, 240):
            return f"{name} was made anew. Its settings, accounts and library are the same as before."
        return None

    def put_back_safe(self, job, a, case):
        """A repair that did not help must not leave anything behind."""
        if case["changed"] and case["safe"]:
            self.step(job, "Putting its settings back the way they were")
            self.stop_app(a)
            with contextlib.suppress(No):
                self.swap_config(a, case["safe"])
                case["changed"] = False
            with contextlib.suppress(No, engine.EngineError):
                self.up([a])

    def silent(self, a, text="It started, but does not answer yet."):
        """What to say when an app was started and does not answer."""
        seen = []
        with contextlib.suppress(engine.EngineError, KeyError):
            seen = [words for (app, _), c in engine.mine().items() if app == a for _, words in signs(self.last_run(c["Id"]))[:1]]
        return f"{text} {seen[0]} Press Fix it." if seen else f"{text} Its log says why."

    def give_up(self, job, a, case):
        """Says what is known, and offers what only the person can decide, because something could get lost with it."""
        name, text = self.apps[a]["name"], ""
        for (app, _), c in engine.mine().items():
            if app == a:
                bad = [line for line in self.last_run(c["Id"]).splitlines() if re.search(r"\b(error|fatal|fail(ed)?|panic|exception)\b", line, re.I)]
                text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", next((b for b in reversed(bad) if signs(b)), bad[-1])).strip()[-240:] if bad else text
        text = text or case.get("docker", "")[-240:]
        why = " ".join(WORDS[k] for k, _, _ in SIGNS if k in case["why"]) or "It does not say why."
        self.found(job, f"{name} still does not answer. {why}" + (f" It says: {self.hide(a, text)}" if text else ""), "open")
        if self.brought(a):
            return
        entries = self.read_history()
        for n in range(len(entries) - 1, -1, -1):
            e = entries[n]
            if (e.get("undo") or {}).get("kind") == "update" and e["undo"].get("app") == a and time.time() - e["when"] < RECENT and self.can_undo(e, entries[:n:-1]) is None:
                self.offer(job, f"Its last update was on {heal.when_text(e['when'])}. You can go back to the version from before. What was changed in {name} since then is missing afterwards.", "Go back to that version", a, "version", e["id"])
                break
        self.offer_copy(job, a, case.get("safe"))
        if self.state.get("backups"):
            with self.lock:
                job["found"].append({"text": f"Your backup has older settings of {name}. Choose a day there and put {name} back.", "state": "offer", "button": "Open Backups", "to": "#/backups"})
        self.offer(job, f"{name} can start from the beginning, with empty settings. The old ones go to the trash, so they are not lost. Your films, music and photos stay where they are.", "Start from the beginning", a, "new", "")

    def offer_copy(self, job, a, but=None):
        name, copy = self.apps[a]["name"], next((p for p in self.own_copies(a) if p != but and not os.path.basename(p).startswith("fix-")), None)
        if copy:
            self.offer(job, f"There is a copy of its settings from {heal.when_text(os.path.getmtime(copy))}. What was changed in {name} since then is missing afterwards.", "Use this copy", a, "copy", os.path.basename(copy))

    def offer(self, job, text, button, a, how, which):
        with self.lock:
            job["found"].append({"text": text, "state": "offer", "button": button, "ask": {"app": a, "how": how, "id": which}})

    # ---- What the person decides ----

    def do_offer(self, job, a, how, which):
        name = self.apps[a]["name"]
        if (a, how) in cures.YES:
            self.found(job, cures.YES[a, how](self.box()), "fixed")
            return
        if how == "version":
            entries = self.read_history()
            at = next((n for n, e in enumerate(entries) if e["id"] == which), None)
            why = "It is not in the history any more." if at is None else self.can_undo(entries[at], entries[:at:-1])
            if why:
                raise No("This can't be done any more." if why == "no" else why)
            self.do_old_version(job, a, entries[at]["undo"]["images"], entries[at]["undo"]["copy"])
            self.undone(entries[at])
        elif how == "copy":
            path = f"{HOME}/backups/{os.path.basename(which)}"
            if path not in self.own_copies(a):
                raise No("This copy is not there any more.")
            self.do_before_fix(job, a, path)
        elif how == "new":
            self.step(job, f"Putting the old settings of {name} into the trash")
            self.stop_app(a)
            for (app, _), c in engine.mine().items():
                if app == a:
                    engine.command(["rm", "-f", c["Id"]], timeout=90)
            self.into_trash(job, a, dict(self.state["apps"][a]))
            job.pop("undo", None)
            with self.lock:
                own = self.state["apps"][a]
                for k in ("secrets", "told", "single", "tagged", "rules", "watched", "mailed", "images", "links"):
                    own.pop(k, None)
                self.own_secrets(a)
                self.save()
            self.own_folders(a)
            connect.prepare(a, self.box())
            self.write_compose()
            self.up([a], fresh=True)
            self.step(job, f"Waiting for {name} to answer")
            if not self.wait_for(a):
                raise No(f"{name} does not even start with empty settings, so the reason is not in them. Its log says more.")
            self.found(job, f"{name} works, with new settings. The old ones are in the trash, under Settings.", "fixed")
        else:
            raise No("OneClickarr does not know this way.")
        self.do_connect(job, [a])

    def do_before_fix(self, job, a, copy):
        """Settings from a copy, and back again when it does not start with them."""
        name, case = self.apps[a]["name"], {"done": set(), "why": {}, "docker": "", "safe": None, "changed": False}
        hold = f"{copy}.keep"
        os.link(copy, hold)  # making a new copy may drop the oldest one
        try:
            self.keep_safe(job, a, case)
        except Stuck as e:
            raise No(str(e)) from None
        finally:
            os.replace(hold, copy)
        self.step(job, f"Putting back the settings of {name}")
        self.swap_config(a, copy)
        case["changed"] = True
        if not self.go_again(job, a, case):
            self.put_back_safe(job, a, case)
            raise No(f"{name} does not start with these settings either, so nothing was changed.")
        job["undo"] = {"kind": "fixed", "app": a, "copy": case["safe"]}
