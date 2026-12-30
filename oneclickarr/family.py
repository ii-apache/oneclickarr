"""The page for the family: a small website of its own. It knows nothing about the server and can change nothing there.

It can ask the helper two things, over a socket that knows no others: what belongs to the person with this link, and
"please tell the owner that something is broken".
"""
import contextlib
import http.server
import json
import logging
import os
import re
import secrets
import socket
import socketserver
import threading
import time

from . import catalog, engine, safe, serve, trust
from .doors import Keys, Server, stranger
from .drives import No
from .net import Refused, ask

log = logging.getLogger("family")
DOOR = os.environ.get("ONECLICKARR_FAMILY", "/family/family.sock")
TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC, DEVICES = os.path.join(TOP, "static"), os.path.join(TOP, "catalog", "devices.json")
FILES = {"/": "family.html", "/family.js": "family.js", "/qr.js": "qr.js", "/ui.js": "ui.js", "/icons.js": "icons.js", "/look.js": "look.js", "/secure.js": "secure.js", "/style.css": "style.css", **{f"/{f}.woff2": f"{f}.woff2" for f in ("inter", "nunito", "serif", "atkinson")}, "/icon.svg": "icon.svg"}
ALWAYS = ("plex",)  # has accounts of its own, so OneClickarr can't know who uses it
MOST = {"person": (4, 3600), "all": (30, 86400)}  # reports, so a child with a button does no harm


class Family:
    """The part of the helper behind it."""

    def use_family(self, new, old):
        if new["on"] and (not old["on"] or new["port"] != old["port"]):
            who = self.ports_taken(but=("family",)).get(new["port"])
            if who and not (old["on"] and new["port"] == old["port"]):
                raise No(f"Port {new['port']} is used by {who}. Pick another one, for example {new['port'] + 1}.")
        if new["on"] != old["on"] or new["port"] != old["port"]:
            self.queue("Setting up the family page" if new["on"] else "Taking the family page away", self.do_family, quiet=True)

    def do_family(self, job=None):
        on = self.care("family")["on"]
        if job:
            self.step(job, "One moment")
        self.write_compose()
        if not on:
            engine.command(["rm", "-f", "oneclickarr-family"])
            return
        for p in self.state.get("people", {}).values():
            p.setdefault("link", secrets.token_urlsafe(18))
        self.save()
        worked, text = engine.command(["compose", "-f", f"{os.environ.get('ONECLICKARR_FOLDER', '/opt/oneclickarr')}/apps/compose.yaml", "up", "-d", "--no-build", "family"], timeout=120)
        if not worked:
            raise No(f"The family page did not start: {text[-300:]}")

    def keep_family(self):
        """The page goes along when OneClickarr itself is updated, and comes back when somebody took it away."""
        if not self.care("family")["on"] or self.busy_now():
            return
        image = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
        c = engine.mine(engine.recent()).get(("family", "family"))
        if not c or c["State"] != "running" or c["ImageID"] != engine.known_id(image):
            self.do_family()

    def family_service(self):
        s = self.state["settings"]
        return {"image": os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "container_name": "oneclickarr-family", "restart": "unless-stopped", "pull_policy": "never", "command": ["python3", "-m", "oneclickarr.family"], "user": "10001:10001", "read_only": True,
                "cap_drop": ["ALL"], "security_opt": ["no-new-privileges:true"], "mem_limit": "128m", "pids_limit": 64, "labels": {"oneclickarr.app": "family/family", "com.centurylinklabs.watchtower.enable": "false"}, "networks": ["family"],
                "ports": [f"{s.get('listen') or catalog.EVERYWHERE}:{self.care('family')['port']}:8485"], "volumes": [{"type": "volume", "source": "oneclickarr-family", "target": "/family"}]}

    def op_family(self, ask_):
        """For the owner: the link of a person, a new one, and putting away reports."""
        what = ask_.get("what")
        if what == "seen":
            with self.lock:
                self.state["reports"] = [r for r in self.state.get("reports", []) if r["id"] != ask_.get("id")]
                self.save()
            return {}
        p = self.state.get("people", {}).get(str(ask_.get("id")))
        if not p:
            raise No("This person is not in the list any more.")
        if not self.care("family")["on"]:
            raise No("Switch the page for your family on first.")
        if what == "new" or not p.get("link"):
            with self.lock:
                p["link"] = secrets.token_urlsafe(18)
                self.save()
        return {"path": f"#{p['link']}", "port": self.care("family")["port"], "home": next(iter(self.home_addresses()), None)}

    def family_look(self, ask_):
        """What one person sees."""
        key = str(ask_.get("key", ""))
        p = next((p for p in self.state.get("people", {}).values() if p.get("link") and secrets.compare_digest(p["link"].encode(), key.encode())), None)
        if not p or not self.care("family")["on"]:
            return None, None
        self.family_seen = time.time()
        self.look_again()
        far = ask_.get("look") != "yes" and self.came_far(p, ask_.get("host", ""))
        fresh, apps, looks = not self.busy_now(), [], self.state.get("look") or {}
        if looks.get("family") is False:
            looks = {}
        theirs = self.names_shown()
        own_names = {what: x["url"] for what, x in theirs["for"].items() if x["works"]} if theirs and theirs["on"] else {}
        for a in [*(a for a in self.apps if a in p["have"]), *(a for a in ALWAYS if a in self.state["apps"])]:
            own = self.state["apps"].get(a)
            if not own or not own.get("port"):
                continue
            state = "off" if own.get("off") else self.health.get(a, {}).get("state")
            mine = looks.get("apps", {}).get(a, {})
            apps.append({"id": a, "name": mine.get("name") or self.apps[a]["name"], "text": self.apps[a]["tagline"], "icon": mine.get("icon") or self.apps[a].get("icon"), "color": mine.get("color") or self.apps[a].get("color"), "named": a in self.by_name and self.by_name[a][1], "own": own_names.get(f"app:{a}"), "moonfin": a == "jellyfin" and self.moon, "port": own["port"], "path": (own.get("there") or {}).get("base", "") or "", "safe": bool((own.get("there") or {}).get("safe") or own.get("locked")), "user": p["email"] if a in ("komga", "immich") else (p.get("names") or {}).get(a, p["name"]),
                         "state": "works" if state == "running" else "busy" if not fresh or state in (None, "starting") else "broken"})
        f = self.care("family")
        net, invite = self.tailnet or {}, self.invite_of(p)
        away = {"host": net["name"], "here": far, "been": bool(p.get("far")), "invite": invite} if net.get("on") and (invite or p.get("far")) else None
        return p, {"away": away, "safe": self.safe_doors(), "own_doors": self.try_doors(), "style": {k: v for k, v in looks.get("style", {}).items() if k in ("accent", "corners", "font", "back", "cards", "shape") and v != "picture"}, "server": self.state["settings"]["name"], "name": p["show"], "news": f["news"], "report": f["report"], "apps": apps, "told": [r["app"] for r in self.state.get("reports", []) if r["who"] == p["show"]]}

    moon, looked_again = False, 0

    def look_again(self):
        """Two things that are otherwise only asked while the owner has their page open: Tailscale, and whether Jellyfin has Moonfin."""
        if time.time() - self.looked_again < 60:
            return
        self.looked_again = time.time()
        if time.time() - self.watched > 60:
            with contextlib.suppress(engine.EngineError, KeyError, ValueError, TypeError):
                self.tailnet = self.ask_tailscale()
        if self.health.get("jellyfin", {}).get("state") == "running":  # when it is off, the last answer still counts
            with contextlib.suppress(Refused, engine.EngineError, KeyError, TypeError):
                self.moon = ask(f"{self.box().url('jellyfin')}/Moonfin/Web/", ok=False, timeout=5).status == 200

    def family_report(self, ask_):
        p, seen = self.family_look(ask_)
        if not p or not self.care("family")["report"]:
            return {"error": "This can't be sent. Ask for a new link."}
        a, words = str(ask_.get("app", "")), re.sub(r"[\x00-\x1f]+", " ", str(ask_.get("text", ""))).strip()[:300]
        names = {x["id"]: x["name"] for x in seen["apps"]}
        if a and a not in names:
            return {"error": "Pick one of your apps."}
        now, sent = time.time(), getattr(self, "sent", [])
        self.sent = sent = [s for s in sent if now - s[1] < 86400]
        if sum(1 for s in sent if s[0] == p["name"] and now - s[1] < MOST["person"][1]) >= MOST["person"][0] or len(sent) >= MOST["all"][0]:
            return {"error": "You sent a few messages already. They have arrived."}
        self.sent.append((p["name"], now))
        name = names.get(a, "Something else")
        with self.lock:
            self.state["reports"] = [*self.state.get("reports", []), {"id": secrets.token_hex(4), "who": p["show"], "app": a, "text": words, "when": int(now), "state": next((x["state"] for x in seen["apps"] if x["id"] == a), None)}][-50:]
            self.save()
        now_is = {"works": "OneClickarr sees nothing wrong with it", "broken": "OneClickarr sees that it does not work", "busy": "It is starting just now"}.get(next((x["state"] for x in seen["apps"] if x["id"] == a), ""), "")
        threading.Thread(target=self.tell_owner, args=(f"{p['show']} has trouble with {name}", ". ".join(filter(None, [words.rstrip("."), now_is])) + ".", "family"), daemon=True).start()
        return {"ok": True}

    def open_family_door(self):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(DOOR)
        if not os.path.isdir(os.path.dirname(DOOR)):
            return
        door = _Door(DOOR, _Talk)
        os.chown(DOOR, 10001, 10001)
        os.chmod(DOOR, 0o600)
        door.desk = self
        threading.Thread(target=lambda: door.serve_forever(60), daemon=True).start()


class _Talk(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            ask_ = json.loads(self.rfile.readline(4000))
            if ask_.get("stranger") and not self.server.desk.care("strangers")["on"]:
                answer = {"error": "This page only opens at home and through Tailscale."}
            elif ask_.get("op") == "look":
                answer = self.server.desk.family_look(ask_)[1] or {"error": "This link does not work any more. Ask for a new one."}
            elif ask_.get("op") == "report":
                answer = self.server.desk.family_report(ask_)
            else:
                answer = {"error": "Unknown request."}
        except Exception:
            log.exception("A question from the family page failed")
            answer = {"error": "That did not work. Try it again in a moment."}
        with contextlib.suppress(OSError):
            self.wfile.write(json.dumps(answer).encode() + b"\n")


class _Door(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


# ---- The website, in a container of its own ----

def helper(question):
    link = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    link.settimeout(20)
    try:
        link.connect(DOOR)
        link.sendall(json.dumps(question).encode() + b"\n")
        with link.makefile("rb") as f:
            return json.loads(f.readline())
    except (OSError, ValueError):
        return {"error": "The server does not answer just now. Try it again in a moment.", "away": True}
    finally:
        link.close()


CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"


class Page(http.server.BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version, timeout = "OneClickarr", "", "HTTP/1.1", 30

    def log_message(self, *_):
        pass

    def reply(self, status, body, kind="application/json", more=()):
        if not isinstance(body, bytes):
            body, more = serve.packed(json.dumps(body).encode(), self.headers)
        self.send_response(status)
        for key, value in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex",
                           "Content-Security-Policy": CSP, **dict(more)}.items():
            self.send_header(key, value)
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/devices.json":
            with open(DEVICES, "rb") as f:
                return self.reply(200, f.read())
        about = trust.answer(path, self.headers, "/family")
        if about:
            return self.reply(*about)
        name = FILES.get(path)
        if not name:
            return self.reply(404, {"error": "There is nothing here."})
        return self.reply(*(serve.front(name, self.headers, CSP, os.path.dirname(DOOR)) if path == "/" else serve.file(name, self.headers)))

    do_HEAD = do_GET

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > 3000:
            self.close_connection = True
            return self.reply(413, {"error": "Too large."})
        raw = self.rfile.read(int(size))
        if self.headers.get("X-OneClickarr") != "1" or self.path not in ("/look", "/report"):
            return self.reply(403, {"error": "Open the page itself to do this."})
        try:
            ask = json.loads(raw)
            question = {"op": self.path[1:], **{k: str(ask.get(k, ""))[:400] for k in ("key", "app", "text", "look")}, "host": self.headers.get("Host", "")[:300], "stranger": stranger(self.client_address[0], self.headers)}
        except (ValueError, AttributeError):
            return self.reply(400, {"error": "This request can't be read."})
        got = helper(question)
        return self.reply(503 if got.get("away") else 403 if "error" in got else 200, got)


if __name__ == "__main__":
    logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(message)s")
    log.info("The family page is ready")
    safe.stop_when_told()
    server = Server(("0.0.0.0", 8485), Page)
    server.keys = Keys("/family/seal.pem")
    server.serve_forever(60)
