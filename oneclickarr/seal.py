"""The home key: this server makes its own certificates, so every app has a lock (https) without buying a domain.

The key itself stays in the helper's folder and in the backup. The apps only get what is public (trust), and the few that show the
lock themselves get the certificate of this server (server).
"""
import contextlib
import hashlib
import logging
import os
import re
import ssl
import time

from . import proxy, x509

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
HOST = os.environ.get("HOST_ROOT", "/host")
OWN = f"{HOME}/helper/homekey"  # the key and its certificate. Nothing but the helper and the backup reads this
OUT = f"{HOME}/seal"
PUBLIC = next((p for p in ("/etc/ssl/certs/ca-certificates.crt", ssl.get_default_verify_paths().cafile, "/etc/ssl/cert.pem") if p and os.path.exists(p)), None)
FRESH = 60 * 86400  # a new one is made this long before the old one ends
MOST = 200  # names in one certificate


def write(path, body, mode, owner=None):
    """Whole or not at all, and never readable for others in between."""
    spare = f"{path}.new"
    with contextlib.suppress(FileNotFoundError):
        os.remove(spare)
    with os.fdopen(os.open(spare, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(body)
        f.flush()
        os.fsync(f.fileno())
    if owner:
        os.chown(spare, *owner)
    os.chmod(spare, mode)
    os.replace(spare, path)


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return b""


class Seal:
    seal_facts = None

    def seal_on(self):
        return self.care("seal")["on"] and bool(self.state.get("seal"))

    def host_name(self):
        """The name of this computer, as it is called at home."""
        with contextlib.suppress(OSError):
            with open(f"{HOST}/etc/hostname", encoding="utf-8") as f:
                name = f.read().strip().split(".")[0].lower()
                if re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", name) and name != "localhost":
                    return name
        return None

    def seal_names(self):
        """Everything this server is called: what somebody can type to get here."""
        host, ending = self.host_name(), self.care("names")["ending"]
        names = [*self.home_addresses(), self.state["settings"]["host"], *([host, f"{host}.local", f"{host}.{ending}", f"{host}.lan"] if host else []), "localhost", "127.0.0.1", f"login.{ending}", f"oneclickarr.{ending}", f"family.{ending}"]
        net = self.tailnet or {}
        names += [net.get("name"), (net.get("name") or "").split(".")[0], *(net.get("ips") or [])]
        names += [self.name_of(a) for a in self.apps] + sorted(self.wanted_names() if self.care("names")["on"] else {})
        own = [host] if host else []
        return [n for n in dict.fromkeys(str(n).lower() for n in names if n) if x509.may_vouch(n, own)][:MOST]

    def make_authority(self):
        if read(f"{OWN}/home.crt") and read(f"{OWN}/home.key"):
            return
        os.makedirs(OWN, mode=0o700, exist_ok=True)
        os.chmod(OWN, 0o700)
        host = self.host_name()
        cert, key = x509.authority(f"{(self.state['settings'].get('name') or host or 'Home')[:40]} (home key)", [host] if host else [])
        write(f"{OWN}/home.key", key, 0o600)
        write(f"{OWN}/home.crt", cert, 0o600)
        log.info("Made the home key")

    def make_seal(self):
        """Makes what is missing or runs out. True when there is a new certificate."""
        self.make_authority()
        home, now = read(f"{OWN}/home.crt"), read(f"{OUT}/server/server.crt")
        want, have = self.seal_names(), {"names": [], "until": 0}
        with contextlib.suppress(OSError, ValueError, KeyError, ssl.SSLError):
            have = x509.facts(now, OWN) if now and home in now and read(f"{OUT}/server/server.key") else have
        for folder, mode in ((OUT, 0o755), (f"{OUT}/trust", 0o755), (f"{OUT}/server", 0o700)):
            os.makedirs(folder, exist_ok=True)
            os.chmod(folder, mode)
        fresh = bool(set(want) - set(have["names"])) or have["until"] - time.time() < FRESH
        if fresh:
            old = [n for n in have["names"] if n not in want and x509.may_vouch(n)]
            cert, key = x509.for_names((home, read(f"{OWN}/home.key")), [*want, *old][:MOST])
            write(f"{OUT}/server/server.key", key, 0o600)
            write(f"{OUT}/server/server.crt", cert + home, 0o600)
            have = x509.facts(cert, OWN)
        public = read(PUBLIC).rstrip() if PUBLIC else b""
        for name, body in (("home.pem", home), ("all.pem", public + b"\n" + home), ("all.jks", x509.java_store(public + b"\n" + home))):
            if read(f"{OUT}/trust/{name}") != body:
                write(f"{OUT}/trust/{name}", body, 0o644)
        self.seal_facts = have
        for spot in ("/door", "/family"):  # OneClickarr's own two pages
            if os.path.isdir(spot):
                both = read(f"{OUT}/server/server.key") + read(f"{OUT}/server/server.crt")
                for name, body, mode in (("seal.pem", both, 0o400), ("home.pem", home, 0o444)):
                    if read(f"{spot}/{name}") != body:
                        write(f"{spot}/{name}", body, mode, (10001, 10001))
        return fresh

    def ready_seal(self):
        """Before the first app starts, so that every app has it from the beginning."""
        if self.state.get("settings") and not self.state.get("look_only") and self.care("seal")["on"] and not self.state.get("seal"):
            try:
                self.make_seal()
                self.state["seal"] = {"mark": self.seal_mark()}
            except (OSError, x509.Broken) as e:  # the apps work without it too
                log.warning("Could not make the certificates of this server: %s", e)

    def keep_seal(self):
        """Every minute: is there one, does it know every name, does it last long enough?"""
        if not self.state.get("settings"):
            return None
        self.show_safe()
        if self.state.get("look_only"):
            return None
        if not self.care("seal")["on"]:
            for spot in ("/door", "/family"):
                with contextlib.suppress(OSError):
                    os.remove(f"{spot}/seal.pem")
            return None
        fresh, first = self.make_seal(), not self.state.get("seal")
        if fresh or first:
            with self.lock:
                self.state["seal"] = {"mark": self.seal_mark()}
                self.save()
            log.info("A new certificate for this server, with %s names", len(self.seal_facts["names"]))
        if self.busy_now():
            return "busy"
        mark = self.state["seal"]["mark"]
        if self.tls_apps() and self.proxy_up() and self.state["seal"].get("shown") != mark and self.write_doors(again=True):
            with self.lock:
                self.state["seal"]["shown"] = mark
                self.save()
        if "vaultwarden" in self.tls_apps():
            self.box().give("vaultwarden", "locks", self.vault_at())
        return None

    def seal_mark(self):
        return f"{self.seal_facts['until']:.0f}-{len(self.seal_facts['names'])}" if self.seal_facts else ""

    # ---- Apps that show the lock themselves ----

    def tls_apps(self):
        """The apps that only work with a lock. They get it on their own number, from Nginx Proxy Manager."""
        return [a for a in self.state["apps"] if self.apps[a].get("lock") and not self.brought(a)] if self.seal_on() and self.proxy_mine() and not self.state["apps"]["proxy"].get("off") else []

    def vault_at(self):
        """Vaultwarden has to know its own address. The best one there is: a name everybody accepts, a name at home, the number."""
        out = proxy.vault_name(self.state.get("locks", {}).get("mine", {}))
        if out or not self.seal_on():
            return out
        name = self.name_of("vaultwarden")
        if self.state.get("names", {}).get("locked") and name in self.state["names"].get("told", {}):
            return {"DOMAIN": f"https://{name}"}
        return {"DOMAIN": f"http{'s' if 'vaultwarden' in self.tls_apps() else ''}://{self.my_address()}:{self.state['apps']['vaultwarden']['port']}"}

    def seal_view(self):
        f = self.seal_facts or {}
        return {"on": self.seal_on(), "names": bool(self.care("names")["on"] and self.state.get("names", {}).get("locked")), "until": f.get("until"), "print": self.seal_print()}

    seal_seen = None

    def seal_print(self):
        """What a person can compare on a device, in groups that can be read out."""
        home = read(f"{OWN}/home.crt")
        if not self.seal_seen or self.seal_seen[0] != home:
            text = hashlib.sha256(x509.der(home)).hexdigest().upper() if home else ""
            self.seal_seen = (home, " ".join(text[i:i + 4] for i in range(0, len(text), 4)))
        return self.seal_seen[1]
