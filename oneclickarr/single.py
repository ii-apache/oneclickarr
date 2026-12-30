"""One login for all apps (single sign-on). Authelia from the App store asks who somebody is, and the apps ask Authelia.

Nothing depends on it: every app keeps its own login as well, so when Authelia is off, everybody still gets in. Accounts are only
matched, never made here, so nobody gets into an app they were not given (see people.py). How each app is told is in single_apps.py.
"""
import base64
import contextlib
import functools
import hashlib
import json
import logging
import os
import re
import secrets
import sqlite3
import time
import uuid

from . import connect, engine, x509
from .drives import No
from .net import Refused, ask
from .seal import write

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
AT = f"{HOME}/config/authelia"
LINKS = {}  # {app: how it is told}, filled by single_apps.py
BACK = {}  # {app: how it is told that this is over}
CLIENTS = {}  # {app: {"to": [where it may come back to, behind its address], "more": [whole addresses], "auth", "pkce", "owner", "fixed", "safe", "each"}}


def scrambled(password, salt=None):
    """The way Authelia keeps a password (PBKDF2 with SHA-512)."""
    salt = salt or secrets.token_bytes(16)
    text = lambda b: base64.b64encode(b).decode().rstrip("=").replace("+", ".")  # noqa: E731
    return f"$pbkdf2-sha512$310000${text(salt)}${text(hashlib.pbkdf2_hmac('sha512', password.encode(), salt, 310000))}"


@functools.lru_cache(64)  # it takes a good moment on purpose, and is asked every minute
def fits(password, mixed):
    try:
        salt = mixed.split("$")[3].replace(".", "+")
        return scrambled(password, base64.b64decode(salt + "=" * (-len(salt) % 4))) == mixed
    except (IndexError, ValueError):
        return False


def config(me, clients, keys):
    """The settings of Authelia. me: {"at": number of this computer, "port", "name", "session", "storage", "mark"}. JSON is YAML too."""
    to = f"https://{me['at']}:{me['port']}"
    lasts = {"expiration": "12 hours", "inactivity": "12 hours", "remember_me": "3 months"}
    return f"# Written by OneClickarr. Certificate {me['mark']}\n" + json.dumps({
        "theme": "auto", "default_2fa_method": "", "log": {"level": "warn"}, "telemetry": {"metrics": {"enabled": False}}, "ntp": {"disable_startup_check": True},
        "server": {"address": "tcp://0.0.0.0:9091/", "tls": {"certificate": "/seal/server.crt", "key": "/seal/server.key"}},
        "session": {"secret": me["session"], "cookies": [{"name": "oneclickarr_login", "domain": me["at"], "authelia_url": to, **lasts}], **lasts},
        "storage": {"encryption_key": me["storage"], "local": {"path": "/config/db.sqlite3"}},
        "notifier": {"disable_startup_check": True, "filesystem": {"filename": "/config/notice.txt"}},
        "authentication_backend": {"password_reset": {"disable": True}, "password_change": {"disable": True}, "file": {"path": "/config/users.yml", "watch": True, "search": {"email": True}}},
        "access_control": {"default_policy": "one_factor"},
        "regulation": {"max_retries": 6, "find_time": "2 minutes", "ban_time": "5 minutes"},
        "identity_providers": {"oidc": {
            "hmac_secret": keys["hmac"], "jwks": [{"key_id": "one", "algorithm": "RS256", "use": "sig", "key": keys["rsa"]}],
            "lifespans": {"access_token": "1 hour", "authorize_code": "1 minute", "id_token": "1 hour", "refresh_token": "90 days"},
            "authorization_policies": {"owner": {"default_policy": "deny", "rules": [{"policy": "one_factor", "subject": "group:admins"}]}},
            "claims_policies": {"all": {"id_token": ["email", "email_verified", "preferred_username", "name", "groups"]}},
            "clients": clients or [{"client_id": "nobody", "client_name": "Nobody", "client_secret": scrambled("nobody", b"0" * 16), "redirect_uris": ["https://localhost/"], "authorization_policy": "one_factor"}]}}}, indent=1) + "\n"


class Single:
    single_url = None

    def single_mine(self):
        return "authelia" in self.state["apps"] and not self.brought("authelia") and self.seal_on()

    def single_on(self):
        return self.single_mine() and not self.state["apps"]["authelia"].get("off")

    def single_at(self):
        """The address that every device at home and every app can reach, also without any name."""
        return f"https://{self.my_address()}:{self.state['apps']['authelia']['port']}"

    def origins(self, a):
        """Every address under which somebody can open this app, so that signing in leads back to where they came from."""
        own, host, net, out = self.state["apps"][a], self.host_name(), self.tailnet or {}, []
        names = [*self.home_addresses(), self.state["settings"]["host"], *([host, f"{host}.local", f"{host}.lan", f"{host}.{self.care('names')['ending']}"] if host else []), "localhost", "127.0.0.1", net.get("name"), (net.get("name") or "").split(".")[0], *(net.get("ips") or [])]
        for n in dict.fromkeys(n for n in names if n):
            n = f"[{n}]" if ":" in n else n
            out += [f"http://{n}:{own['port']}"] if not own.get("locked") else [f"https://{n}:{own['port']}"]
        if self.care("names")["on"]:
            out += [f"{kind}://{self.name_of(a)}" for kind in ("https", "http")]
        out += [f"https://{n}" for n in self.state.get("locks", {}).get("mine", {}) if n.split(".")[0] == a]
        with contextlib.suppress(AttributeError, KeyError, TypeError):  # names the person made themselves
            out += [f"{kind}://{n}" for n, to in (self.already.get("names") or {}).get("for", {}).items() if to == f"app:{a}" for kind in ("https", "http")]
        return list(dict.fromkeys(o for o in out if re.fullmatch(r"https?://[\w.\[\]:-]+", o)))

    def has_lock(self, a):
        """Can this app be opened with https and its easy name?"""
        return bool(any(n.split(".")[0] == a for n in self.state.get("locks", {}).get("mine", {})) or self.state["apps"][a].get("locked") or self.names_locked() and self.name_of(a) in self.state.get("names", {}).get("told", {}))

    def base_of(self, a):
        """The address an app gets told when it can only know one ("fixed"): its number, which works on every device at home."""
        return f"{'https' if self.state['apps'][a].get('locked') else 'http'}://{self.my_address()}:{self.state['apps'][a]['port']}"

    def single_apps(self):
        return [a for a in CLIENTS if a in self.state["apps"] and not self.brought(a)]

    def client_secret(self, a):
        """One secret for each app, which never changes while it is there."""
        kept = self.state["apps"]["authelia"].setdefault("clients", {})
        if a not in kept:
            kept[a] = {"secret": secrets.token_urlsafe(36)}
            kept[a]["mixed"] = scrambled(kept[a]["secret"])
        return kept[a]

    def write_single(self):
        """Writes who may sign in and which apps may ask. True when Authelia has to start again for it."""
        own = self.state["apps"]["authelia"]
        keys = own.setdefault("keys", {})
        if not keys.get("rsa"):
            keys.update(rsa=x509.rsa_key().decode(), hmac=secrets.token_hex(32))
        clients = []
        for a in self.single_apps():
            about, places = CLIENTS[a], self.origins(a)
            back = [o + path for path in about["to"] for o in places] + about.get("more", [])
            clients.append({"client_id": a, "client_name": self.apps[a]["name"], "client_secret": self.client_secret(a)["mixed"], "public": False, "authorization_policy": "owner" if about.get("owner") else "one_factor", "consent_mode": "implicit", "claims_policy": "all",
                            "redirect_uris": back, "scopes": ["openid", "profile", "email", "groups", "offline_access"], "response_types": ["code"], "grant_types": ["authorization_code", "refresh_token"], "require_pkce": bool(about.get("pkce")),
                            "token_endpoint_auth_method": about.get("auth", "client_secret_basic"), "access_token_signed_response_alg": "none", "userinfo_signed_response_alg": "none"})
        me = {"at": self.my_address(), "port": own["port"], "session": own["secrets"]["session"], "storage": own["secrets"]["storage"], "mark": (self.state.get("seal") or {}).get("mark")}
        os.makedirs(AT, exist_ok=True)
        self.write_users()
        text = config(me, clients, keys).encode()
        now = None
        with contextlib.suppress(OSError), open(f"{AT}/configuration.yml", "rb") as f:
            now = f.read()
        if now == text:
            return False
        write(f"{AT}/configuration.yml", text, 0o600)
        return True

    def write_users(self):
        """Authelia reads this file again by itself when it changes."""
        kept = {}
        with contextlib.suppress(OSError, ValueError), open(f"{AT}/users.yml", encoding="utf-8") as f:
            kept = json.loads(f.read())["users"]
        login, out = self.state["login"], {}
        people = [{"name": login["user"], "show": login["user"], "password": login["password"], "email": login.get("email") or f"{login['user']}@example.com", "boss": True}] + [p for p in self.state.get("people", {}).values() if p.get("password")]
        for p in people:
            old = kept.get(p["name"], {}).get("password", "")
            if p["name"] not in out:
                out[p["name"]] = {"displayname": p.get("show") or p["name"], "password": old if old and fits(p["password"], old) else scrambled(p["password"]), "email": p["email"], "groups": ["admins", "users"] if p.get("boss") else ["users"]}
        if out != kept:
            write(f"{AT}/users.yml", json.dumps({"users": out}, indent=1, ensure_ascii=False).encode(), 0o600)

    def tell_single(self):
        """Somebody came, went or has a new password. That has to count at once, also at the one login."""
        if self.single_on() and not self.state.get("look_only"):
            with contextlib.suppress(OSError):
                self.write_users()

    def ready_single(self):
        """Before an app is told: Authelia knows it and answers."""
        if self.write_single():
            engine.command(["restart", "oneclickarr-authelia"], timeout=60)
        end = time.time() + 60
        while time.time() < end:
            with contextlib.suppress(Refused, ValueError):
                if ask(f"{self.box().url('authelia')}/api/health", timeout=4).status == 200:
                    return
            time.sleep(1)
        raise connect.Snag("Authelia does not answer yet.")

    def keep_single(self):
        """An app came or went, a person got a new password, or this computer has another address or certificate."""
        if not self.single_on() or self.state.get("look_only") or self.health.get("authelia", {}).get("state") not in ("running", "problem"):
            return None
        if self.busy_now():
            return "busy"
        own, at = self.state["apps"]["authelia"], self.single_at()
        if self.write_single():
            engine.command(["restart", "oneclickarr-authelia"], timeout=60)
        moved = [a for a in self.single_apps() if a in LINKS and own.get("told", {}).get(a) not in (None, self.told_of(a))]
        if moved and self.not_just_now("single", at, moved):
            self.queue("Telling your apps about the one login", lambda job: self.do_connect(job, moved), moved, quiet=True)
        return None

    def told_of(self, a):
        names = " ".join(n for n, _ in self.single_people()) if CLIENTS[a].get("each") else ""
        return f"{self.single_at()} {self.base_of(a)} {names}".strip()

    def single_people(self):
        """[(name, address)] of everybody who can sign in."""
        login = self.state["login"]
        return [(login["user"], login.get("email") or f"{login['user']}@example.com")] + [(p["name"], p["email"]) for p in self.state.get("people", {}).values() if p.get("password") and p["name"] != login["user"]]

    def single_number(self, name):
        """What Authelia calls somebody towards the apps. It never changes, so careful apps go by it. Made here when somebody has none yet."""
        def look():
            with contextlib.closing(sqlite3.connect(f"file:{AT}/db.sqlite3?mode=ro", uri=True, timeout=5)) as db:
                return db.execute("select identifier from user_opaque_identifier where service = 'openid' and sector_id = '' and username = ?", (name,)).fetchone()
        try:
            got = look()
            if not got:
                worked, text = engine.command(["exec", "oneclickarr-authelia", "authelia", "storage", "user", "identifiers", "add", name, "--identifier", str(uuid.uuid4()), "--config", "/config/configuration.yml"], timeout=60)
                got = look()
                if not got:
                    raise connect.Snag(f"Authelia did not take {name}: {text[-160:]}")
            return got[0]
        except sqlite3.Error as e:
            raise connect.Snag("Authelia is not ready yet.") from e

    def link_single(self, a):
        """How a connection between an app and Authelia is made, for connect.pairs()."""
        def how(box):
            self.ready_single()
            one = self.client_secret(a)
            LINKS[a](box, {"issuer": self.single_at(), "id": a, "secret": one["secret"], "base": self.base_of(a), "word": "Sign in with one login", "locked": self.has_lock(a), "people": [(name, mail, self.single_number(name)) for name, mail in self.single_people()] if CLIENTS[a].get("each") else []})
            self.state["apps"]["authelia"].setdefault("told", {})[a] = self.told_of(a)
        return how

    def end_single(self, job):
        """Before Authelia goes: no app may offer a button that leads nowhere."""
        box = self.box()
        for a in list(self.state["apps"].get("authelia", {}).get("told", {})):
            if a in self.state["apps"] and a in BACK and not self.state["apps"][a].get("off"):
                self.step(job, f"{self.apps[a]['name']} goes back to its own login")
                try:
                    connect.attempt(lambda b, a=a: BACK[a](b), box, tries=2)
                except connect.Snag as e:
                    log.info("%s keeps the button of the one login: %s", a, e)
            self.state["apps"]["authelia"]["told"].pop(a, None)
        with self.lock:
            links = self.state.get("links", {})
            for k in [k for k in links if k.endswith(" authelia")]:
                links.pop(k)
            self.save()

    def op_single(self, ask_):
        """The switch in Settings: Authelia is installed or started, or everything goes back."""
        own = self.state["apps"].get("authelia")
        if ask_.get("on"):
            if not self.seal_on():
                raise No("This needs Certificates made by this server. Switch them on first, under Network.")
            if own:
                return {"job": self.queue("Switching on one login for all apps", lambda job: (self.do_power(job, "authelia", "start"), self.do_connect(job, ["authelia"])), ["authelia"])} if own.get("off") else {}
            plan = self.plan(["authelia"], {"authelia": ask_.get("more") or {}})
            self.place_widgets(["authelia"], ask_.get("widgets"))
            return {"job": self.queue("Switching on one login for all apps", lambda job: self.do_install(job, plan), ["authelia"])}
        if not own or own.get("off"):
            return {}
        return {"job": self.queue("Switching off one login for all apps", lambda job: self.do_power(job, "authelia", "stop"), ["authelia"])}

    def single_view(self):
        own = self.state["apps"].get("authelia")
        told = sorted(a for a in (own or {}).get("told", {}) if a in self.state["apps"])
        return {"on": self.single_on(), "there": bool(own), "can": list(CLIENTS), "told": told, "fixed": {a: f"{self.base_of(a)}/" for a in told if CLIENTS[a].get("fixed")}, "safe": [a for a in told if CLIENTS[a].get("safe")]}
