"""Nothing is lost at once: what happened and how to undo it, the trash for deleted apps, and the monthly test of the backup."""
import contextlib
import json
import logging
import os
import re
import secrets
import shutil
import tarfile
import time

from . import catalog, engine, safe
from .care import TITLES
from .drives import No

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
PAST = f"{HOME}/helper/history.json"
TRASH = f"{HOME}/trash"
TRIAL = f"{HOME}/backups/trial"
WEEK = 7 * 86400


class Keep:
    """The part of the helper that remembers."""

    # ---- History ----

    def read_history(self):
        try:
            with open(PAST, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []

    def write_history(self, entries):
        safe.write(PAST, json.dumps(entries))

    def note(self, title, undo=None, ok=True, error=None):
        if not self.care("history")["on"]:
            return
        with self.lock:
            self.write_history([*self.read_history(), {"id": secrets.token_hex(5), "when": int(time.time()), "title": title, "ok": ok, "error": error, "undo": undo, **({"by": self.who_acts()} if self.who_acts() else {})}][-300:])

    def can_undo(self, e, later):
        """Why something can't be undone any more, or None when it can. later: what happened after it, newest first."""
        u = e.get("undo")
        if not u or e.get("undone") or not e["ok"]:
            return "no"
        a = u.get("app")
        if a and a not in self.apps:
            return "no"
        name, here = a and self.apps[a]["name"], a in self.state["apps"]
        newer = next((x for x in later if a and (x.get("undo") or {}).get("app") == a and not x.get("undone") and x["ok"]), None)
        if newer and u["kind"] in ("change", "update", "remove", "delete", "install", "bring"):
            return f"Undo the newer change of {name} first."
        if u["kind"] in ("remove", "delete") and here:
            return f"{name} is installed again."
        if u["kind"] in ("change", "update", "plugin", "install", "bring", "before", "fixed") and not here:
            return f"{name} is not installed any more."
        if u["kind"] == "delete" and u["trash"] not in self.state.get("trash", {}):
            return "It is not in the trash any more."
        if u["kind"] == "update" and not all(engine.image_id(i) for i in u["images"].values() if i):
            return "The old version is not on this computer any more."
        if u["kind"] == "before" and not os.path.isdir(u["copy"]) or u["kind"] in ("update", "fixed") and not os.path.isfile(u["copy"]):
            return "The copy of its old settings is not there any more."
        return None

    def op_history(self, ask_):
        what, entries = ask_.get("what"), self.read_history()
        if what == "clear":
            with self.lock:
                self.write_history([])
            return {}
        if what == "undo":
            at = next((n for n, e in enumerate(entries) if e["id"] == ask_.get("id")), None)
            if at is None:
                raise No("This is not in the history any more.")
            e = entries[at]
            why = self.can_undo(e, entries[:at:-1])
            if why:
                raise No("This can't be undone." if why == "no" else why)
            return self.undo(e)
        out = []
        for n, e in enumerate(entries):
            why = self.can_undo(e, entries[:n:-1])
            u = e.get("undo") or {}
            out.append({**{k: e.get(k) for k in ("id", "when", "title", "ok", "error", "undone", "by")}, "kind": u.get("kind"), "app": u.get("app"), "can": why is None, "why": None if why == "no" else why})
        return {"entries": out[::-1]}

    def undone(self, e):
        with self.lock:
            entries = self.read_history()
            for x in entries:
                if x["id"] == e["id"]:
                    x["undone"] = int(time.time())
            self.write_history(entries)

    def undo(self, e):
        u, a = e["undo"], e["undo"].get("app")
        name = a and self.apps[a]["name"]
        if a and any(j["state"] in ("waiting", "running") and a in j["apps"] for j in self.jobs):
            raise No(f"{name} is busy. Try again in a moment.")
        if u["kind"] == "care":
            self.set_care(u["part"], {**self.care(u["part"]), **u["values"]})
            self.undone(e)
            return {"said": f"{TITLES[u['part']]} is the way it was before."}
        if u["kind"] == "settings":
            got = self.op_setup(u["values"])
            self.undone(e)
            return got
        if a == "immich" and u["kind"] in ("update", "fixed") and self.photos_since(u["copy"], u.get("photos")):
            raise No("Photos came or went since then. The older Immich would not know about that, so going back is not possible any more. All your photos stay the way they are.")
        works = {
            "install": lambda job: self.do_remove(job, a),
            "bring": lambda job: self.do_let_go(job, a),
            "fixed": lambda job: self.do_before_fix(job, a, u["copy"]),
            "before": lambda job: self.do_before(job, a, u["copy"]),
            "change": lambda job: self.do_change(job, a, u["options"], u["secrets"], u["port"], u["vpn"]),
            "remove": lambda job: self.do_install(job, {a: self.free_port(a, u["own"])}),
            "delete": lambda job: self.do_restore(job, u["trash"]),
            "update": lambda job: self.do_old_version(job, a, u["images"], u["copy"]),
            "plugin": lambda job: self.do_plugin(job, a, next(p for p in self.apps[a]["plugins"]["list"] if p["id"] == u["plugin"]), not u["on"]),
        }
        if u["kind"] == "install":
            self.not_needed(a)

        def work(job):
            job.pop("undo", None)
            works[u["kind"]](job)
            job.pop("undo", None)  # undoing is not undone, the button for the thing itself is still there
            job.pop("undos", None)
            self.undone(e)
        return {"job": self.queue(f"Undoing: {e['title']}", work, [a])}

    def free_port(self, a, own):
        """The app with the port it had, or with another one when that is taken now."""
        return {**own, "off": False, "snags": [], "port": self.pick_port(a, None, self.ports_taken()) if own.get("port") and own["port"] in self.ports_taken() else own.get("port")}

    def do_old_version(self, job, a, images, copy):
        name = self.apps[a]["name"]
        self.step(job, f"Saving a copy of {name} as it is now")
        for (app, _), c in engine.mine().items():
            if app == a:
                engine.command(["stop", c["Id"]], timeout=90)
        now = {part: c["ImageID"] for (app, part), c in engine.mine().items() if app == a}
        hold = f"{copy}.keep"  # back_up only keeps the newest two
        os.link(copy, hold)
        try:
            self.back_up(a)
            os.replace(hold, copy)
        finally:
            with contextlib.suppress(OSError):
                os.unlink(hold)
        self.step(job, f"Going back to the {name} from before")
        with self.lock:
            self.state["apps"][a]["bad"] = sorted({i for i in now.values() if i not in images.values()})  # so the next night does not bring it again
        if not self.go_back(a, images, copy):
            raise No(f"The old {name} runs, but does not answer yet. Its log says why.")
        self.save()

    # ---- The settings folder of an app, exchanged as a whole ----

    def swap_config(self, a, copy):
        """Puts the settings of a copy in place. What a copy leaves out, such as downloaded pictures, stays."""
        from .helper import SKIP_BACKUP
        here, aside = f"{HOME}/config/{a}", f"{HOME}/config/.{a}-aside"
        shutil.rmtree(aside, ignore_errors=True)
        if os.path.isdir(here):
            os.rename(here, aside)
        try:
            with tarfile.open(copy) as tar:
                tar.extractall(f"{HOME}/config", filter="fully_trusted")  # made by this program a moment ago
        except (OSError, tarfile.TarError):
            shutil.rmtree(here, ignore_errors=True)
            if os.path.isdir(aside):
                os.rename(aside, here)
            raise No("The copy of the old settings can't be read, so nothing was changed.") from None
        for top, folders, _ in os.walk(aside):
            for name in list(folders):
                if name in SKIP_BACKUP:
                    folders.remove(name)
                    target = here + os.path.join(top, name)[len(aside):]
                    if os.path.isdir(os.path.dirname(target)) and not os.path.lexists(target):
                        os.rename(os.path.join(top, name), target)
        shutil.rmtree(aside, ignore_errors=True)

    # ---- Trash ----

    def into_trash(self, job, a, own):
        """Keeps a deleted app for a while: its settings, saved copies and how it was set up."""
        t = f"{a}-{time.strftime('%Y%m%d-%H%M%S')}"
        os.makedirs(f"{TRASH}/{t}", mode=0o700)
        os.chmod(TRASH, 0o700)
        config = f"{HOME}/config/{a}"
        shutil.rmtree(f"{HOME}/backups/spare/{a}", ignore_errors=True)  # they would be put into another app of the same name
        if os.path.isdir(config):
            os.rename(config, f"{TRASH}/{t}/config")
        for f in os.listdir(f"{HOME}/backups"):
            if re.fullmatch("(fix-)?" + re.escape(a) + r"-\d{8}-\d{6}\.tgz", f):
                os.rename(f"{HOME}/backups/{f}", f"{TRASH}/{t}/{f}")
        web = None
        if self.apps[a].get("set_aside"):
            web = self.set_aside(self.state["settings"]["data"], self.apps[a]["set_aside"])
        with self.lock:
            self.state.setdefault("trash", {})[t] = {"app": a, "when": int(time.time()), "own": own and {k: v for k, v in own.items() if k != "checked"}, "remembered": self.state.get("remembered", {}).get(a), "aside": web}
            self.save()
        job["undo"] = {"kind": "delete", "app": a, "trash": t}
        return t

    def trash_view(self):
        days = self.care("trash")["days"]
        return [{"id": t, "app": x["app"], "when": x["when"], "until": x["when"] + days * 86400} for t, x in sorted(self.state.get("trash", {}).items(), key=lambda i: -i[1]["when"]) if x["app"] in self.apps]

    def op_trash(self, ask_):
        t = ask_.get("id")
        x = self.state.get("trash", {}).get(t) if isinstance(t, str) else None
        if not x:
            raise No("This is not in the trash any more.")
        a = x["app"]
        if ask_.get("what") != "restore":
            raise No("Unknown request.")
        if a in self.state["apps"]:
            raise No(f"{self.apps[a]['name']} is installed again. Delete that one first, then bring this one back.")
        coming = {o for j in self.jobs if j["state"] in ("waiting", "running") for o in j["apps"]}
        for one_of in self.apps[a].get("needs", []):  # what it can't do without comes back first
            if any(o in self.state["apps"] or o in coming for o in one_of):
                continue
            first = max((i for i, one in self.state["trash"].items() if one["app"] in one_of), key=lambda i: self.state["trash"][i]["when"], default=None)
            if not first:
                raise No(f"{self.apps[a]['name']} needs {' or '.join(self.apps[o]['name'] for o in one_of)}. Install that first, then bring this one back.")
            self.op_trash({"id": first, "what": "restore"})
        return {"job": self.queue(f"Bringing back {self.apps[a]['name']}", lambda job: self.do_restore(job, t), [a])}

    def do_restore(self, job, t):
        x = self.state.get("trash", {}).get(t)
        if not x:
            raise No("This is not in the trash any more.")
        a, here = x["app"], f"{HOME}/config/{x['app']}"
        if a in self.state["apps"]:
            raise No(f"{self.apps[a]['name']} is installed again.")
        self.step(job, "Taking it out of the trash")
        if os.path.isdir(here):  # left over from an installation in between
            os.rename(here, f"{TRASH}/{t}/replaced-{int(time.time())}")
        if os.path.isdir(f"{TRASH}/{t}/config"):
            os.rename(f"{TRASH}/{t}/config", here)
        if x.get("aside"):
            spot = self.apps[a]["set_aside"]
            self.in_folder(self.state["settings"]["data"], f"[ -d {x['aside']} ] || exit 0; [ -z \"$(ls -A {spot} 2>/dev/null)\" ] || exit 1; rmdir {spot} 2>/dev/null; mv {x['aside']} {spot}")
        with self.lock:
            if x.get("remembered"):
                self.state.setdefault("remembered", {})[a] = x["remembered"]
        try:
            (x["own"] or {}).pop("checked", None)  # who was taken out in the meantime must not come back with it
            self.do_install(job, {a: self.free_port(a, x["own"] or {"port": self.apps[a].get("port"), "options": {}, "vpn": True, "secrets": {**self.own_secrets(a)}, "since": int(time.time())})})
        except (No, engine.EngineError):
            if a not in self.state["apps"]:  # it could not even be started, for example without internet
                os.makedirs(f"{TRASH}/{t}", exist_ok=True)
                if os.path.isdir(here):
                    os.rename(here, f"{TRASH}/{t}/config")
                raise
            self.out_of_trash(t)
            raise
        self.out_of_trash(t)

    def out_of_trash(self, t):
        shutil.rmtree(f"{TRASH}/{t}", ignore_errors=True)
        with self.lock:
            self.state.get("trash", {}).pop(t, None)
            self.save()

    def op_shred(self, ask_):
        """Deletes something in the trash for good. The page asks for the password first."""
        t = str(ask_.get("trash"))
        x = self.state.get("trash", {}).get(t)
        if not x:
            raise No("This is not in the trash any more.")
        self.out_of_trash(t)
        self.note(f"Deleted {self.apps[x['app']]['name']} from the trash for good" if x["app"] in self.apps else "Emptied the trash")
        return {}

    def empty_old(self):
        """Once an hour: what waited long enough."""
        now, days = time.time(), self.care("trash")["days"]
        for t, x in list(self.state.get("trash", {}).items()):
            if now - x["when"] > days * 86400:
                log.info("%s leaves the trash", t)
                self.out_of_trash(t)
        old = {i for e in self.read_history() if now - e["when"] > WEEK and (e.get("undo") or {}).get("kind") == "update" for i in e["undo"]["images"].values() if i}
        fresh = {i for e in self.read_history() if now - e["when"] <= WEEK and (e.get("undo") or {}).get("kind") == "update" for i in e["undo"]["images"].values() if i}
        for image in engine.call("GET", "/images/json"):
            for tag in image.get("RepoTags") or []:
                if re.fullmatch(r"oneclickarr-kept/[\w.-]+:undo[0-9a-f]*", tag) and (image["Id"] in old or image["Id"] not in fresh):
                    engine.command(["rmi", tag])

    def keep_old(self, job, a, before, copy, photos=None):
        """After an update that worked: the old version stays for a week, so one press goes back to it."""
        for part, image in before.items():
            if image:
                engine.command(["tag", image, f"oneclickarr-kept/{a}-{part}:undo{image.split(':')[-1][:12]}"])
        job.setdefault("undos", []).append((f"Updating {self.apps[a]['name']}", {"kind": "update", "app": a, "images": before, "copy": copy, **({"photos": photos} if photos is not None else {})}))

    # ---- Is the backup any good? ----

    def trial_due(self):
        now = self.clock()
        if not self.care("trial")["on"] or not 9 <= now.hour < 21 or self.busy_now() or self.out_since:
            return
        for b, back in list(self.state.get("backups", {}).items()):
            t = back.get("trial") or {}
            if not back.get("good") or self.plugged.get(b) is False or time.time() - t.get("when", back["good"]["when"] - 29.5 * 86400) < (30 if t.get("ok") is not None else 1) * 86400:
                continue
            if not t and time.time() - back.get("since", 0) < 2 * 86400:
                continue
            self.queue("Testing your backup", lambda job, b=b: self.do_trial(job, b))
            return

    def backup_trial(self, ask_):
        self.the_backup(ask_)
        if self.saving:
            raise No("A backup is being made just now. Try it again when that is done.")
        return {"job": self.queue("Testing your backup", lambda job: self.do_trial(job, ask_["id"]))}

    def do_trial(self, job, b):
        """Brings one app back from the backup into a corner of its own, starts it there and asks whether it answers."""
        back = self.state["backups"][b]
        last = (back.get("trial") or {}).get("app")
        self.step(job, "Reading a part of the backup")
        try:
            worked, text = self.restic(back["place"], ["check", "--read-data-subset", "300M"], timeout=3600)
            copies = [c for c in self.copies(back["place"]) if "settings" in c["parts"]]
        except (No, engine.EngineError) as e:
            self.tried_it(b, None, f"The backup could not be tested, because {back['place']['name']} was not reached. {e}")
            raise
        if not worked:
            from .backup import explain
            damaged = any(w in text.lower() for w in ("damaged", "does not match", "ciphertext verification", "invalid data", "contains errors", "missing"))
            self.tried_it(b, False if damaged else None, "Parts of the backup are damaged. Is the disk getting old? Use another place for your backups." if damaged else explain(text, back["place"]))
            raise No(back["trial"]["text"])
        if not copies:
            self.tried_it(b, None, "There is no finished copy in it yet.")
            raise No(back["trial"]["text"])
        old = self.old_state(back["place"], copies[0]["parts"]["settings"])
        fit = [a for a, own in sorted(old["apps"].items()) if a in self.apps and not own.get("there") and not own.get("off") and len(catalog.parts_of(self.apps[a], own)) == 1 and self.apps[a].get("answers") and a not in ("adguard", "tailscale", "vpn", "proxy", "portainer", "flaresolverr") and engine.image_id(self.image_of(a, own))]
        fit = [a for a in fit if last and a > last] + [a for a in fit if not last or a <= last]
        if not fit:
            self.tried_it(b, True, "All parts that were read are fine. There is no app yet that can be tried out.")
            job["steps"][-1]["text"] = "All parts that were read are fine"
            return
        problems = []
        for a in fit[:2]:  # when one does not start, a second one tells whether it was the backup or the app
            name = self.apps[a]["name"]
            self.step(job, f"Trying out {name} from the backup, apart from everything else")
            why = self.try_out(job, back["place"], copies[0]["parts"]["settings"], a, old)
            if not why:
                if problems:
                    job["steps"][-2]["state"] = "failed"
                self.tried_it(b, not problems, f"{name} was brought back from the backup, started and answered." + (f" But {problems[0]}" if problems else ""), a)
                if problems:
                    raise No(back["trial"]["text"])
                return
            problems.append(f"{name} from the backup {why}")
        self.tried_it(b, False, " ".join(p + "." for p in problems), fit[0])
        raise No(back["trial"]["text"])

    def tried_it(self, b, ok, text, app=None):
        with self.lock:
            back = self.state["backups"][b]
            back["trial"] = {"when": int(time.time()), "ok": ok, "text": text, "app": app or (back.get("trial") or {}).get("app")}
            self.save()
        if ok is False:
            self.tell_owner("The test of your backup failed", f"{text} Look at the Backups page.", "backup")

    def image_of(self, a, own):
        return own.get("images", {}).get(a) or self.apps[a]["services"][a]["image"]

    def try_out(self, job, place, copy, a, old):
        """Why it does not work, or None. It gets no internet, no media and none of the real settings."""
        own, net, box, home = old["apps"][a], "oneclickarr-trial", "oneclickarr-trial", f"{TRIAL}/{a}"
        shutil.rmtree(TRIAL, ignore_errors=True)
        os.makedirs(home, mode=0o755)
        uid, gid = self.owner()
        os.chown(home, uid, gid)
        try:
            self.put_back(job, place, f"{copy}:/b/settings/{a}", "/out", ["-v", f"{home}:/out"])
            engine.command(["rm", "-f", box])
            engine.command(["network", "rm", net])
            worked, text = engine.command(["network", "create", "--internal", net])
            if not worked:
                raise No(f"Docker said: {text[-200:]}")
            spec = catalog.services_of(self.apps[a], own, {**self.common(), "network": False}, False)[a]
            config = f"{HOME}/config/{a}"
            args = ["run", "-d", "--name", box, "--network", net, "--label", "oneclickarr.trial=1", "--memory", "2g"]
            for key, value in spec["environment"].items():
                args += ["-e", f"{key}={value.replace('$$', '$') if isinstance(value, str) else value}"]
            for v in spec.get("volumes", []):
                if isinstance(v, str) and (v == config or v.startswith((config + ":", config + "/"))):
                    args += ["-v", home + v.replace("$$", "$")[len(config):]]
            for key, flag in (("user", "--user"), ("shm_size", "--shm-size")):
                if key in spec:
                    args += [flag, spec[key]]
            for key, flag in (("cap_add", "--cap-add"), ("cap_drop", "--cap-drop"), ("security_opt", "--security-opt"), ("tmpfs", "--tmpfs")):
                for value in spec.get(key, []):
                    args += [flag, value]
            command = spec.get("command", [])
            worked, text = engine.command([*args, self.image_of(a, own), *(command if isinstance(command, list) else command.split())])
            if not worked:
                return f"did not start: {text[-200:]}"
            page = f"http://{box}:{catalog.inside_port(self.apps[a], own)}{self.apps[a]['answers']}"
            ask_it = "import sys,time,urllib.request,urllib.error\nend=time.time()+240\nwhile time.time()<end:\n try:\n  urllib.request.urlopen(sys.argv[1],timeout=5);print('ok');break\n except urllib.error.HTTPError as e:\n  if e.code<500:\n   print('ok');break\n except OSError:\n  pass\n time.sleep(3)"
            _, text = engine.command(["run", "--rm", "--network", net, "--entrypoint", "python3", IMAGE, "-c", ask_it, page], timeout=300)
            return None if text.endswith("ok") else "started, but did not answer within four minutes"
        finally:
            engine.command(["rm", "-fv", box])
            engine.command(["network", "rm", net])
            shutil.rmtree(TRIAL, ignore_errors=True)

