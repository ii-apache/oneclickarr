"""Nginx Proxy Manager from the App store does the names: the easy addresses at home, and names with a lock at the person's own domain.

OneClickarr writes down which entries it made (by their number) and touches no others.
"""
import contextlib
import logging
import os
import re
import secrets
import sqlite3
import urllib.parse

from . import already, catalog, connect, engine, safe
from .drives import No
from .net import Refused, ask

log = logging.getLogger("oneclickarr")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")


def talk(box):
    url, (user, password) = box.url("proxy"), box.login("proxy")
    try:
        token = ask(f"{url}/api/tokens", "POST", {"identity": user, "secret": password}).json().get("token")
    except Refused as e:
        if e.status in (400, 401, 403):
            raise connect.Stranger("Nginx Proxy Manager does not accept this login. Was it changed there?") from None
        raise
    if not token:
        raise connect.Snag("The login of Nginx Proxy Manager asks for a second code, which OneClickarr can't type.")
    head = {"Authorization": f"Bearer {token}"}
    call = lambda path, method="GET", data=None: ask(f"{url}/api/nginx/{path}", method, data, headers=head, timeout=40).json()  # noqa: E731
    call.send = lambda path, raw, kind: ask(f"{url}/api/nginx/{path}", "POST", raw=raw, headers={**head, "Content-Type": kind}, timeout=60).json()
    return call


DOOR = "/.oneclickarr/"  # what OneClickarr answers on the names of the apps, see enter.py
PLAIN = "client_max_body_size 0;"
STAY = "proxy_redirect http://$host/ $scheme://$host/;"  # some apps, such as Sonarr, answer an https call with a way to http
HEADS = "proxy_set_header Host $host; proxy_set_header X-Forwarded-Host $host; proxy_set_header X-Forwarded-Proto $scheme; proxy_set_header X-Forwarded-For $remote_addr;"


def besides(name, to, door):
    """What an entry knows besides the way to the app: the door of OneClickarr (enter.py), and for Bindery the name that it was called with."""
    out = [PLAIN, STAY]
    if door and to != door:
        out.append(f"location {DOOR} {{ {HEADS} proxy_pass {door}; }}")
    if name.split(".")[0] == "bindery":
        out.append(f"location /api/v1/auth/oidc/ {{ {HEADS} proxy_pass $forward_scheme://$server:$port; }}")
    return "\n".join(out)


def sync(call, want, mine, door=None):
    """want: {name: (where it leads, number of the certificate or 0[, does http lead to https])}, mine: {name: number of the entry OneClickarr made}. Returns the new mine."""
    now, out = {e["id"]: e for e in call("proxy-hosts")}, {}
    for name, number in mine.items():
        entry = now.get(number)
        if entry and name in entry["domain_names"] and name not in want:
            call(f"proxy-hosts/{number}", "DELETE")
            now.pop(number)
        elif entry and name in entry["domain_names"]:
            out[name] = number
    theirs = {n for i, e in now.items() if i not in out.values() for n in e["domain_names"]}
    for name, (to, lock, *how) in want.items():
        if name in theirs:
            continue  # the person has an entry of their own for it
        at = urllib.parse.urlsplit(to)
        body = {"domain_names": [name], "forward_scheme": at.scheme, "forward_host": at.hostname, "forward_port": at.port or (443 if at.scheme == "https" else 80), "certificate_id": lock, "ssl_forced": bool(lock) and how != [False], "http2_support": bool(lock), "allow_websocket_upgrade": True}
        if name in out:
            old = now[out[name]]
            more = besides(name, to, door)
            if old.get("advanced_config") != more and (old.get("advanced_config") or PLAIN).startswith(PLAIN) and all(x in (PLAIN, STAY, "") or x.startswith(("location " + DOOR, "location /api/v1/auth/oidc/")) for x in (old.get("advanced_config") or "").split("\n")):  # nothing of the person in it
                call(f"proxy-hosts/{out[name]}", "PUT", {"advanced_config": more})
            if any(old.get(k) != body[k] for k in ("forward_scheme", "forward_host", "forward_port", "certificate_id") + (("ssl_forced",) if how and lock != old.get("certificate_id") else ())):  # what else the person changed in it stays
                call(f"proxy-hosts/{out[name]}", "PUT", {k: body[k] for k in ("forward_scheme", "forward_host", "forward_port", "certificate_id", *(("ssl_forced", "http2_support") if lock != old.get("certificate_id") else ()))})
        else:
            out[name] = call("proxy-hosts", "POST", {**body, "hsts_enabled": False, "hsts_subdomains": False, "block_exploits": True, "caching_enabled": False, "access_list_id": 0, "advanced_config": besides(name, to, door), "locations": [], "meta": {}})["id"]
    return out


def domain(certs):
    """The person's own domain with a certificate for every name in it: (domain, number), or None."""
    for c in sorted(certs, key=lambda c: -c["id"]):
        for name in c["names"]:
            if re.fullmatch(r"\*(\.[a-z0-9-]+){2,}", name):
                return name[2:], c["id"]
    return None


def vault_name(mine):
    name = next((n for n in mine if n.startswith("vaultwarden.")), None)
    return {"DOMAIN": f"https://{name}"} if name else {}


def hand_in(call, send, had, mark, cert, key):
    """Gives Nginx Proxy Manager the certificate that this server made. had: {"id", "mark"} from the last time. Returns the new one."""
    there = {c["id"] for c in call("certificates")}
    number = had.get("id") if had.get("id") in there else None
    if number and had.get("mark") == mark:
        return had
    if not number:
        number = call("certificates", "POST", {"provider": "other", "nice_name": "Made by this server"})["id"]
    line = f"----{secrets.token_hex(12)}"
    parts = "".join(f'--{line}\r\nContent-Disposition: form-data; name="{name}"; filename="{name}.pem"\r\nContent-Type: application/x-pem-file\r\n\r\n{text}\r\n' for name, text in (("certificate", cert), ("certificate_key", key)))
    send(f"certificates/{number}/upload", parts + f"--{line}--\r\n", f"multipart/form-data; boundary={line}")
    return {"id": number, "mark": mark}


BEGIN, END = "# OneClickarr: the https doors of apps that only work with one. Do not change this part.", "# OneClickarr: end"


def door_text(doors):
    """What nginx reads for the apps that only work with https. doors: {port: where the app is}. Who comes with http is sent on to https on the same number."""
    out = [BEGIN]
    for port, to in sorted(doors.items()):
        out.append(f"""server {{
  listen {catalog.inner_door(port)} ssl;
  server_name _;
  ssl_certificate /seal/server.crt;
  ssl_certificate_key /seal/server.key;
  error_page 497 =307 https://$http_host$request_uri;
  error_page 502 504 = @starting;
  client_max_body_size 0;
  resolver 127.0.0.11 valid=10s ipv6=off;
  set $to {to};
  location / {{
    proxy_pass $to;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $http_connection;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto https;
    proxy_read_timeout 1h;
  }}
  location @starting {{
    default_type text/plain;
    add_header Retry-After 3 always;
    return 503 "This app is starting. Try it again in a moment.";
  }}
}}""")
    return "\n".join([*out, END]) + "\n" if doors else ""


def with_doors(old, doors):
    """The file for a person's own lines in Nginx Proxy Manager, with ours in it. Theirs stay as they are."""
    theirs = re.sub(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\n?", "", old, flags=re.S)
    return theirs + ("\n" if theirs and not theirs.endswith("\n") else "") + door_text(doors)


class Proxy:
    def write_doors(self, again=False):
        """Tells Nginx Proxy Manager about the apps that only work with https. again: there is a new certificate. False when it did not take it."""
        if not self.proxy_mine():
            return True
        path = f"{HOME}/config/proxy/data/nginx/custom/http.conf"
        doors = {own["port"]: f"http://{a}:{catalog.inside_port(self.apps[a], own)}" for a, own in self.state["apps"].items() if own.get("locked")}
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
        except OSError:
            old = ""
        new = with_doors(old, doors)
        if new == old and not (again and doors):
            return True
        os.makedirs(os.path.dirname(path), exist_ok=True)
        safe.write(path, new)
        if self.health.get("proxy", {}).get("state") != "running":
            return True  # it reads the file when it starts
        worked, text = engine.command(["exec", "oneclickarr-proxy", "sh", "-c", "nginx -t && nginx -s reload"], timeout=40)
        if not worked and new != old:
            if "/seal/" in text and "No such file" in text:  # a container from before an update, which is about to be made again
                log.info("The https doors wait until Nginx Proxy Manager starts again")
            else:
                log.warning("Nginx Proxy Manager did not take the https doors: %s", text[-400:])
            safe.write(path, old)
        return worked

    def proxy_ready(self):
        """Easy addresses, and apps that only work with https, go through Nginx Proxy Manager. Whoever has them from an older version of OneClickarr gets it by itself."""
        if self.state.get("look_only") or "proxy" in self.state["apps"] or self.in_line("proxy"):
            return
        if not self.care("names")["on"] and not (self.seal_on() and any(self.apps[a].get("lock") and not self.brought(a) for a in self.state["apps"])):
            return
        if self.busy_now() or not self.not_just_now("proxy"):
            return
        self.queue_install(self.plan(["proxy"], {}), "")

    def ports_back(self):
        """Nginx Proxy Manager was installed while another program had port 80 or 443. When they are free, it takes them."""
        own = self.state["apps"].get("proxy", {})
        if own.get("without") and self.proxy_up() and not self.busy_now():
            taken = self.ports_taken(but=("proxy",))
            left = [p for p in own["without"] if p in taken]
            if left != own["without"] and self.not_just_now("ports", left):
                with self.lock:
                    own["without"] = left
                    self.save()
                self.write_compose()
                self.up(["proxy"])

    def proxy_mine(self):
        """Nginx Proxy Manager is there and OneClickarr made it."""
        return "proxy" in self.state["apps"] and not self.brought("proxy")

    def proxy_up(self):
        return self.proxy_mine() and self.health.get("proxy", {}).get("state") == "running"

    def proxy_says(self, error):
        """Keeps what went wrong with the names on the page of the app, until it works."""
        own = self.state["apps"].get("proxy", {})
        own["snags"] = [s for s in own.get("snags", []) if not s.startswith("Names: ")] + ([f"Names: {connect.plain(error)[:200]}"] if error else [])
        if error:
            raise No(f"Nginx Proxy Manager did not take the names: {connect.plain(error)[:200]}") from None

    locks_at = None

    def wanted_locks(self):
        """{name: (where it leads, certificate)} for every app, when there is a certificate for the whole domain."""
        if self.proxy_mine() and self.care("locks")["on"]:
            with contextlib.suppress(OSError, ValueError, sqlite3.Error):  # read from its file, so a new certificate is seen within a minute
                self.locks_at = domain(already.from_npm(f"{HOME}/config/proxy/data")[1])
        else:
            self.locks_at = None
        at = self.locks_at
        return {f"{name.split('.')[0]}.{at[0]}": (to, at[1]) for name, to in self.wanted_names().items() if not name.startswith("proxy.")} if at else {}

    def use_locks(self, new, old):
        """The switch works right away, not at the next look."""
        if new["on"] != old["on"] and self.proxy_up() and not self.state.get("look_only"):
            self.queue("Giving your apps names with a lock" if new["on"] else "Taking the names with a lock away", self.do_locks, ["proxy"], quiet=True)

    def do_locks(self, job):
        want = self.wanted_locks()
        self.step(job, "Telling Nginx Proxy Manager")
        try:
            mine = sync(talk(self.box()), want, self.state.get("locks", {}).get("mine", {}), self.state.get("names", {}).get("door"))
            self.proxy_says(None)
        except (Refused, connect.Snag, OSError) as e:
            self.proxy_says(e)
        self.locks_told(job, mine, want)

    def locks_told(self, job, mine, want):
        """At home, AdGuard Home knows the way to the names, so nothing has to be typed at the company the domain is from."""
        had, at = self.state.get("locks", {}), self.my_address()
        told = {n: at for n in mine} if "adguard" in self.state["apps"] and not self.state["apps"]["adguard"].get("off") else {}
        with contextlib.suppress(No):
            self.tell_adguard(told, had.get("told", {}))
        fresh = sorted(mine) != sorted(had.get("mine", {}))
        with self.lock:
            self.state["locks"] = {"mine": mine, "want": {n: list(v) for n, v in want.items()}, "told": told}
            self.save()
        self.show_safe()
        if mine and fresh:
            self.tell_new_names(lambda text: self.step(job, text))
        if "vaultwarden" in self.state["apps"] and not self.brought("vaultwarden"):
            self.box().give("vaultwarden", "locks", self.vault_at())
        self.already_at = 0  # so the Open buttons know them soon

    def keep_locks(self):
        if self.state.get("look_only"):
            return None
        if self.busy_now():
            return "busy"
        had = self.state.get("locks", {})
        if had.get("mine") and not self.proxy_mine():
            self.queue("Taking the names with a lock away", lambda job: self.locks_told(job, {}, {}), quiet=True)
        if not self.proxy_up():
            return None
        want, adguard, at = self.wanted_locks(), self.health.get("adguard", {}).get("state") == "running", self.my_address()
        stale = adguard and had.get("mine") and had.get("told") != {n: at for n in had["mine"]}
        if "vaultwarden" in self.state["apps"] and not self.brought("vaultwarden"):
            stale = stale or self.state["apps"]["vaultwarden"].get("env", {}).get("locks", {}) != self.vault_at()
        if ({n: list(v) for n, v in want.items()} != had.get("want", {}) or stale) and self.not_just_now("locks", want):
            self.queue("Giving your apps names with a lock" if want else "Taking the names with a lock away", self.do_locks, ["proxy"], quiet=True)
        return None
