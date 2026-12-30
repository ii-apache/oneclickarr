"""Away from home: the easy addresses through Tailscale, and the way in for the devices of family and friends.

The easy addresses lead to the address this computer has at home. So they work through Tailscale as soon as two things are
true: that one address can be reached through Tailscale (a "subnet route" to it, which its owner approves), and Tailscale
asks AdGuard Home for names with this ending ("split DNS"). Both can be seen from here, so the page says what is missing.
"""
import ipaddress
import json
import logging
import os
import re
import subprocess
import time
import urllib.parse

from . import engine, others
from .drives import No
from .net import ask_socket

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
SOCKETS = ("run/tailscale/tailscaled.sock", "var/snap/tailscale/common/socket/tailscaled.sock")
LASTS = 30 * 86400  # Tailscale ends an invitation that nobody used after 30 days


def nets(texts):
    out = []
    for t in texts or []:
        try:
            net = ipaddress.ip_network(t, strict=False)
        except ValueError:
            continue
        if net.prefixlen:  # everything (an exit node) is not a way to this computer, as it only counts for who picks it
            out.append(net)
    return out


def leads(texts, address):
    at = ipaddress.ip_address(address)
    return any(at.version == n.version and at in n for n in nets(texts))


def covered(status, address):
    """Can others in this Tailscale network reach the address? Through this computer, or another one that is on."""
    machines = [status.get("Self") or {}, *(p for p in (status.get("Peer") or {}).values() if p.get("Online"))]
    return any(leads([*(m.get("AllowedIPs") or []), *(m.get("PrimaryRoutes") or [])], address) for m in machines)


def who_knows(dns, ending, right):
    """Who does Tailscale ask for these names? ("ok" | "missing" | "other", the address). None when it can't be told."""
    if not isinstance(dns, dict) or "CurrentTailnet" not in dns and "SplitDNSRoutes" not in dns:
        return None, None
    routes = {k.strip(".").lower(): [str(r.get("Addr", "")) for r in v or []] for k, v in (dns.get("SplitDNSRoutes") or {}).items()}
    fits = [k for k in routes if routes[k] and (ending == k or ending.endswith("." + k))]
    asked = routes[max(fits, key=len)] if fits else [str(r.get("Addr", "")) for r in dns.get("Resolvers") or []]
    asked = [a.removesuffix(":53") for a in asked]
    if not asked:
        return "missing", None
    if all(a in right for a in asked):
        return "ok", asked[0]
    return ("other", next(a for a in asked if a not in right)) if fits else ("missing", None)


def is_invite(text):
    """A link that Tailscale made to let somebody in."""
    at = urllib.parse.urlsplit(text)
    return at.scheme == "https" and at.netloc in ("login.tailscale.com", "console.tailscale.com", "tailscale.com") and bool(re.fullmatch(r"/[\w/-]*(inv|share)[\w/-]*/[\w-]{6,200}/?", at.path)) and bool(re.fullmatch(r"[\w=&.%-]{0,200}", at.query)) and not at.fragment


class Far:
    # ---- Talking to Tailscale: the one of OneClickarr, or the one of the computer itself ----

    def tail(self, *words):
        if "tailscale" in self.state["apps"]:
            return engine.command(["exec", self.container("tailscale"), "tailscale", *words], timeout=15)
        if not any(ask_socket(f"{HOST}/{s}", "/localapi/v0/status?peers=false") for s in SOCKETS):
            name = others.tailscale_there()
            if name:
                return engine.command(["exec", name, "tailscale", *words], timeout=15)
        try:
            done = subprocess.run(["chroot", HOST, "tailscale", *words], capture_output=True, text=True, timeout=15, check=False)
            return done.returncode == 0, (done.stdout or done.stderr).strip()
        except (OSError, subprocess.SubprocessError) as e:
            return False, str(e)

    def tail_json(self, words, question=None):
        if question and "tailscale" not in self.state["apps"]:
            got = next((g for g in (ask_socket(f"{HOST}/{s}", question) for s in SOCKETS) if g), None)
        else:
            got = None
        if not got:
            worked, text = self.tail(*words)
            try:
                got = json.loads(text) if worked else None
            except ValueError:
                got = None
        return got if isinstance(got, dict) else None

    # ---- Easy addresses ----

    def look_far(self):
        """Offers the home address to Tailscale when that is wanted, and says what is still missing."""
        names, ours, net = self.care("names"), self.state.get("far_route"), self.tailnet or {}
        want = names["on"] and names["far"]
        if not net.get("on") or not want and not ours:
            return None
        prefs = self.tail_json(["debug", "prefs"], "/localapi/v0/prefs")
        if prefs is None:
            return {"route": None, "names": None} if want else None
        routes, quiet = [r for r in prefs.get("AdvertiseRoutes") or [] if nets([r])], bool(self.state.get("look_only"))
        at = self.my_address()
        if want and not re.fullmatch(r"\d+(\.\d+){3}", at):
            return {"route": None, "names": None}
        mine = f"{at}/32"
        status = self.tail_json(["status", "--json"], "/localapi/v0/status") if want else {}
        if status is None:
            return {"route": None, "names": None}
        through = want and covered(status, at)
        may = not net.get("host") or self.state.get("far_host")  # the Tailscale of the computer itself is only changed after a press of the button
        keep = [r for r in routes if r != ours or want and r == mine]
        if want and not through and may and not leads(keep, at):
            keep.append(mine)
        if keep != routes and may and not quiet:
            worked, text = self.tail("set", f"--advertise-routes={','.join(keep)}")
            if worked:
                with self.lock:
                    if want and mine in keep:
                        self.state["far_route"] = mine
                    else:
                        self.state.pop("far_route", None)
                    self.save()
                routes = keep
            else:
                log.warning("Tailscale did not take the address: %s", text[:300])
        elif ours and ours not in routes:
            with self.lock:
                self.state.pop("far_route", None)
                self.save()
        if not want:
            return None
        right = [at] if self.dns_at() else [at, net.get("ip")]
        knows, other = who_knows(self.tail_json(["dns", "status", "--json"]), names["ending"], right)
        return {"at": at, "route": "ok" if through else "waits" if leads(routes, at) else "offer" if not may else None, "names": knows, "other": other if knows == "other" else None}

    # ---- Family and friends ----

    @staticmethod
    def invite_view(one):
        return {"link": one["link"], "since": one["since"], "over": time.time() - one["since"] > LASTS} if one else None

    def invite_of(self, p):
        """The invitation that somebody can still use: their own, or the one for everybody."""
        for one in (p.get("invite"), self.state.get("invite")):
            if one and time.time() - one["since"] < LASTS:
                return one["link"]
        return None

    def op_far(self, ask_):
        what = ask_.get("what")
        if what == "offer":
            if not (self.care("names")["on"] and self.care("names")["far"]):
                raise No("Switch on the easy addresses first.")
            with self.lock:
                self.state["far_host"] = True
                self.save()
            self.far = self.look_far()
            if not self.far or self.far["route"] in ("offer", None):
                raise No("The Tailscale of this computer did not take it. Is it up to date?")
            return {}
        if what != "invite":
            raise No("Unknown request.")
        p, link, all_ = self.state.get("people", {}).get(str(ask_.get("id"))), str(ask_.get("link") or "").strip(), ask_.get("all") is True
        if not p:
            raise No("This person is not in the list any more.")
        if link and not is_invite(link):
            raise No("This is not an invitation from Tailscale. Press Share there, then Copy invite link, and paste what you copied. It starts with https://login.tailscale.com/")
        if link and not all_ and any(o is not p and (o.get("invite") or {}).get("link") == link for o in self.state["people"].values()):
            raise No("You gave this link to somebody else already. Make a new one, or make one that is reusable.")
        with self.lock:
            p.pop("invite", None)
            if link:
                one = {"link": link, "since": int(time.time())}
                if all_:
                    self.state["invite"] = one
                else:
                    p["invite"] = one
            elif self.state.get("invite"):
                self.state.pop("invite")
            self.save()
        self.note(f"{'A new way in' if link else 'Took away the way in'} for {'everybody' if all_ else p['show']}, through Tailscale")
        return {}

    def came_far(self, p, host):
        """Somebody opened their page with the name this server has in Tailscale. That only works through Tailscale."""
        host = re.sub(r":\d+$", "", str(host)).lower().rstrip(".")
        if host and host in {n.lower() for n in self.state.get("tailnet_names", [])}:
            if time.time() - p.get("far", 0) > 3600:
                with self.lock:
                    p["far"] = int(time.time())
                    self.save()
            return True
        return False
