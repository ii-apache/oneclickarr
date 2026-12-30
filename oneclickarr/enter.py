"""The Open button signs the owner in: OneClickarr knows the login of each app, signs in there, and hands the browser what the app
would have given it. The password itself never goes to the browser.

ENTER = {app: fn(box) -> {"cookies": [what the app sets]} or {"store": {what its page keeps}}}. Cookies work on every address, because
a browser shares them between all numbers of one computer. What a page keeps itself ("store") only works with an easy address, where
OneClickarr can answer on the app's own name.
"""
import concurrent.futures
import contextlib
import json
import logging
import re
import secrets
import threading
import time
import urllib.parse

from . import connect, engine
from .bosses import CLOSED, Theirs
from .connect import Snag, basic
from .drives import No
from .net import Refused, ask
from .proxy import DOOR

log = logging.getLogger("helper")
ROOM = 30  # seconds between pressing Open and arriving
PATIENCE = 6  # seconds a click waits for the sign-in. A browser asks one server only six things at a time, so a few slow apps would hold up the whole page
KEPT = 4 * 3600  # a sign-in is used again for this long, so that the apps don't collect them


def given(answer):
    return [v for k, v in answer.headers if k.lower() == "set-cookie"]


def form(box, app, path, values, headers=None, ok=(200, 302, 303)):
    got = ask(box.url(app) + path, "POST", form=values, headers={"Referer": box.url(app), "Accept": "text/html", **(headers or {})}, ok=False)
    if got.status not in ok or not given(got):
        raise Snag("It did not take the login.")
    return got


def arr(app):
    def go(box):
        user, password = box.login(app)
        got = form(box, app, "/login?returnUrl=/", {"username": user, "password": password, "rememberMe": "true"})
        if any(k.lower() == "location" and "loginFailed" in v for k, v in got.headers):
            raise Snag("It did not take the login.")
        return {"cookies": given(got)}
    return go


def page_token(box, app, path, find):
    """Forms that carry a word from the page before, which proves that somebody saw it."""
    first = ask(box.url(app) + path, headers={"Accept": "text/html"})
    word = re.search(find, first.body)
    if not word:
        raise Snag("Its sign-in page looks different.")
    return word.group(1).replace("&#43;", "+").replace("&#x3D;", "="), first


def merge(*lists):
    """The newest cookie of each name."""
    out = {}
    for one in lists:
        for c in one:
            out[c.split("=", 1)[0].strip()] = c
    return list(out.values())


def told(cookies):
    return "; ".join(c.split(";", 1)[0] for c in cookies)


def torrents(box):
    user, password = box.login("qbittorrent")
    return {"cookies": given(form(box, "qbittorrent", "/api/v2/auth/login", {"username": user, "password": password}, ok=(200, 204)))}


def news(box):
    user, password = box.login("sabnzbd")
    return {"cookies": given(form(box, "sabnzbd", "/login", {"username": user, "password": password, "remember_me": "1"}, ok=(302, 303)))}


def blocker(box):
    user, password = box.login("adguard")
    return {"cookies": given(ask(f"{box.url('adguard')}/control/login", "POST", {"name": user, "password": password}))}


def logs(box):
    user, password = box.login("dozzle")
    return {"cookies": given(form(box, "dozzle", "/api/token", {"username": user, "password": password}))}


def subtitles(box):
    user, password = box.login("bazarr")
    return {"cookies": given(form(box, "bazarr", "/api/system/account?action=login", {"username": user, "password": password}, ok=(200, 204)))}


def wishes(box):
    kind = ask(f"{box.url('seerr')}/api/v1/settings/public").json()
    if not kind["initialized"] or kind.get("mediaServerType") not in (2, 3):
        raise Snag("It signs in with Plex.")
    user, password = box.login("jellyfin" if kind["mediaServerType"] == 2 else "emby")
    return {"cookies": given(ask(f"{box.url('seerr')}/api/v1/auth/jellyfin", "POST", {"username": user, "password": password, "email": user}, timeout=30))}


def shelf(box):
    at = f"{box.url('calibre-web')}/api/v1/auth"
    first = ask(f"{at}/csrf")
    user, password = box.login("calibre-web")
    got = ask(f"{at}/login", "POST", {"username": user, "password": password, "remember": True}, headers={"Cookie": first.cookies(), "X-CSRFToken": first.json()["csrf_token"]})
    return {"cookies": merge(given(first), given(got))}


def comics(box):
    mail, password = box.login("komga")
    return {"cookies": given(ask(f"{box.url('komga')}/api/v2/users/me?remember-me=true", headers=basic(mail, password)))}


def games(box):
    first = ask(f"{box.url('romm')}/api/heartbeat")
    safe = next((c.split("=", 1)[1] for c in first.cookies().split("; ") if c.startswith("romm_csrftoken=")), "")
    got = ask(f"{box.url('romm')}/api/login", "POST", headers={**basic(*box.login("romm")), "Cookie": first.cookies(), "x-csrftoken": safe})
    return {"cookies": merge(given(first), given(got))}


def papers(box):
    word, first = page_token(box, "paperless", "/accounts/login/", r'name="csrfmiddlewaretoken" value="([^"]+)"')
    user, password = box.login("paperless")
    got = form(box, "paperless", "/accounts/login/", {"csrfmiddlewaretoken": word, "login": user, "password": password, "remember": "on"}, {"Cookie": first.cookies()}, ok=(302, 303))
    return {"cookies": merge(given(first), given(got))}


def photos(box):
    mail, password = box.login("immich")
    return {"cookies": given(ask(f"{box.url('immich')}/api/auth/login", "POST", {"email": mail, "password": password}))}


def books(box):
    user, password = box.login("bindery")
    return {"cookies": given(ask(f"{box.url('bindery')}/api/v1/auth/login", "POST", {"username": user, "password": password}))}


def port(box):
    user, password = box.login("portainer")
    return {"cookies": given(ask(f"{box.url('portainer')}/api/auth", "POST", {"Username": user, "Password": password}))}


def watchers(box):
    user, password = box.login("tautulli")
    more, first = {}, []
    with contextlib.suppress(Snag):  # versions before the end of 2026 have no such word
        word, page = page_token(box, "tautulli", "/auth/login", r'name="csrf-token" content="([^"]+)"')
        more, first = {"X-CSRF-Token": word, "Cookie": page.cookies()}, given(page)
    return {"cookies": merge(first, given(form(box, "tautulli", "/auth/signin", {"username": user, "password": password, "remember_me": "1"}, more)))}


def subtitles_made(box):
    user, password = box.login("lingarr")
    return {"cookies": given(ask(f"{box.url('lingarr')}/api/auth/login", "POST", {"username": user, "password": password}))}


def cloud(box):
    word, first = page_token(box, "nextcloud", "/login", r'data-requesttoken="([^"]+)"')
    user, password = box.login("nextcloud")
    got = form(box, "nextcloud", "/login", {"user": user, "password": password, "rememberme": "1", "timezone": "UTC", "timezone_offset": "0", "requesttoken": word}, {"Cookie": first.cookies(), "Origin": box.url("nextcloud")}, ok=(302, 303))
    if any(k.lower() == "location" and "/login" in v for k, v in got.headers):
        raise Snag("It did not take the login.")
    return {"cookies": merge(given(first), given(got))}


def listens(box):
    user, password = box.login("audiobookshelf")
    got = ask(f"{box.url('audiobookshelf')}/login", "POST", {"username": user, "password": password}, headers={"x-return-tokens": "false"})
    who = got.json()["user"]
    return {"cookies": given(got), "store": {"token": who.get("accessToken") or who["token"]}}


def music(box):
    user, password = box.login("navidrome")
    me = ask(f"{box.url('navidrome')}/auth/login", "POST", {"username": user, "password": password}).json()
    return {"store": {"token": me["token"], "userId": me["id"], "name": me["name"], "username": me["username"], "role": "admin" if me["isAdmin"] else "regular", "subsonic-salt": me["subsonicSalt"], "subsonic-token": me["subsonicToken"], "lastFMApiKey": "", "is-authenticated": "true"}}


JELLY = 'MediaBrowser Client="Jellyfin Web", Device="Browser", DeviceId="oneclickarr-open", Version="1"'  # a device of its own, so that it never ends the sign-in of the helper


def films(box):
    user, password = box.login("jellyfin")
    got = ask(f"{box.url('jellyfin')}/Users/AuthenticateByName", "POST", {"Username": user, "Pw": password}, headers={"Authorization": JELLY}).json()
    return {"jelly": {"token": got["AccessToken"], "user": got["User"]["Id"], "server": got["ServerId"]}}


def films_too(box):
    user, password = box.login("emby")
    device = "oneclickarr-open"
    got = ask(f"{box.url('emby')}/emby/Users/AuthenticateByName", "POST", {"Username": user, "Pw": password}, headers={"Authorization": f'Emby Client="Emby Web", Device="Browser", DeviceId="{device}", Version="1"'}).json()
    who = got["User"]["Id"]
    return {"store": {"_deviceId2": device, "servercredentials3": json.dumps({"Servers": [{"ManualAddress": box.origin, "ManualAddressOnly": True, "IsLocalServer": True, "Id": got["ServerId"], "UserId": who, "Type": "Server", "LastConnectionMode": 2, "DateLastAccessed": int(time.time() * 1000), "Users": [{"UserId": who, "AccessToken": got["AccessToken"]}]}]})}}


def reads(box):
    user, password = box.login("kavita")
    return {"store": {"kavita-user": json.dumps(ask(f"{box.url('kavita')}/api/Account/login", "POST", {"username": user, "password": password, "apiKey": ""}).json()), "kavita-lastlogin": user}}


def cleans(box):
    user, password = box.login("cleanuparr")
    got = ask(f"{box.url('cleanuparr')}/api/auth/login", "POST", {"username": user, "password": password}).json().get("tokens") or {}
    return {"store": {"access_token": got["accessToken"], "refresh_token": got["refreshToken"]}}


def names(box):
    user, password = box.login("proxy")
    got = ask(f"{box.url('proxy')}/api/tokens", "POST", {"identity": user, "secret": password}).json()
    return {"store": {"authentications": json.dumps([{"token": got["token"], "expires": got["expires"]}])}}


KUMA = """
const s = require("/app/node_modules/socket.io-client").io("http://127.0.0.1:3001", { reconnection: false, transports: ["websocket"] });
const end = (code, text) => { console.log(text); process.exit(code); };
setTimeout(() => end(1, "slow"), 15000);
s.on("connect_error", () => end(1, "closed"));
s.on("connect", () => s.emit("login", JSON.parse(process.env.WANT), (r) => (r.ok && r.token ? end(0, `token ${r.token}`) : end(1, "refused"))));
"""


def watches(box):
    user, password = box.login("uptime-kuma")
    worked, text = box.run("uptime-kuma", ["-e", "WANT"], ["node", "-e", KUMA], {"WANT": json.dumps({"username": user, "password": password})})
    if not worked:
        raise Snag("It did not take the login.")
    return {"store": {"token": text.rsplit("token ", 1)[1].strip()}}


def converts(box):
    user, password = box.login("tdarr")
    return {"store": {"accessToken": ask(f"{box.url('tdarr')}/api/v2/public/auth/login", "POST", {"username": user, "password": password}).json()["token"]}}


def home(box):
    from . import smarthome
    user, password = box.login("homeassistant")
    at, me = box.origin, f"{box.origin}/"
    flow = smarthome.raw(box, "/auth/login_flow", {"client_id": me, "handler": ["homeassistant", None], "redirect_uri": f"{me}?auth_callback=1"})
    got = smarthome.raw(box, f"/auth/login_flow/{flow['flow_id']}", {"client_id": me, "username": user, "password": password})
    if got.get("type") != "create_entry":
        raise Snag("It did not take the login, or it asks for a second code.")
    now = smarthome.raw(box, "/auth/token", form={"client_id": me, "grant_type": "authorization_code", "code": got["result"]})
    return {"store": {"hassTokens": json.dumps({**now, "hassUrl": at, "clientId": me, "expires": int(time.time() + now["expires_in"]) * 1000})}}


LASTS = ("uptime-kuma", "tdarr", "proxy", "homeassistant")  # their sign-ins stay good, also when somebody signs out in a browser


ENTER = {**{a: arr(a) for a in ("sonarr", "radarr", "lidarr", "prowlarr")}, "bazarr": subtitles, "qbittorrent": torrents, "sabnzbd": news, "adguard": blocker, "dozzle": logs, "seerr": wishes, "calibre-web": shelf, "komga": comics, "romm": games,
         "paperless": papers, "immich": photos, "bindery": books, "portainer": port, "tautulli": watchers, "lingarr": subtitles_made, "nextcloud": cloud, "audiobookshelf": listens, "navidrome": music, "jellyfin": films, "emby": films_too, "kavita": reads,
         "cleanuparr": cleans, "proxy": names, "uptime-kuma": watches, "tdarr": converts, "homeassistant": home, "jellystat": lambda box: {"store": {"token": connect.jellystat_pass(box)}}}

KEEPS = ("navidrome", "emby", "kavita", "cleanuparr", "proxy", "uptime-kuma", "tdarr", "homeassistant", "jellystat")  # their pages keep the sign-in themselves, so it takes an easy address


def fitting(cookie, lock):
    """The cookie of an app, for the address it is opened with."""
    parts = [p.strip() for p in cookie.split(";")]
    keep = [p for p in parts[1:] if not p.lower().startswith("domain=") and (lock or p.lower() != "secure" and p.lower().replace(" ", "") != "samesite=none")]
    if parts[0].startswith(("__Host-", "__Secure-")) and not lock or re.search(r"[\x00-\x20\x7f]", parts[0].split("=", 1)[0]):
        return None
    if not any(p.lower().startswith("path=") for p in keep):
        keep.append("Path=/")
    return "; ".join([parts[0], *keep])


class Enter:
    tickets, entered, entering = {}, {}, {}

    def sign_in_soon(self, a, origin, who):
        """The sign-in, if it comes quickly. A slow one goes on by itself, so that the next click has it. Never two at once for the same app and person."""
        mark = (a, origin, who["name"] if who else "")
        now = self.entering.get(mark)
        if not now:
            now = self.entering[mark] = concurrent.futures.Future()

            def go():
                try:
                    now.set_result(self.sign_in_for(a, origin, who))
                except Exception as e:  # the one who waits gets it
                    now.set_exception(e)
                finally:
                    self.entering.pop(mark, None)
            threading.Thread(target=go, daemon=True).start()
        return now.result(PATIENCE)

    def started_at(self, a):
        """When the container of an app came up."""
        with contextlib.suppress(engine.EngineError, KeyError, TypeError):
            return engine.inspect(self.container(a))["State"]["StartedAt"]
        return None

    def can_enter(self, a):
        own = self.state["apps"].get(a, {})
        if a == "jellyfin" and own.get("there"):  # its page can't take a sign-in from outside. The one of OneClickarr can, see catalog/jellyfin/files/start.html
            return False
        return self.care("enter")["on"] and not self.state.get("look_only") and a in ENTER and not own.get("off") and not self.needs_login(a)

    def op_enter(self, ask_):
        """The person pressed Open. Whatever goes wrong, the app opens, then with its own sign-in page."""
        who = self.admins().get(ask_.get("person"))
        a, to, host = str(ask_.get("app") or ""), str(ask_.get("to") or ""), str(ask_.get("host") or "").lower()
        own, at = self.state["apps"].get(a), urllib.parse.urlsplit(to)
        named = at.hostname in self.state.get("names", {}).get("told", {}) or at.hostname in self.state.get("locks", {}).get("mine", {})
        if own and at.scheme in ("http", "https") and at.hostname in self.names_of(a):
            return {"to": to}  # the person's own proxy leads there, which passes nothing of OneClickarr on
        with contextlib.suppress(ValueError):
            if own and at.scheme in ("http", "https") and at.hostname and (at.hostname == host and at.port == own.get("port") or named and at.port is None and at.hostname.split(".")[0] == a):
                return {"to": to, **(self.way_in(a, to, at, who) if self.can_enter(a) and not (who and a in CLOSED) else {})}
        raise No("This address does not belong to one of your apps.")

    def way_in(self, a, to, at, who=None):
        named, lock = at.port is None, at.scheme == "https"
        if not self.state.get("names", {}).get("door") if named else a in KEEPS:
            return {}
        try:
            got = self.sign_in_soon(a, f"{at.scheme}://{at.netloc}", who)
        except concurrent.futures.TimeoutError:
            log.info("Open %s without signing in: it takes too long just now", self.apps[a]["name"])
            return {}
        except (Refused, Snag, KeyError, ValueError, TypeError, IndexError, OSError) as e:
            log.info("Open %s without signing in: %s", self.apps[a]["name"], connect.plain(e)[:160])
            return {}
        cookies = [c for c in (fitting(c, lock) for c in got.get("cookies", [])) if c]
        if got.get("jelly"):
            return {"to": f"{at.scheme}://{at.netloc}/web/oneclickarr.html#{urllib.parse.urlencode(got['jelly'])}"}
        if not named:
            return {"cookies": cookies}
        now, ticket = time.time(), secrets.token_urlsafe(24)
        for k in [k for k, t in self.tickets.items() if t["until"] < now]:
            self.tickets.pop(k, None)
        self.tickets[ticket] = {"until": now + ROOM, "host": at.hostname, "to": urllib.parse.urlunsplit(("", "", at.path or "/", at.query, at.fragment)), "cookies": cookies, "store": got.get("store")}
        return {"to": f"{at.scheme}://{at.netloc}{DOOR}{ticket}"}

    def sign_in_for(self, a, origin, who=None):
        """The same sign-in for a while, but not when the app started again or got another login."""
        box = self.box()
        box.origin, at = origin, (a, origin if a in KEEPS else "", who["name"] if who else "")
        if who:  # an admin comes in as themselves, wherever they have an account
            box = Theirs(box, who)
        mark = (json.dumps(box.login(a)), box.url(a), self.started_at(a))
        had = self.entered.get(at)
        if had and had[0] == mark and time.time() - had[1] < KEPT and self.still_in(box, a, had[2]):
            return had[2]
        got = ENTER[a](box)
        self.entered[at] = (mark, time.time(), got)
        return got

    def still_in(self, box, a, got):
        """Does the app still know this sign-in?"""
        if a in LASTS:
            return True
        path = TRY.get(a)
        if not path or not got.get("cookies"):
            return False
        with contextlib.suppress(Refused):
            return ask(box.url(a) + path, headers={"Cookie": told(got["cookies"]), "Referer": box.url(a)}, ok=False, timeout=6).status == 200
        return False

    def op_arrive(self, ask_):
        """Somebody comes to an app's own name with a ticket. It counts once, for half a minute, and only there."""
        got = self.tickets.pop(str(ask_.get("ticket") or ""), None)
        if not got or got["until"] < time.time() or got["host"] != str(ask_.get("host") or "").lower():
            return {"to": "/"}
        return {k: got[k] for k in ("to", "cookies", "store")}


# Where an app says 200 only to somebody who is signed in
TRY = {**{a: "/initialize.json" for a in ("sonarr", "radarr", "lidarr", "prowlarr")}, "qbittorrent": "/api/v2/app/version", "adguard": "/control/profile", "seerr": "/api/v1/auth/me", "komga": "/api/v2/users/me", "romm": "/api/users/me", "immich": "/api/users/me", "bindery": "/api/v1/author",
       "portainer": "/api/users/me", "nextcloud": "/index.php/avatar/none/64", "paperless": "/api/ui_settings/", "dozzle": "/api/version", "calibre-web": "/api/v1/auth/me", "bazarr": "/api/system/status"}
