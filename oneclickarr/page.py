"""The web page. It can't touch Docker: it asks the helper."""
import base64
import contextlib
import hashlib
import hmac
import http.client
import http.server
import json
import logging
import os
import secrets
import socket
import ssl
import threading
import time
import urllib.parse

from . import VERSION, safe, serve, trust
from .doors import Keys, Server, stranger
from .prices import Prices

log = logging.getLogger("page")
DATA = os.environ.get("ONECLICKARR_DATA", "/data")
DOOR = os.environ.get("ONECLICKARR_DOOR", "/door/helper.sock")
FILES_DOOR = os.environ.get("ONECLICKARR_FILES", "/files/files.sock")
PICTURE = 6 << 20  # the page makes it smaller before it sends it
PIECE = 17 << 20  # the page sends large files in pieces of 16 MB
CODE = os.environ.get("ONECLICKARR_CODE", "")
ADMINS = os.environ.get("ONECLICKARR_ADMINS", "/door/admins.json")  # written by the helper, see bosses.py
STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
FILES = {f"/{name}": name for name in os.listdir(STATIC) if not name.endswith(".gz")} | {"/": "index.html", "/.oneclickarr/in.js": "in.js"}
OPS = {"setup", "same", "install", "change", "power", "update", "remove", "connect", "plugins", "plugin", "logs", "browse", "drives", "catalog", "state", "other", "drive", "place", "scan", "board", "mail", "backup", "ups", "people", "bring", "login", "let_go", "care", "history", "trash", "fix", "check", "look_only", "computers", "self", "family", "space", "names", "far", "topic", "already", "request", "bell", "tellers", "monitor", "patches", "fits", "tour", "look", "line", "able", "single", "mine", "numbers", "disks", "dns", "owner", "shelf", "fast", "anime", "join"}
STAY = 30 * 24 * 3600
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self'; font-src 'self'; connect-src 'self'; manifest-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin",
}


class Keeper:
    """The account of the owner, the admins next to it, and who is signed in."""

    def __init__(self):
        self.file = os.path.join(DATA, "account.json")
        self.lock = threading.Lock()
        self.misses = {}  # {address: [wrong tries, closed until]}. Each on its own, so that nobody else can lock the owner out
        try:
            self.saved = safe.read(self.file)
        except FileNotFoundError:
            self.saved = {}
        self.admins_at, self.admins_now = None, {}

    def admins(self):
        """Who may come in besides the owner: {"owner": name, "people": {id: {name, show, salt, hash}}}. Somebody the owner took off the list is out at once."""
        try:
            about = os.stat(ADMINS)
            if self.admins_at != (about.st_mtime_ns, about.st_ino):
                self.admins_now, self.admins_at = safe.read(ADMINS), (about.st_mtime_ns, about.st_ino)
        except (OSError, ValueError):
            self.admins_at, self.admins_now = None, {}
        return self.admins_now

    def save(self):
        safe.write(self.file, json.dumps(self.saved))

    @staticmethod
    def mix(password, salt):
        return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 15, r=8, p=1, maxmem=2 ** 26).hex()

    def slow_down(self, who):
        left = self.misses.get(who, (0, 0))[1] - time.time()
        return f"Too many wrong tries. Wait {int(left) + 1} seconds." if left > 0 else None

    def missed(self, who):
        if len(self.misses) > 500:
            self.misses = {k: v for k, v in self.misses.items() if v[1] > time.time()}
        n = self.misses.get(who, (0, 0))[0] + 1
        self.misses[who] = (n, time.time() + min(900, 15 * 2 ** min(n - 5, 10)) if n >= 5 else 0)

    def create(self, code, password, who=""):
        with self.lock:
            if self.saved.get("hash"):
                return "This OneClickarr already has a password."
            wait = self.slow_down(who)
            if wait:
                return wait
            if not CODE or not hmac.compare_digest(code.strip().upper().encode(), CODE.upper().encode()):
                self.missed(who)
                return "This is not the setup code. The installer showed it at the end."
            if not 12 <= len(password) <= 200:
                return "Use at least 12 characters."
            salt = secrets.token_hex(16)
            self.saved = {"salt": salt, "hash": self.mix(password, salt), "sessions": {}}
            self.misses.pop(who, None)
            self.save()
        return None

    def check(self, password, who="", person=None):
        """Is this the password of the owner, or of an admin (person: their id)?"""
        with self.lock:
            wait = self.slow_down(who)
            if wait:
                return wait
            real = self.admins().get("people", {}).get(person, {}) if person else self.saved
            if not real.get("hash") or not hmac.compare_digest(self.mix(password[:200], real["salt"]), real["hash"]):
                self.missed(who)
                return "Wrong password."
            self.misses.pop(who, None)
        return None

    def person(self, name):
        """Whose name this is: the id of an admin, None for the owner, False for nobody."""
        name, known = name.strip().lower(), self.admins()
        if not name or name == known.get("owner", "").lower():
            return None
        return next((i for i, p in known.get("people", {}).items() if p["name"].lower() == name), False)

    def change(self, old, new, who=""):
        wrong = self.check(old, who)
        if wrong:
            return wrong
        if not 12 <= len(new) <= 200:
            return "Use at least 12 characters."
        with self.lock:
            salt = secrets.token_hex(16)
            self.saved = {"salt": salt, "hash": self.mix(new, salt), "sessions": {}, "signed": {}}  # signs everyone out
            self.save()
        return None

    @staticmethod
    def print_of(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def open_session(self, person=None):
        """(cookie, key, pass). A browser sends the cookie to every app on this computer, because cookies don't know about port numbers. So
        the cookie alone opens nothing: the page keeps the key where only it can read it, and sends it along. The pass is for links, such as
        a download, and only lets somebody read."""
        token, key, pass_ = (secrets.token_urlsafe(32) for _ in range(3))
        with self.lock:
            now = int(time.time())
            signed = {k: v for k, v in self.saved.get("signed", {}).items() if v["until"] > now}
            signed[self.print_of(token)] = {"until": now + STAY, "person": person, "hash": self.admins()["people"][person]["hash"] if person else None, "key": self.print_of(key), "pass": self.print_of(pass_)}
            self.saved["signed"], self.saved["sessions"] = signed, {}  # "sessions": from before 0.9.12, without a key
            self.save()
        return token, key, pass_

    def end_session(self, token):
        with self.lock:
            if self.saved.get("signed", {}).pop(self.print_of(token), None):
                self.save()

    def who(self, token, key="", pass_=None):
        """Who is signed in: None is nobody, "" the owner, anything else the id of an admin. Their sign-in ends with their password and with their rights."""
        was = self.saved.get("signed", {}).get(self.print_of(token)) if token else None
        if not was or was["until"] < time.time() or not hmac.compare_digest(was["key"] if pass_ is None else was["pass"], self.print_of(key if pass_ is None else pass_)):
            return None
        if not was["person"]:
            return ""
        return was["person"] if self.admins().get("people", {}).get(was["person"], {}).get("hash") == was["hash"] else None

    def from_outside(self):
        """Did the owner allow that this page answers somebody on the internet?"""
        return self.admins().get("outside") is True


STRANGERS = "This page only answers at home and through Tailscale, so that nobody on the internet can try to get in. The owner can change that at home, in Settings, Network. Is this a server you rent? Type this on your own computer, with your own names, and then open http://localhost:8484 there: ssh -L 8484:localhost:8484 you@your-server"


def helper(ask):
    link = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    link.settimeout(90)
    try:
        link.connect(DOOR)
        link.sendall(json.dumps(ask).encode() + b"\n")
        with link.makefile("rb") as f:
            return json.loads(f.readline())
    except (OSError, ValueError):
        return {"ok": False, "error": "OneClickarr's helper does not answer. If this stays, restart OneClickarr.", "away": True}
    finally:
        link.close()


ONLY_OWNER = "Only the owner of this server can look at the whole computer."


def names_computer(what):
    """Does a request for the file explorer lead to the whole computer? Its own files, such as keys, are nothing for an admin."""
    if isinstance(what, str):
        return "@computer" in what
    return any(map(names_computer, what.values() if isinstance(what, dict) else what)) if isinstance(what, (dict, list, tuple)) else False


class _Files(http.client.HTTPConnection):
    """The way to the file explorer, which is a container of its own."""

    def __init__(self):
        super().__init__("files", timeout=120)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        try:
            self.sock.connect(FILES_DOOR)
        except OSError:  # it sleeps while nobody looks at files, and is there again within a second
            self.sock.close()
            helper({"op": "files"})
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(self.timeout)
            self.sock.connect(FILES_DOOR)


class _Some:
    """The body of a request, up to its end. Reading further would wait for the next request."""

    def __init__(self, source, size):
        self.source, self.left = source, size

    def read(self, size):
        piece = self.source.read(min(size, self.left))
        self.left -= len(piece)
        return piece


class Page(http.server.BaseHTTPRequestHandler):
    server_version, sys_version, protocol_version = "OneClickarr", "", "HTTP/1.1"
    timeout = 60

    def log_message(self, *_):
        pass

    def reply(self, status, body, kind="application/json", extra=()):
        if not isinstance(body, bytes):
            body, more = serve.packed(json.dumps(body).encode(), self.headers)
            extra = [*extra, *more]
        self.send_response(status)
        for key, value in {**HEADERS, "Content-Type": kind, "Content-Length": str(len(body)), **{k: v for k, v in extra if k != "Set-Cookie"}}.items():
            self.send_header(key, value)
        for key, value in extra:
            if key == "Set-Cookie":  # there can be several
                self.send_header(key, value)
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True  # the person closed the page or went on

    def locked(self):
        """Did the browser come with https? Then its cookie never travels without it, and has a name of its own."""
        return isinstance(self.connection, ssl.SSLSocket) or self.headers.get("X-Forwarded-Proto", "").strip().lower() == "https"

    def token(self):
        name = "__Host-oneclickarr" if self.locked() else "oneclickarr"
        for piece in self.headers.get("Cookie", "").split(";"):
            key, _, value = piece.strip().partition("=")
            if key == name:
                return value
        return ""

    def cookie(self, token):
        name, more = ("__Host-oneclickarr", "; Secure") if self.locked() else ("oneclickarr", "")
        return "Set-Cookie", f"{name}={token}; Path=/; Max-Age={STAY if token else 0}; HttpOnly; SameSite=Strict{more}"

    def me(self):
        """Who asks, by the cookie and the key that only this page has."""
        return self.server.keeper.who(self.token(), self.headers.get("X-OneClickarr-Key", "")[:100])

    def reader(self):
        """Who follows a link to look at something. A link can't send a key along, so there is a weaker one in it."""
        return self.server.keeper.who(self.token(), pass_=(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("pass") or [""])[0][:100])

    def turned_away(self):
        if not stranger(self.client_address[0], self.headers) or self.server.keeper.from_outside():
            return False
        self.close_connection = True
        self.reply(403, STRANGERS.encode(), "text/plain; charset=utf-8", [("Cache-Control", "no-store")]) if self.command != "POST" else self.reply(403, {"error": STRANGERS})
        return True

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if self.turned_away():
            return None
        if path in ("/healthz", "/.oneclickarr/healthz"):  # the second one is asked on the name of an app, see static/secure.js
            return self.reply(200, {"ok": True}, extra=[("Cross-Origin-Resource-Policy", "cross-origin")])  # /trust asks for it with the lock
        if path == "/api/session":
            keeper = self.server.keeper
            me = self.me()
            known = keeper.admins().get("people", {})
            return self.reply(200, {"in": me is not None, "me": {"id": me, "name": known[me]["name"], "show": known[me]["show"]} if me else None, "several": bool(known), "new": not keeper.saved.get("hash"), "version": VERSION}, extra=[("Cache-Control", "no-store")])
        if path == "/api/glance":  # another OneClickarr of the same person, with the code from Settings
            got = helper({"op": "glance", "key": self.headers.get("X-OneClickarr-Key", "")[:100]})
            return self.reply(200 if got.get("ok") else 503 if got.get("away") else 403, got, extra=[("Cache-Control", "no-store")])
        if path == "/files/get":
            return self.file()
        if path == "/picture":  # behind the page, see look.py. Its address changes with it, so the browser can keep it
            got = helper({"op": "picture"}) if self.reader() is not None else {}
            body = base64.b64decode(got.get("picture") or "")
            if not body:
                return self.reply(404, {"error": "There is no picture."})
            kind = "image/jpeg" if body[:2] == b"\xff\xd8" else "image/png" if body[:4] == b"\x89PNG" else "image/webp"
            return self.reply(200, body, kind, [("Cache-Control", "private, max-age=31536000, immutable")])
        if path.startswith("/open/"):
            return self.open_app(path[6:])
        if path.startswith("/.oneclickarr/") and path != "/.oneclickarr/in.js":
            return self.arrive(path[14:])
        about = trust.answer(path, self.headers, "/door")
        if about:
            return self.reply(*about)
        name = FILES.get(path)
        if not name:
            return self.reply(404, {"error": "There is nothing here."})
        return self.reply(*(serve.front(name, self.headers, HEADERS["Content-Security-Policy"], os.path.dirname(DOOR)) if path == "/" else serve.file(name, self.headers)))

    do_HEAD = do_GET

    # ---- The Open button, see enter.py. The two answers below only ever lead to an app ----

    def called(self):
        """The name this page was called with, without its port."""
        return urllib.parse.urlsplit("//" + self.headers.get("Host", "")).hostname or ""

    def lead(self, to, cookies=()):
        return self.reply(303, b"", "text/plain; charset=utf-8", [("Location", to), *(("Set-Cookie", c) for c in cookies), ("Cache-Control", "no-store")])

    def open_app(self, app):
        to = (urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("to") or [""])[0]
        me = self.reader()
        if me is None:
            return self.lead("/")
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return self.reply(403, {"error": "Open OneClickarr itself to do this."})
        got = helper({"op": "enter", "app": app, "to": to, "host": self.called(), "person": me or None})
        return self.lead(got["to"], got.get("cookies") or ()) if got.get("ok") else self.reply(503 if got.get("away") else 409, got)

    def arrive(self, ticket):
        """On the name of the app itself, where its cookies belong."""
        got = helper({"op": "arrive", "ticket": ticket[:100], "host": self.called()})
        if not got.get("ok") or not got.get("store"):
            return self.lead(got.get("to") or "/", got.get("cookies") or ())
        text = json.dumps({"to": got["to"], "store": got["store"]}).replace("<", "\\u003c")
        page = f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Opening</title><meta name="color-scheme" content="dark light"></head><body><script type="application/json" id="in">{text}</script><script src="/.oneclickarr/in.js"></script></body></html>'
        return self.reply(200, page.encode(), "text/html; charset=utf-8", [*(("Set-Cookie", c) for c in got.get("cookies") or ()), ("Cache-Control", "no-store")])

    def file(self):
        """A file of the person, to look at or to download."""
        me = self.reader()
        if me is None:
            return self.reply(401, {"error": "Sign in first."})
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return self.reply(403, {"error": "Open OneClickarr itself to do this."})
        if me and names_computer(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)):
            return self.reply(403, {"error": ONLY_OWNER})
        link = _Files()
        try:
            link.request("GET", "/get?" + urllib.parse.urlsplit(self.path).query, headers={"Range": self.headers["Range"]} if self.headers.get("Range") else {})
            got = link.getresponse()
            self.send_response(got.status)
            for key in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Content-Disposition"):
                if got.headers.get(key):
                    self.send_header(key, got.headers[key])
            # Whatever is in the file, the browser may show it but never run it
            for key, value in {**HEADERS, "Content-Security-Policy": "default-src 'none'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'; sandbox", "Cache-Control": "private, no-cache"}.items():
                self.send_header(key, value)
            self.end_headers()
            while self.command != "HEAD" and (piece := got.read(1 << 18)):
                self.wfile.write(piece)
        except (ConnectionResetError, BrokenPipeError):
            self.close_connection = True  # the person went on to something else
        except (OSError, http.client.HTTPException):
            self.close_connection = True
            with contextlib.suppress(OSError):
                self.reply(503, {"error": "The file explorer does not answer."})
        finally:
            link.close()

    def pass_on(self, path, body, size):
        """A question for the file explorer. Its answer is small."""
        link = _Files()
        try:
            link.request("POST", path, body, {"Content-Length": str(size), "Content-Type": "application/octet-stream"})
            got = link.getresponse()
            said = got.read()
            if b'"scan"' in said:  # something changed in Nextcloud's folder
                about = json.loads(said)
                helper({"op": "cloud_seen", "paths": [*(about.get("scan") or []), *(p for j in about.get("jobs") or [] for p in j.get("scan") or [])]})
            return self.reply(got.status, said, extra=[("Cache-Control", "no-store")])
        except (OSError, http.client.HTTPException):
            self.close_connection = True
            return self.reply(503, {"error": "The file explorer is not running yet. Try again in a moment."})
        finally:
            link.close()

    def do_POST(self):
        if self.turned_away():
            return None
        size, upload = self.headers.get("Content-Length", ""), self.path.startswith("/api/upload?")
        if upload and size.isdigit() and int(size) <= PIECE and self.headers.get("X-OneClickarr") == "1" and self.me() is not None:
            return self.pass_on("/upload?" + self.path.split("?", 1)[1], _Some(self.rfile, int(size)), int(size))
        if self.path == "/api/picture" and size.isdigit() and int(size) <= PICTURE and self.headers.get("X-OneClickarr") == "1" and self.me() is not None:
            got = helper({"op": "picture", "set": base64.b64encode(self.rfile.read(int(size))).decode()})
            return self.reply(200 if got.get("ok") else 503 if got.get("away") else 409, got, extra=[("Cache-Control", "no-store")])
        if not size.isdigit() or int(size) > 150_000:
            self.close_connection = True
            return self.reply(413, {"error": "Too large."})
        raw = self.rfile.read(int(size))
        # A page from somewhere else can't send this header, so it can't press buttons here
        if self.headers.get("X-OneClickarr") != "1":
            return self.reply(403, {"error": "Open OneClickarr itself to do this."})
        try:
            ask = json.loads(raw)
            if not isinstance(ask, dict):
                raise ValueError
        except ValueError:
            return self.reply(400, {"error": "This request can't be read."})
        keeper, path, who = self.server.keeper, self.path, self.client_address[0]
        if path in ("/api/create", "/api/login"):
            password, person = str(ask.get("password", "")), keeper.person(str(ask.get("name") or "")[:100]) if path == "/api/login" else None
            wrong = keeper.create(str(ask.get("code", "")), password, who) if path == "/api/create" else keeper.check(password, who, person if person is not False else "nobody")
            if wrong:
                several = path == "/api/login" and wrong == "Wrong password." and keeper.admins().get("people")
                return self.reply(403, {"error": "This name and password don't belong together." if several and ask.get("name") else "Wrong password. Admins type their name too." if several else wrong})
            token, key, pass_ = keeper.open_session(person)
            return self.reply(200, {"ok": True, "key": key, "pass": pass_}, extra=[self.cookie(token), ("Cache-Control", "no-store")])
        me = self.me()
        if me is None:
            return self.reply(401, {"error": "Sign in first."})
        ask.pop("by", None)
        if path == "/api/logout":
            keeper.end_session(self.token())
            return self.reply(200, {"ok": True}, extra=[self.cookie("")])
        if path == "/api/password" and me:  # an admin has one password, here and in the apps
            wrong = keeper.check(str(ask.get("old", "")), who, me)
            if wrong:
                return self.reply(403, {"error": wrong})
            got = helper({"op": "people", "what": "word", "id": me, "password": str(ask.get("new", "")), "by": me})
            return self.reply(200 if got.get("ok") else 409, got)
        if path == "/api/password":
            wrong = keeper.change(str(ask.get("old", "")), str(ask.get("new", "")), who)
            return self.reply(403, {"error": wrong}) if wrong else self.reply(200, {"ok": True})
        if path == "/api/files":
            if me and names_computer(ask):
                return self.reply(403, {"error": ONLY_OWNER})
            body = json.dumps(ask).encode()
            return self.pass_on("/do", body, len(body))
        if path == "/api/prices":
            return self.reply(200, self.server.prices.answer(ask.get("now") is True), extra=[("Cache-Control", "no-store")])
        if path == "/api/delete":  # can't be undone, so being signed in is not enough
            wrong = keeper.check(str(ask.get("password", "")), who, me or None)
            if wrong:
                return self.reply(403, {"error": wrong})
            ask = {"op": "remove_other", "name": ask.get("other")} if ask.get("other") else {"op": "shred", "trash": ask.get("trash")} if ask.get("trash") else {"op": "delete", "app": ask.get("app"), "forever": ask.get("forever") is True}
        elif path == "/api/topic":  # every phone has to follow the new one, and nobody else should be able to turn the messages away
            wrong = keeper.check(str(ask.get("password", "")), who, me or None)
            if wrong:
                return self.reply(403, {"error": wrong})
            ask = {"op": "topic", "what": ask.get("what"), **{k: ask[k] for k in ("topic", "token") if k in ask}, "sure": True}
        elif path == "/api/disks":  # an empty disk is prepared, or takes the place of a broken one
            wrong = keeper.check(str(ask.get("password", "")), who, me or None)
            if wrong:
                return self.reply(403, {"error": wrong})
            ask = {"op": "disks", "what": ask.get("what"), **{k: ask[k] for k in ("disks", "disk", "id", "way", "name", "uneven", "seals") if k in ask}, "sure": True}
        elif path == "/api/looking":  # off: OneClickarr may change things from now on. on: backups and repairs stop
            wrong = keeper.check(str(ask.get("password", "")), who, me or None)
            if wrong:
                return self.reply(403, {"error": wrong})
            ask = {"op": "look_only", "on": ask.get("on") is True, **({"leave": ask["leave"]} if "leave" in ask else {}), "sure": True}
        elif path == "/api/key":  # whoever has it can read every backup
            wrong = keeper.check(str(ask.get("password", "")), who, me or None)
            if wrong:
                return self.reply(403, {"error": wrong})
            ask = {"op": "backup_key"}
        elif path == "/api/boss":  # only with the password of the owner, who is the only one who can do this
            wrong = "Only the owner of this server can decide who is an admin." if me else keeper.check(str(ask.get("password", "")), who)
            if wrong:
                return self.reply(403, {"error": wrong})
            ask = {"op": "people", "what": "boss", "id": ask.get("id"), "on": True, "sure": True}
        elif path != "/api/do" or ask.get("op") not in OPS:
            return self.reply(404, {"error": "Unknown request."})
        else:
            ask.pop("sure", None)  # only for what the password was typed for
        got = helper({**ask, "by": me} if me else ask)
        return self.reply(200 if got.get("ok") else 503 if got.get("away") else 409, got, extra=[("Cache-Control", "no-store")])


def main():
    logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(message)s")
    safe.stop_when_told()
    server = Server(("0.0.0.0", 8484), Page)
    server.keys, server.keeper = Keys("/door/seal.pem"), Keeper()
    with open(os.path.join(os.path.dirname(STATIC), "catalog", "choose.json"), encoding="utf-8") as f:
        server.prices = Prices(DATA, json.load(f))
    if not server.keeper.saved.get("hash"):
        log.info("Setup code: %s", CODE)
    log.info("Ready on port 8484")
    server.serve_forever(60)


if __name__ == "__main__":
    main()
