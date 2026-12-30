"""Talks to Docker: the engine over its socket, and `docker compose` for starting apps."""
import contextlib
import http.client
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.parse

SOCKET = os.environ.get("DOCKER_SOCKET", "/var/run/docker.sock")
LABEL = "oneclickarr.app"
THERE = {}  # containers from before OneClickarr that it looks after: {name: app}


class EngineError(Exception):
    """Something Docker refused. The text is shown to the person."""


class _Pipe(http.client.HTTPConnection):
    def __init__(self, timeout, path=SOCKET):
        super().__init__("docker", timeout=timeout)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def _ask(method, path, query=None, timeout=20, data=None):
    if query:
        path += "?" + urllib.parse.urlencode(query)
    pipe = _Pipe(timeout)
    try:
        pipe.request(method, path, None if data is None else json.dumps(data), {} if data is None else {"Content-Type": "application/json"})
        return pipe, pipe.getresponse()
    except OSError as e:
        pipe.close()
        raise EngineError(f"Docker does not answer: {e}") from e


def call(method, path, query=None, timeout=20, data=None):
    """One question to the engine. Returns the decoded answer, or None when there is none."""
    pipe, answer = _ask(method, path, query, timeout, data)
    try:
        body = answer.read()
    except OSError as e:
        raise EngineError(f"Docker stopped answering: {e}") from e
    finally:
        pipe.close()
        if method != "GET":
            happened()
    if answer.status >= 400:
        try:
            text = json.loads(body)["message"]
        except (ValueError, KeyError, TypeError):
            text = body.decode(errors="replace")[:300]
        raise EngineError(text)
    return json.loads(body) if body.strip() else None


_last = {"at": 0, "list": None, "news": 0, "told": False}  # the last list, how often something happened since the start, and whether Docker tells


_ids = {}  # {image: (its id, when it was asked)}


def happened():
    """Something changed, so the list from before is not used again."""
    _last.update(at=0, news=_last["news"] + 1)
    _ids.clear()


def news():
    """A number that is another one after something happened"""
    return _last["news"] if _last["told"] else time.time()


def containers():
    news = _last["news"]
    found = call("GET", "/containers/json", {"all": "1"})
    if news == _last["news"]:
        _last.update(at=time.time(), list=found)
    return found


def recent(age=300):
    """The list of containers, but without asking when nothing happened since the last time. It is the most work Docker has with OneClickarr:
    with twenty containers it computes for a sixth of a second. One that is starting is looked at again sooner."""
    list_ = _last["list"]
    if _last["told"] and age > 60 and any("starting" in c.get("Status", "") for c in list_ or []):
        age = 60
    return list_ if time.time() - _last["at"] < (age if _last["told"] else 3) else containers()


def halves(off):
    """Compose makes a new container next to the old one, under a name such as 0123456789ab_oneclickarr-sonarr, and changes the two around. When it was
    broken off in between, both stay behind and the app does not run. off(app): is it meant to be stopped?"""
    found, done = containers(), []
    names = {n.lstrip("/"): c for c in found for n in c.get("Names") or []}
    for name, new in names.items():
        real, labels = re.fullmatch(r"[0-9a-f]{12}_(.+)", name), new.get("Labels") or {}
        if not real or LABEL not in labels or new["State"] == "running":
            continue
        old, app = names.get(real[1]), labels[LABEL].partition("/")[0]
        if old and (LABEL not in (old.get("Labels") or {}) or old["State"] == "running"):
            call("DELETE", f"/containers/{new['Id']}")  # the old one goes on
        else:
            if old:
                call("DELETE", f"/containers/{old['Id']}", {"force": "1"})
            call("POST", f"/containers/{new['Id']}/rename", {"name": real[1]})
            if not off(app):
                call("POST", f"/containers/{new['Id']}/start")
        done.append(real[1])
    return done


def mine(found=None, made=False):
    """The containers OneClickarr looks after, by app and part: {("immich", "database"): {...}}. made: only the ones it made itself."""
    out = {}
    for c in containers() if found is None else found:
        label = (c.get("Labels") or {}).get(LABEL)
        if label:
            app, _, part = label.partition("/")
            out[(app, part or app)] = c
        elif THERE and not made:
            app = next((THERE[n.lstrip("/")] for n in c.get("Names") or [] if n.lstrip("/") in THERE), None)
            if app:
                out[(app, app)] = c
    return out


def inspect(name):
    return call("GET", f"/containers/{urllib.parse.quote(name, safe='')}/json")


def usage(cid):
    return call("GET", f"/containers/{cid}/stats", {"stream": "0", "one-shot": "1"}, timeout=6)


def events():
    """What happens to containers, the moment it happens."""
    wanted = {"type": ["container"], "event": ["create", "start", "die", "pause", "unpause", "destroy", "rename", "health_status"]}
    pipe, answer = _ask("GET", "/events", {"filters": json.dumps(wanted)}, timeout=None)
    try:
        if answer.status >= 400:
            raise EngineError(answer.read().decode(errors="replace")[:200])
        _last.update(told=True, at=0)
        for line in answer:
            if line.strip():
                happened()
                yield json.loads(line)
    finally:
        _last["told"] = False
        pipe.close()


def split_image(image):
    """'jc21/nginx-proxy-manager:2' -> ('jc21/nginx-proxy-manager', '2')"""
    if "@" in image:
        name, tag = image.split("@", 1)
        return re.sub(r":[^/:]*$", "", name), tag  # name:2.1@sha256:… says both, and only the second counts
    name, _, tag = image.rpartition(":")
    return (name, tag) if name and "/" not in tag else (image, "latest")


def plain(text):
    """Docker's answer without the page long addresses it puts in."""
    return re.sub(r'(https?://[^/\s"]+)/[^\s"]{60,}', r"\1/…", str(text))[:400]


class Stopped(Exception):
    """The person wants something else first."""


def pull(image, progress, stop=None):
    """Downloads an image and reports 0-100 while it does. stop: asked all the time, and ends it. The layers that are complete stay."""
    name, tag = split_image(image)
    pipe, answer = _ask("POST", "/images/create", {"fromImage": name, "tag": tag}, timeout=600)
    layers, over = {}, threading.Event()
    if stop and pipe.sock:
        threading.Thread(target=_watch, args=(pipe.sock, stop, over), daemon=True).start()
    try:
        if answer.status >= 400:
            text = json.loads(answer.read() or b"{}").get("message", "download refused")
            raise EngineError(f"Could not download {image}: {plain(text)}")
        for line in answer:
            if not line.strip():
                continue
            if stop and stop():
                raise Stopped
            news = json.loads(line)
            if news.get("error"):
                raise EngineError(f"Could not download {image}: {plain(news['error'])}")
            layer, status = news.get("id"), news.get("status", "")
            detail = news.get("progressDetail") or {}
            if not layer:
                continue
            if status == "Downloading" and detail.get("total"):
                layers[layer] = (detail.get("current", 0), detail["total"])
            elif status in ("Download complete", "Pull complete", "Already exists") and layer in layers:
                layers[layer] = (layers[layer][1], layers[layer][1])
            total = sum(t for _, t in layers.values())
            if total:
                progress(int(100 * sum(c for c, _ in layers.values()) / total))
        if stop and stop():
            raise Stopped
    except (OSError, ValueError, http.client.HTTPException) as e:
        if stop and stop():
            raise Stopped from e
        raise EngineError(f"The download of {image} was cut off: {e}") from e
    finally:
        over.set()
        pipe.close()


def _watch(line, stop, over):
    """Docker can be silent for a long time, for example while it unpacks. So the line to it is cut from here."""
    while not over.wait(0.3):
        if stop():
            with contextlib.suppress(OSError):
                line.shutdown(socket.SHUT_RDWR)
            return


def image_id(image):
    try:
        return call("GET", f"/images/{urllib.parse.quote(image, safe='/:@')}/json")["Id"]
    except EngineError:
        return None


def known_id(image):
    """The same for something that looks every minute. Docker works as long for this answer as for a whole list."""
    found, at = _ids.get(image, (None, 0))
    if not found or time.time() - at > 900:
        found = image_id(image)
        if found:
            _ids[image] = found, time.time()
    return found


def logs(cid, lines=300, times=False, since=0):
    """The last lines a container wrote, as plain text. times: with Docker's own time (UTC) in front of each. since: only what is newer."""
    pipe, answer = _ask("GET", f"/containers/{cid}/logs", {"stdout": "1", "stderr": "1", "tail": str(lines), "since": str(int(since)), "timestamps": str(int(times))})
    try:
        raw = answer.read()
    finally:
        pipe.close()
    if answer.status >= 400:
        raise EngineError("Docker has no log for this app.")
    if raw[:1] in (b"\x00", b"\x01", b"\x02") and raw[1:4] == b"\0\0\0":  # two streams woven together, each piece with a small header
        parts, at = [], 0
        while at + 8 <= len(raw):
            size = int.from_bytes(raw[at + 4:at + 8], "big")
            parts.append(raw[at + 8:at + 8 + size])
            at += 8 + size
        raw = b"".join(parts)
    return raw.decode(errors="replace")


def ask_files(question):
    """Asks the file explorer (files.py) something, over the socket it shares with the page."""
    pipe = _Pipe(15, os.environ.get("ONECLICKARR_FILES", "/files/files.sock"))
    try:
        pipe.request("POST", "/do", json.dumps(question))
        return json.loads(pipe.getresponse().read())
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        pipe.close()


def follow(args, each, env=None):
    """Like command, for work that takes long: hands over every line as it comes."""
    run = subprocess.Popen(["docker", *_let(args)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, **env} if env else None)
    last = ""
    for line in run.stdout:
        last = line.strip() or last
        each(last)
    worked = run.wait() == 0
    happened()
    return worked, last


SLOW = "Docker took too long."


def labelled():
    """Does Docker here keep containers apart with SELinux? Then a container may not read a folder of the computer unless it is let off."""
    if _known.get("selinux") is None:
        with contextlib.suppress(EngineError):
            _known["selinux"] = any("selinux" in o for o in call("GET", "/info").get("SecurityOptions") or [])
    return bool(_known.get("selinux"))


_known = {}


def _let(args):
    if args[0] != "run":
        return args
    return ["run", *(["--security-opt", "label=disable"] if labelled() else []), *(["--label", BRIEF] if "--rm" in args else []), *args[1:]]


BRIEF = "oneclickarr.brief=1"  # containers for one task, which take themselves away


def tidy_brief(pause=30):
    """When this program is stopped in the middle of a task, its container can stay behind before it ever started."""
    def there():
        out = set()
        for state in ("created", "exited", "dead"):
            worked, text = command(["ps", "-aq", "--filter", f"label={BRIEF}", "--filter", f"status={state}"])
            out |= set(text.split()) if worked else set()
        return out
    seen = there()
    if seen:
        time.sleep(pause)  # one that starts just now is not left over
        for one in seen & there():
            command(["rm", "-fv", one])


def command(args, timeout=300, env=None, text=None):
    """Runs the docker program. Returns (worked, what it said). env: secrets, which must not show up in the list of running programs."""
    try:
        done = subprocess.run(["docker", *_let(args)], capture_output=True, text=True, timeout=timeout, input=text, env={**os.environ, **env} if env else None)
    except subprocess.TimeoutExpired as e:
        return False, " ".join([SLOW, *(p.decode(errors="replace") if isinstance(p, bytes) else p for p in (e.stderr, e.stdout) if p)])
    finally:
        if args[0] not in ("exec", "logs"):
            happened()
    return done.returncode == 0, re.sub(r"\n+Run 'docker \S+ --help' for more information$", "", (done.stderr + done.stdout).strip())  # that line hides the reason above it
