"""Apps that the person added. The helper's part: what the page asks, and what happens around the first start.

anyapp.py makes the description. It is kept in state["mine"] and joins the others in self.apps, so from then on it is an app like every other."""
import contextlib
import io
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import tarfile
import time

from . import anyapp, catalog, engine, others
from .drives import No
from .net import Refused, ask

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
HOST = os.environ.get("HOST_ROOT", "/host")
GROUP = {"id": "mine", "name": "Added by you"}
OURS = {"page", "helper", "files", "names", "family", "vpn", "tunnel", "tunnel-in", "mine", "suggested", "features", "others"}  # these words mean something here already
KEEPS = re.compile(r"/(config|configs|conf|data|appdata|db|database|storage|settings|state|userdata|uploads?)$", re.I)
TEMP = re.compile(r"^/(tmp|run|var/(run|tmp|log|cache|lib/(apt|dpkg|nginx|systemd|php))|proc|sys|dev|root/\.(cache|npm)|usr|etc/(ssl|passwd|group|hosts|resolv|nginx|php|localtime|timezone|s6)|lib|bin|sbin)|/(node_modules|__pycache__|\.cache|cache|logs?|\.next)(/|$)", re.I)
PROGRAM = re.compile(r"\.(php|py|js|mjs|ts|rb|so|jar|dll|go|sh|css)$", re.I)
drafts = {}  # what somebody looked up and did not install yet


class Mine:
    def know_mine(self):
        """Puts the apps that the person added next to those of the App store."""
        for a in [a for a, app in self.apps.items() if app.get("mine")]:
            self.apps.pop(a)
        for a, app in self.state.get("mine", {}).items():
            self.apps[a] = {**app, "id": a, "group": "mine", "plugins": {"list": []}, "guide": guide(a, app)}
        self.order["groups"] = [g for g in self.order["groups"] if g["id"] != "mine"] + ([{**GROUP, "apps": sorted(self.state["mine"], key=lambda a: self.state["mine"][a]["name"].lower())}] if self.state.get("mine") else [])
        anyapp.store.clear()
        anyapp.store.update({a: app for a, app in self.apps.items() if not app.get("mine")})
        self.mine_view = [catalog.client_app(a, self.apps[a]) for a in self.state.get("mine", {})]

    def names_taken(self):
        parts = {p if p == a else f"{a}-{p}" for a, app in self.apps.items() for p in app["services"]}
        return parts | set(self.apps) | OURS | {f"{a}-lock" for a in self.apps} | {x["app"] for x in self.state.get("trash", {}).values()}

    # ---- What the page asks ----

    def op_mine(self, ask_):
        what = ask_.get("what")
        if what == "look":
            return self.mine_look(str(ask_.get("text") or ""))
        if what == "add":
            return self.mine_add(ask_)
        if what == "file":
            return self.mine_file(str(ask_.get("name") or ""))
        if what == "forget":
            a = str(ask_.get("app"))
            if a not in self.state.get("mine", {}) or a in self.state["apps"] or self.in_line(a):
                raise No("Delete the app first. Then it can leave the App store too.")
            self.forget_mine(a)
            return {}
        raise No("Unknown request.")

    def mine_deep(self, key):
        return deep(key)

    def mine_look(self, text):
        if len(text) > 200_000:
            raise No("This text is too long.")
        app_id, app, draft = anyapp.look_up(text, self.names_taken())
        same = {x["name"] for k, x in self.apps.items() if x.get("mine") or k in self.state["apps"]}
        if app["name"] in same:
            app["name"] = next(n for n in (f"{app['name'][:36]} {i}" for i in range(2, 99)) if n not in same)
        for old in [k for k, d in drafts.items() if time.time() - d["when"] > 3600 or len(drafts) > 20]:
            drafts.pop(old, None)
        key = secrets.token_hex(4)
        drafts[key] = {"when": time.time(), "id": app_id, "app": app, **draft}
        there = next((o for o in self.others.values() if others.plain_image(o["image"]) == others.plain_image(app["services"][app_id]["image"])), None)
        return {"draft": key, "name": app["name"], "about": app["about"], "tagline": app["tagline"], "icon": app["icon"], "color": app["color"], "website": app["website"], "download": app["download"], "port": app["port"], "page": bool(app["inside"]),
                "images": [s["image"] for s in app["services"].values()], "parts": len(app["services"]), "folders": [{"n": n, "target": f["target"], "kind": f["kind"], "ro": f["ro"]} for n, f in enumerate(draft["folders"])], "risks": draft["risks"], "notes": draft["notes"],
                "options": app["options"], "known": draft["app_store"], "there": there and there["name"], "signin": app["signin"]}

    def mine_add(self, ask_):
        d = drafts.get(str(ask_.get("draft")))
        if not d:
            raise No("This took too long. Look it up again.")
        if not self.state["settings"]:
            raise No("Finish the first setup page before you install apps.")
        name = " ".join(str(ask_.get("name") or d["app"]["name"]).split())
        if not re.fullmatch(r"[^\r\n<>{}]{1,40}", name):
            raise No("Type a name of at most 40 signs.")
        if d["risks"] and not ask_.get("agree"):
            raise No("Read what this app may do, and tick the box if that is fine with you.")
        for to in (ask_.get("folders") or {}).values() if isinstance(ask_.get("folders"), dict) else ():
            if str(to).startswith("/"):
                self.usable(to)  # not the folders of the system, and not OneClickarr's own
        app = anyapp.placed(d["app"], d["folders"], ask_.get("folders") if isinstance(ask_.get("folders"), dict) else {})
        app["name"], a = name, d["id"]
        if a in self.names_taken():
            a = anyapp.slug(name, self.names_taken())
        app = anyapp.renamed(app, d["id"], a)
        main = app["services"][a]
        for line in str(ask_.get("env") or "").splitlines():
            if line.strip():
                m = re.fullmatch(r"\s*(?:-\s*|-e\s+)?([A-Za-z_][\w.-]*)\s*[=:]\s?(.*)", line)
                if not m:
                    raise No(f"More settings are written like NAME=value, one on each line. This one is not: {line.strip()[:60]}")
                main.setdefault("env", {})[m[1]] = anyapp.quote(m[2].strip().strip("\"'"))
        for n, target in enumerate(t.strip() for t in str(ask_.get("keep") or "").split("\n") if t.strip()):
            if not re.fullmatch(r"/[\w./ -]{1,200}", target) or ".." in target.split("/"):
                raise No(f"A folder inside the app begins with a slash, such as /config. This one does not: {target[:60]}")
            main.setdefault("volumes", []).append("{config}/kept-" + str(n + 1) + f":{target.rstrip('/')}")
        for key, value in (ask_.get("options") or {}).items():
            for o in app["options"]:
                if o["key"] == key and o["type"] == "text":
                    o["default"] = str(value)
        if isinstance(ask_.get("inside"), int) and 1 <= ask_["inside"] <= 65535:
            app["inside"] = ask_["inside"]
        if len(risky(d)) and main.get("host_network"):
            app["port"] = app["inside"]
        app["since"] = int(time.time())
        with self.lock:
            taken = self.ports_taken()
            app["extra_ports"] = [p for p in app.get("extra_ports", []) if p["port"] not in taken and p["port"] != app["port"]]
            if not app["extra_ports"]:
                app.pop("extra_ports")
            self.state.setdefault("mine", {})[a] = app
            self.know_mine()
            self.save()
        try:
            port = ask_.get("port")
            got = self.op_install({"apps": [a], "more": {a: {"options": {k: v for k, v in (ask_.get("options") or {}).items()}, **({"port": port} if isinstance(port, int) and port != app["port"] else {})}}})
        except No:
            self.forget_mine(a)
            raise
        drafts.pop(str(ask_.get("draft")), None)
        return {**got, "app": a}

    def forget_mine(self, a):
        with self.lock:
            self.state.get("mine", {}).pop(a, None)
            self.know_mine()
            self.save()
        engine.command(["network", "rm", catalog.own_net(a)])

    def tidy_mine(self):
        """An app that was deleted, and is not in the trash either, leaves the App store after a day."""
        trash = {x["app"] for x in self.state.get("trash", {}).values()}
        for a, app in list(self.state.get("mine", {}).items()):
            if a not in self.state["apps"] and a not in trash and not self.in_line(a) and time.time() - app.get("since", 0) > 86400:
                self.forget_mine(a)

    # ---- The app file ----

    def mine_file(self, name):
        """A small file that sets an app up the same way somewhere else. Without passwords, folders or addresses of this computer."""
        if name in self.others:
            one = self.others[name]
            about = engine.inspect(one["id"])
            team = [engine.inspect(o["id"]) for o in self.others.values() if o.get("helps") == name]  # its database, not everything that was started together
            looks = others.called(one["name"], one["image"], about["Config"].get("Labels") or {}, one.get("project"))
            app = {"name": looks["title"], "tagline": (looks["text"] or "Shared by a friend")[:60], "icon": looks["icon"], "color": looks["color"], "setup": anyapp.from_container(about, team)}
        elif name in self.apps and (name in self.state["apps"] or self.apps[name].get("mine")):
            if self.brought(name):
                about = engine.inspect(self.container(name))
                app = {**{k: self.apps[name][k] for k in ("name", "tagline", "icon", "color")}, "setup": anyapp.from_container(about)}
            else:
                spec = self.apps[name]
                app = {**{k: spec[k] for k in ("name", "tagline", "about", "icon", "color") if k in spec}, "setup": back_to_setup(name, spec)}
        else:
            raise No("This app is gone.")
        return {"file": json.dumps({"oneclickarr": 1, "app": clean(app, self.private_words())}, indent=1, ensure_ascii=False), "name": app["name"]}

    def private_words(self):
        """What must not leave this computer with an app file."""
        s, login = self.state["settings"] or {}, self.state["login"] or {}
        return [w for w in {login.get("password"), login.get("email"), s.get("host"), s.get("ip"), s.get("data"), self.my_address(), os.uname().nodename} if w and len(str(w)) > 3]

    # ---- Around the first start ----

    def ready_mine(self, job, a):
        """Docker fills a new volume with what the image has in that place, and gives it to the user of the app. Folders get the same here."""
        uid, gid = self.owner()
        base = f"{HOME}/config/{a}"
        for f in self.apps[a].get("files", []):
            path = os.path.join(base, f["path"])
            if not os.path.exists(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as out:
                    out.write(f["text"])
                os.chown(path, uid, gid)
        for spec in self.apps[a]["services"].values():
            want = []
            for v in spec.get("volumes", []):
                source, target = v.split(":")[:2]
                path = os.path.join(base, source.removeprefix("{config}/").replace("{lb}", "{"))
                if source.startswith("{config}/") and not os.path.isfile(path) and not (os.path.isdir(path) and os.listdir(path)):
                    want.append((path, target.replace("{lb}", "{")))
            if want:
                self.fill_folders(spec, want, (uid, gid))

    def fill_folders(self, spec, want, owner):
        worked, cid = engine.command(["create", "--network", "none", "--entrypoint", "/none", spec["image"]], timeout=60)
        cid = cid.split()[-1] if worked and cid else None
        try:
            image = (engine.inspect(cid)["Config"] if cid else {}) or {}
            user = str(spec.get("user") or image.get("User") or "")
            if "{uid}" in user or any("{uid}" in v for v in (spec.get("env") or {}).values()):
                who = owner
            else:
                who = self.user_in(cid, user) if cid else owner
            for path, target in want:
                os.makedirs(path, exist_ok=True)
                os.chown(path, *who)
                os.chmod(path, 0o755)
                if cid and copy_out(cid, target, path) and "{uid}" in user:  # it runs as the person, whatever the image thought
                    for at, folders, files in os.walk(path):
                        for n in [at, *(os.path.join(at, x) for x in folders + files)]:
                            os.lchown(n, *who)
        finally:
            if cid:
                engine.command(["rm", "-fv", cid])

    @staticmethod
    def user_in(cid, user):
        """'node' -> (1000, 1000), as the image has it."""
        name, _, group = user.partition(":")
        if not name or name in ("0", "root"):
            return 0, 0
        if name.isdigit() and (group.isdigit() or not group):
            return int(name), int(group or 0)
        lines = (read_out(cid, "/etc/passwd") or "").splitlines()
        row = next((x.split(":") for x in lines if x.startswith(f"{name}:") or name.isdigit() and x.split(":")[2:3] == [name]), None)
        return (int(row[2]), int(group) if group.isdigit() else int(row[3])) if row and len(row) > 3 else (0, 0)

    def learn_mine(self, job, a):
        """Finds out where the page of a new app is, and whether it keeps something in a place that would be lost."""
        name = self.apps[a]["name"]
        self.step(job, f"Getting to know {name}")
        found = self.find_door(a)
        if found is None and self.falls_over(a):  # the only thing OneClickarr adds that an app could mind
            app = self.state["mine"][a]
            if any(s.get("trusts", True) for s in app["services"].values()) and self.seal_on():
                for s in app["services"].values():
                    s["trusts"] = False
                self.change_mine(a)
                found = self.find_door(a)
                if found is None:
                    for s in app["services"].values():
                        s.pop("trusts", None)
                    self.change_mine(a)
        app = self.state["mine"][a]
        if found == "none":
            app.update(no_page=True)
            app.pop("answers", None)
            self.change_mine(a, False)
            app.pop("unsure", None)
        elif found and found != (app["inside"], bool(app.get("https"))):
            app["inside"] = found[0]
            app["https"] = found[1]
            if app["services"][a].get("host_network"):
                app["port"] = found[0]
                self.state["apps"][a]["port"] = found[0]
            self.change_mine(a)
            self.wait_for(a, 60)
        if found:
            self.keep_more(job, a)

    def change_mine(self, a, again=True):
        with self.lock:
            self.know_mine()
            self.save()
        self.write_compose()
        if again:
            self.up([a])

    def falls_over(self, a):
        c = engine.mine(engine.containers()).get((a, a))
        return bool(c) and (c["State"] in ("restarting", "exited", "dead") or engine.inspect(c["Id"]).get("RestartCount", 0) > 0)

    def find_door(self, a, seconds=100):
        """(port inside, https) of its page. "none": it runs, and has no page. None: it does not run."""
        app, began, quiet = self.apps[a], time.time(), 0
        at = self.box().address(a)[0]
        while time.time() - began < seconds:
            try:
                state = engine.inspect(f"oneclickarr-{a}")["State"]
            except engine.EngineError:
                return None
            if state["Restarting"] or not state["Running"]:
                quiet += 1
                if quiet > 6:
                    return None
                time.sleep(2)
                continue
            for port in dict.fromkeys([app["inside"], *listening(state["Pid"], app["services"][a].get("host_network"))]):
                if port != app["inside"] and time.time() - began < 25 and app["port"]:
                    continue  # the one that the setup names gets time to come up first
                for safe in ((True, False) if port in (443, 8443, 9443) else (False, True)):
                    if speaks(at, port, safe):
                        return port, safe
            if time.time() - began > 60 and app.get("unsure") and not listening(state["Pid"], app["services"][a].get("host_network")) and state["Running"] and not self.falls_over(a):
                return "none"
            time.sleep(2)
        return "none" if app.get("unsure") and not self.falls_over(a) and not listening(engine.inspect(f"oneclickarr-{a}")["State"]["Pid"], False) else None

    def keep_more(self, job, a):
        """Did it write settings or a database into a place that is thrown away with the next update? Then that place is kept from now on."""
        app, changed = self.state["mine"][a], False
        for part, spec in app["services"].items():
            where = f"oneclickarr-{a}" if part == a else f"oneclickarr-{a}-{part}"
            try:
                new = engine.call("GET", f"/containers/{where}/changes") or []
            except engine.EngineError:
                continue
            kept = [v.split(":")[1].rstrip("/") for v in spec.get("volumes", [])]
            if any(v.startswith("{config}") for v in spec.get("volumes", [])):
                continue  # whoever made the setup knew what has to be kept
            for path in worth_keeping([c["Path"] for c in new if c["Kind"] != 2], kept):
                sub = anyapp._sub(path, "", {v.split(":")[0].removeprefix("{config}/") for v in spec.get("volumes", [])}, "" if part == a else part)
                self.step(job, f"Keeping what {app['name']} saves in {path}")
                to = f"{HOME}/config/{a}/{sub}"
                engine.command(["stop", where], timeout=60)
                os.makedirs(to, exist_ok=True)
                if not copy_out(where, path, to) or any(PROGRAM.search(f) for _, _, files in os.walk(to) for f in files):
                    shutil.rmtree(to, ignore_errors=True)  # made here a moment ago. What belongs to the app itself has to change with its updates
                    engine.command(["start", where], timeout=60)
                    continue
                spec.setdefault("volumes", []).append("{config}/" + sub + f":{path}")
                changed = True
        if changed:
            self.change_mine(a)
            self.wait_for(a, 90)


def risky(d):
    return d.get("risks") or []


def deep(key):
    """Could this app take over the whole computer? A device can be the disk itself, and the network of the computer has doors that are only meant for the computer."""
    return any(r["key"] in ("privileged", "deep", "docker", "look", "device", "network") for r in risky(drafts.get(str(key), {})))


def worth_keeping(paths, kept):
    """The folders in a list of changed files that hold settings or data."""
    out = []
    for p in sorted(paths):
        if TEMP.search(p) or any(p == k or p.startswith(k + "/") for k in kept + out):
            continue
        if re.search(r"\.(db|db3|sqlite3?|sqlite-wal|mdb|realm)$", p, re.I):
            top = os.path.dirname(p)
            while top.count("/") > 1 and KEEPS.search(os.path.dirname(top)):
                top = os.path.dirname(top)
            if top.count("/") >= 1 and top not in ("/", "/app", "/opt", "/srv", "/home", "/root", "/usr/src/app") and not any(k.startswith(top + "/") for k in kept):
                out.append(top)
        elif KEEPS.search(p) and p.count("/") <= 3 and any(x.startswith(p + "/") for x in paths) and not any(k.startswith(p + "/") for k in kept):
            out.append(p)
    return out


def read_out(cid, path):
    got = subprocess.run(["docker", "cp", "-L", f"{cid}:{path}", "-"], capture_output=True, timeout=60)
    if got.returncode:
        return None
    with tarfile.open(fileobj=io.BytesIO(got.stdout)) as tar:
        one = next((m for m in tar if m.isfile()), None)
        return tar.extractfile(one).read().decode("utf-8", errors="replace") if one else None


def copy_out(cid, source, to):
    """The content of a folder in a container, with its owners. False when it is not there."""
    with subprocess.Popen(["docker", "cp", f"{cid}:{source}/.", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as run:
        try:
            with tarfile.open(fileobj=run.stdout, mode="r|") as tar:
                tar.extractall(to, filter=lambda m, at: m if not m.isdev() and tarfile.tar_filter(m, at) else None, numeric_owner=True)
        except (tarfile.TarError, OSError):
            run.kill()
            return False
    return run.returncode == 0


def listening(pid, whole):
    """The ports that the programs in a container listen on, without those that only it can reach itself. whole: it has the network of the computer, so this can't be told."""
    out = set()
    if whole or not pid:
        return []
    for name in ("tcp", "tcp6"):
        with contextlib.suppress(OSError, ValueError, IndexError), open(f"{HOST}/proc/{pid}/net/{name}", encoding="ascii") as f:
            for line in list(f)[1:]:
                bits = line.split()
                at, _, port = bits[1].rpartition(":")
                if bits[3] == "0A" and at not in ("0100007F", "0B00007F", "00000000000000000000000001000000"):
                    out.add(int(port, 16))
    out -= others.NOT_WEB
    return sorted(out, key=lambda p: (others.USUAL.index(p) if p in others.USUAL else 99, p))


def speaks(host, port, safe):
    try:
        got = ask(f"{'https' if safe else 'http'}://{host}:{port}/", timeout=5, ok=False, headers={"Accept": "text/html,*/*"})
    except (Refused, OSError, ValueError):
        return False
    return not (got.status == 400 and re.search(r"https|ssl|tls", got.body[:2000], re.I))


def back_to_setup(a, app):
    """The setup of an app that OneClickarr made, like in a Docker Compose file."""
    out, given = {}, {o["key"]: str(o.get("default", "")) for o in app.get("options", [])}
    words = {"login.user": "admin", "login.password": "change-me-login", "login.email": "admin@example.com", "uid": "1000", "gid": "1000", "timezone": "", "host": "localhost", "port": str(app.get("port")), "lb": "{"}

    def plain(text):
        """The values that belong to this computer turn into what a setup on a website would say."""
        return re.sub(r"\{([a-z0-9_]+(?:\.\w+)?)\}", lambda m: words[m[1]] if m[1] in words else f"change-me-{m[1][7:]}" if m[1].startswith("secret.") else given.get(m[1][7:], "") if m[1].startswith("option.") else "", str(text))
    for part, s in app["services"].items():
        volumes = []
        for v in s.get("volumes", []):
            source, target, *how = v.split(":")
            volumes.append({"type": "bind", "source": source.replace("{config}", "./config").replace("{data}", "./data") if source.startswith(("{", "/var/run/docker.sock", "/proc", "/sys")) else "./folder", "target": target.replace("{lb}", "{"), "read_only": how == ["ro"]})
        name = (s.get("called") or [part])[0]
        out[name] = {"image": s["image"], "environment": {k: plain(v) for k, v in s.get("env", {}).items()}, "volumes": volumes, "ports": [{"target": app["inside"], "published": str(app["port"]), "protocol": "tcp"}, *({"target": p.get("inside", p["port"]), "published": str(p["port"]), "protocol": p.get("kind", "tcp")} for p in app.get("extra_ports", []))] if part == a and isinstance(app.get("inside"), int) else [],
                     **{k: s[k] for k in ("command", "entrypoint", "user", "cap_add", "cap_drop", "devices", "init", "privileged", "shm_size", "healthcheck", "tmpfs") if k in s}, **({"network_mode": "host"} if s.get("host_network") else {})}
        out[name].update({k: json.loads(plain(json.dumps(out[name][k]))) for k in ("command", "entrypoint", "healthcheck", "user") if k in out[name]})
    return out


def clean(app, private):
    """Takes out what belongs to this person: passwords, their folders, names and addresses. A password that two parts share stays the same word in both, so that they still fit together."""
    words, envs = {}, [s.get("environment") or {} for s in app["setup"].values()]

    def stands_for(value):
        if value.startswith("change-me"):
            return value
        return words.setdefault(value, f"change-me-{len(words) + 1}")
    for env in envs:
        for k, v in env.items():
            if v and anyapp.SECRET.search(k) and not anyapp.NOT_SECRET.search(k) and not k.upper().endswith("_FILE"):
                stands_for(str(v))
            for m in re.finditer(r"://[^/\s:@]*:([^/\s@]+)@", str(v)):
                stands_for(m[1])

    def hidden(text):
        for old in sorted(words, key=len, reverse=True):
            text = words[old] if text == old else re.sub(rf"(?<=[:=]){re.escape(old)}(?=@|&|$)", lambda _, old=old: words[old], text) if len(old) < 6 else text.replace(old, words[old])
        return text
    mine = lambda text: any(str(w).lower() in text.lower() for w in private) or re.search(r"(?<![\d.])(?!0\.0\.0\.0|127\.|255\.)(\d{1,3}\.){3}\d{1,3}(?![\d.])", text) or re.search(r"[\w.+-]+@(?!example\.)[\w-]+\.[a-z]{2,}", re.sub(r"://\S+", "", text), re.I)  # noqa: E731
    for s in app["setup"].values():
        env = s.get("environment") or {}
        env.pop("TZ", None)  # it says where somebody lives
        for k, v in list(env.items()):
            v = hidden(str(v))
            own = re.search(r"(USER(_?NAME)?|E?MAIL|LOGIN)$", k, re.I) and not anyapp.STORE.search(k)
            env[k] = "" if own and v not in ("admin", "admin@example.com") or anyapp.NOT_SECRET.search(k) and re.search(r"KEY|TOKEN|SECRET|PASS|CLAIM|WEBHOOK|AUTH", k, re.I) or mine(v) else v
        for v in s.get("volumes") or []:
            source = str(v.get("source") or "")
            if source and not source.startswith("./") and not source.startswith(("/var/run/docker.sock", "/run/docker.sock", "/dev/", "/proc", "/sys", "/etc/localtime")):
                v["source"] = "./" + (re.sub(r"[^A-Za-z0-9._-]", "-", v["target"].rstrip("/").rsplit("/", 1)[-1]) or "data")
        for key in ("command", "entrypoint", "healthcheck"):
            if key in s:
                s[key] = anyapp._map(s[key], hidden)
                if mine(json.dumps(s[key])):
                    s.pop(key)
        s.pop("container_name", None)
        s.pop("hostname", None)
    return app


def guide(a, app):
    """Every app has a guide, also one that nobody wrote a guide for."""
    parts, name = len(app["services"]), app["name"]
    main = app["services"][a]
    where = [(v.split(":")[1], v.split(":")[0]) for s in app["services"].values() for v in s.get("volumes", []) if v.startswith(("{data}", "/", "@"))]
    about = [] if app["about"].startswith("You added ") else [app["about"] if app["about"].endswith((".", "!", "?")) else app["about"] + "."]
    lines = ["# Start here", "## What it does", *about, f"You added {name} yourself. OneClickarr looks after it like after every other app: updates, copies, the page here and **Fix it**.", "## First start"]
    if app.get("no_page"):
        lines += [f"{name} has no page of its own. It works in the background, and [its log](page:app/{a}/log) shows what it does."]
    elif app["signin"] == "login":
        lines += [f"1. [Open {name}](app:/).", "2. Sign in with your app login. OneClickarr gave it to this app at the start.", "3. If it does not take that login, look on its website for the first name and password."]
    else:
        lines += [f"1. [Open {name}](app:/).", "2. Many apps ask you to make an account the first time. Some have a first name and password, which their website tells.", f"3. Is there nothing yet? Some need a minute at the first start. [Its log](page:app/{a}/log) shows how far it is."]
    lines += ["## Where its things are", f"- Its settings are in `config/{a}` in the folder of OneClickarr. They are in your backups."]
    lines += [f"- `{t}` inside the app is {'your ' + s.removeprefix('{data}/').removeprefix('media/').replace('tv', 'shows') if s.startswith('{data}') else '`' + s + '` on this computer'}." for t, s in where if "docker.sock" not in s and "/proc" not in s and "/sys" not in s][:8]
    lines += ["# Do more with it", "## Change something", f"Open its [Settings](page:app/{a}/settings). There are the port and everything that its setup lets you choose. The explanations are on [its website]({app['website']})."]
    if app.get("options"):
        lines += ["The settings have the same names as on its website, for example `" + "`, `".join(o["label"] for o in app["options"][:3]) + "`."]
    lines += ["## Updates", f"{name} is updated like your other apps. " + (f"It always takes the version `{main['image'].rsplit(':', 1)[-1]}`." if "@" not in main["image"] and main["image"].rsplit(":", 1)[-1] not in ("latest", "stable", "release") else "If a new version does not work, OneClickarr goes back to the one before."),
              "## Give it to a friend", f"Open the menu behind the three dots on [its page](page:app/{a}) and choose **App file**. Your friend pastes it under **Add any app**. There are no passwords or addresses of yours in it.",
              "## Show a number on your Status page", f"Open [its page](page:app/{a}) and choose **Pick a number**. OneClickarr looks what the app offers, and you choose what you want to see."]
    lines += ["# When you need help", "## If something goes wrong", f"- **It does not open.** Press **Fix it** behind the three dots on [its page](page:app/{a}).",
              "- **It does not take a setting.** Compare how its website writes it. Capital letters count.", *([f"- **It has {parts} parts.** The log of each part can be chosen at the top of the log."] if parts > 1 else []), ""]
    return "\n".join(lines) + "\n" + catalog.more_help({**app, "id": a}, [])
