"""Admins: people the owner trusts with everything. They sign in to OneClickarr with their own name and password, and manage every app.

There is always one owner, who is not in the list of people. Only the owner decides who is an admin, and no admin can take anything from
the owner: OneClickarr refuses it here (see barred), and what an admin does inside an app is looked at and put right again (keep_owner).

RAISE = {app: fn(box, name, on)}: gives the account of a person the rights of an admin in that app, or takes them away.
"""
import base64
import contextlib
import hashlib
import json
import logging
import os
import re
import secrets
import threading
import time

from . import connect, engine, people, safe
from .connect import Snag, emby, jelly, seerr
from .drives import No
from .net import Refused, ask

log = logging.getLogger("helper")
LISTED = "/door/admins.json"  # what the page needs to know a password again. It never holds a password
OFTEN, SELDOM = 900, 3600  # seconds between two looks at the owner's accounts, and at the passwords in them
WRONG = (Refused, Snag, KeyError, ValueError, TypeError, IndexError, StopIteration, OSError, engine.EngineError)
MEMBER = {"download": True, "update": False, "delete": False, "upload": False}  # what Audiobookshelf lets family do
ROLES = ["Pleb", "Login", "Download", "Bookmark", "Change Password"]  # the same in Kavita

BOOKS = """
import os, sqlite3
name, on = os.environ["P_NAME"].lower(), os.environ["P_ON"] == "1"
db = sqlite3.connect("/config/app.db", timeout=20)
there = db.execute("select id, role from user where lower(name) = ?", (name,)).fetchone()
if not there:
    raise SystemExit("This account is not there.")
rights = 1 | 2 | 4 | 8 | 16 | 64 | 128 | 256
db.execute("update user set role = ? where id = ?", ((there[1] | rights) if on else (there[1] & ~rights | 2 | 16 | 256), there[0]))
db.commit()
"""


def mix(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 15, r=8, p=1, maxmem=2 ** 26).hex()


def one(list_, key, name):
    got = next((u for u in list_ if str(u.get(key) or "").lower() == name.lower()), None)
    if not got:
        raise Snag("This account is not there.")
    return got


def on_jellyfin(box, name, on):
    user = one(jelly(box, "/Users"), "Name", name)
    jelly(box, f"/Users/{user['Id']}/Policy", "POST", {**user["Policy"], "IsAdministrator": on, "EnableContentDeletion": on, "IsDisabled": False, **({"EnableAllFolders": True} if on else {})})


def on_emby(box, name, on):
    user = one(emby(box, "/Users/Query")["Items"], "Name", name)
    emby(box, f"/Users/{user['Id']}/Policy", "POST", {**user["Policy"], "IsAdministrator": on, "EnableContentDeletion": on, "IsDisabled": False, **({"EnableAllFolders": True} if on else {})})


def on_seerr(box, name, on):
    user = next((u for u in people.seerr_people(box) if name.lower() in {str(u.get(k) or "").lower() for k in ("jellyfinUsername", "username", "displayName")}), None)
    if not user:
        raise Snag("This account is not there.")
    if user["id"] != 1:  # the first one always may do everything
        seerr(box, f"user/{user['id']}/settings/permissions", "POST", {"permissions": 2 if on else 32})


def on_audiobookshelf(box, name, on):
    url, signed, have = people.shelf(box)
    user = one(have, "username", name)
    if user["type"] != "root":
        ask(f"{url}/{user['id']}", "PATCH", {"type": "admin" if on else "user", "permissions": {**(user.get("permissions") or {}), **({k: True for k in MEMBER} if on else MEMBER)}}, headers=signed)


def on_kavita(box, name, on):
    url, signed, have = people.kavita(box)
    user = one(have, "username", name)
    libraries = [x["id"] for x in ask(f"{url}/api/Library/libraries", headers=signed).json()]
    ask(f"{url}/api/Account/update", "POST", {"userId": user["id"], "username": user["username"], "email": user.get("email") or "", "roles": [*ROLES, "Admin"] if on else ROLES, "libraries": libraries, "ageRestriction": user.get("ageRestriction") or {"ageRating": -1, "includeUnknowns": True}, **({"identityProvider": user["identityProvider"]} if "identityProvider" in user else {})}, headers=signed)


def on_komga(box, name, on):
    url, signed, have = people.komga(box)
    ask(f"{url}/{one(have, 'email', name)['id']}", "PATCH", {"roles": ["FILE_DOWNLOAD", "PAGE_STREAMING", *(["ADMIN"] if on else [])]}, headers=signed)


def on_navidrome(box, name, on):
    url, signed, have = people.navidrome(box)
    user = one(have, "userName", name)
    ask(f"{url}/{user['id']}", "PUT", {**user, "isAdmin": on}, headers=signed)


def on_immich(box, name, on):
    signed, user = people.immich_person(box, name)
    if not user:
        raise Snag("This account is not there.")
    connect.immich(box, f"admin/users/{user['id']}", "PUT", {"isAdmin": on}, signed)


def on_nextcloud(box, name, on):
    worked, text = people.cloud(box, ["group:adduser" if on else "group:removeuser", "admin", name])
    if not worked:
        raise Snag(f"Nextcloud said: {text.splitlines()[-1][:200] if text else 'nothing'}")


def on_calibre_web(box, name, on):
    worked, text = box.run("calibre-web", ["-e", "P_NAME", "-e", "P_ON"], ["python3", "-c", BOOKS], {"P_NAME": name, "P_ON": str(int(on))})
    if not worked:
        raise Snag(text.splitlines()[-1][:200] if text else "It did not take the change.")


def on_romm(box, name, on):
    url, signed, have = people.romm(box)
    ask(f"{url}/{one(have, 'username', name)['id']}", "PUT", form={"role": "admin" if on else "viewer"}, headers=signed)


def on_bindery(box, name, on):
    user = one(connect.bindery(box, "auth/users") or [], "username", name)
    ask(f"{box.url('bindery')}/api/v1/auth/users/{user['id']}/role", "PUT", {"role": "admin" if on else "requester"}, headers={"X-Api-Key": connect.key_of("bindery", box)})


RAISE = {"jellyfin": on_jellyfin, "emby": on_emby, "seerr": on_seerr, "audiobookshelf": on_audiobookshelf, "kavita": on_kavita, "komga": on_komga, "navidrome": on_navidrome, "immich": on_immich, "nextcloud": on_nextcloud,
         "calibre-web": on_calibre_web, "romm": on_romm, "bindery": on_bindery}
CLOSED = ("portainer",)  # whoever controls Docker controls the whole computer, with the owner's password in it


class Theirs:
    """Like the box of the setup steps, but it signs in as somebody else where they have an account."""

    def __init__(self, box, person):
        self._box, self._who = box, person

    def __getattr__(self, name):
        return getattr(self._box, name)

    def login(self, app):
        p = self._who
        if app not in p["have"] or not p["password"]:
            return self._box.login(app)
        return p.get("mails", {}).get(app, p["email"]) if app in people.BY_MAIL else p.get("names", {}).get(app, p["name"]), p["password"]


class Bosses:
    """The part of the helper that knows who is an admin, and keeps the owner the owner."""
    acting = threading.local()  # who asked for what this thread does, None for the owner and for OneClickarr itself
    hurry = False  # an app wanted a pause, so the next look comes soon
    knocked = {}  # {app: when its password was tried last}

    def admins(self):
        return {i: p for i, p in self.state.get("people", {}).items() if p.get("boss")}

    def who_acts(self):
        i = getattr(self.acting, "who", None)
        return self.state.get("people", {}).get(i, {}).get("show") if i else None

    def tell_page(self):
        """Who may sign in to the page besides the owner. A changed password or right counts from the next click."""
        out = {}
        for i, p in self.admins().items():
            mark = hashlib.sha256(p["password"].encode()).hexdigest()
            if (p.get("proof") or {}).get("of") != mark:
                salt = secrets.token_hex(16)
                p["proof"] = {"of": mark, "salt": salt, "hash": mix(p["password"], salt)}
            out[i] = {"name": p["name"], "show": p["show"], "salt": p["proof"]["salt"], "hash": p["proof"]["hash"]}
        text = json.dumps({"owner": (self.state["login"] or {}).get("user", ""), "people": out, "outside": self.care("strangers")["on"]})
        with contextlib.suppress(OSError):
            with open(LISTED, encoding="utf-8") as f:
                if f.read() == text:
                    return
        safe.write(LISTED, text)
        with contextlib.suppress(OSError):
            os.chown(LISTED, 10001, 10001)

    def barred(self, i, ask_):
        """What an admin can't do. Everything else is open to them."""
        p, op, what = self.admins().get(i), ask_.get("op"), ask_.get("what")
        if not p:
            return "Your rights here have changed. Sign in again."
        owner = "Only the owner of this server can "
        if op == "people":
            other = self.state.get("people", {}).get(str(ask_.get("id")), {})
            if what == "boss":
                return f"{owner}decide who is an admin."
            if other.get("boss") and ask_.get("id") != i:
                return f"{owner}change another admin."
            if other.get("boss") and what == "remove":
                return f"{owner}remove an admin."
        if op == "care" and ask_.get("part") == "strangers":
            return f"{owner}open this page to the internet."
        # A folder of the computer itself, such as somebody's home folder, is a way to take over the computer
        if op in ("place", "shelf", "fast") and what != "look" or op == "setup" and (ask_.get("data") or "places" in ask_):
            return f"{owner}choose where on this computer things are kept."
        if op == "setup" and ask_.get("login"):
            return f"{owner}change the owner's login."
        if op == "same" or op == "bring" and ask_.get("same"):
            return f"{owner}change the owner's login in the apps."
        if op == "login":
            return f"{owner}change how OneClickarr signs in to an app."
        if op == "owner":
            return f"{owner}do this."
        if op == "backup_key":
            return f"{owner}see the recovery key, because every password is in the backups."
        if op == "backup" and what in ("open", "all"):
            return f"{owner}bring back a whole server."
        if op == "history" and what == "clear" or op == "care" and ask_.get("part") == "history":
            return f"{owner}clear the history or switch it off."
        picked = [a for a in ask_["apps"]] if isinstance(ask_.get("apps"), list) and ask_["apps"] else [ask_.get("app")]
        if op == "bring":  # these are containers, whatever they are called
            picked = [self.others.get(str(a.get("name")), {}).get("app") for a in picked if isinstance(a, dict)]
        if op in ("install", "bring") and set(CLOSED) & {a for a in picked if isinstance(a, str)}:
            return f"{owner}add Portainer, because it controls the whole computer."
        if op == "mine" and what == "add" and isinstance(ask_.get("folders"), dict) and any(str(v).startswith("/") for v in ask_["folders"].values()):
            return f"{owner}give an app a folder of this computer. Pick a kind of folder instead, such as Movies."
        if op == "mine" and what == "add" and self.mine_deep(ask_.get("draft")):
            return f"{owner}add this app, because it can control the whole computer."
        return None

    # ---- Making somebody an admin ----

    def boss_people(self, ask_, i, p):
        """The page asked for the password of the owner before this."""
        on = ask_.get("on") is True
        if on and not ask_.get("sure"):
            raise No("Type your password first.")
        if on and not p["password"]:
            raise No(f"Give {p['show']} a new password first. OneClickarr does not know the one they have.")
        if on and len(p["password"]) < 12:
            raise No(f"The password of {p['show']} is too short for an admin. Give them one with at least 12 characters first.")
        if on and p["age"] > 0:
            raise No(f"{p['show']} may only see titles up to {p['age']} years. An admin sees everything, so change that first.")
        with self.lock:
            p["boss"] = on
            if on:  # everything means every app
                here = [a for a in people.PEOPLE if a in self.state["apps"]]
                p.update(want=[a for a in people.PEOPLE if a in here or a in p["want"]], met=sorted({*p.get("met", []), *here}), later=True)
            self.save()
        self.tell_page()
        self.changed()
        return {"id": i, "job": self.queue(f"Making {p['show']} an admin" if on else f"Taking back the admin rights of {p['show']}", lambda job: self.do_people(job, i, []))}

    def rights(self, job, p, a, box, on):
        """Brings the rights of a person in one app in line. Their account is there already."""
        if a not in RAISE or on == (a in p.get("raised", [])):
            return
        if job is not None:
            self.step(job, f"{'Everything' if on else 'Only their own things'} for {p['show']} in {self.apps[a]['name']}")
        name = p.get("mails", {}).get(a, p["email"]) if a in people.BY_MAIL else p.get("names", {}).get(a, p["name"])
        if on:
            p["ever"] = sorted({*p.get("ever", []), a})  # settings from the trash or a backup can bring those rights back
        self.patient(a, RAISE[a], box, name, on)
        p["raised"] = sorted({*p.get("raised", []), a} if on else {*p.get("raised", [])} - {a})

    def lower(self, a, box, name, ever):
        """Settings from the trash or a backup can have an account with the rights of an admin that OneClickarr gave it back then. The apps don't let go of those, and don't change them."""
        if a in ever and a in RAISE:
            try:
                RAISE[a](box, name, False)
            except (Refused, connect.Snag, KeyError, ValueError, TypeError, IndexError, StopIteration, engine.EngineError) as e:
                log.info("No old rights to take back in %s: %s", a, connect.plain(e)[:120])  # mostly because there is no such account in it

    # ---- The owner stays the owner ----

    def ways_into(self, a):
        """Everybody OneClickarr can sign in as, the owner first."""
        box = self.box()
        return [box, *(Theirs(box, p) for p in self.admins().values() if a in p.get("raised", []) and p["password"])]

    def keep_owner(self):
        """Is the owner still in every app, with every right? Only needed while there are admins."""
        if not self.admins() or self.active():
            return None
        self.hurry = False
        for a in [a for a in self.state.get("owner_away", {}) if a not in self.state["apps"]]:
            self.owner_fine(a)
        for a in list(self.state["apps"]):
            own = self.state["apps"].get(a)
            if not own or own.get("off") or self.health.get(a, {}).get("state") != "running" or self.needs_login(a) or a not in people.LISTS:
                continue
            try:
                self.look_at_owner(a, own)
            except WRONG as e:
                log.info("Looking for the owner in %s: %s", a, connect.plain(e)[:160])
        self.knock()
        return "busy" if self.hurry else None

    def owner_in(self, a, box):
        """The owner's account as the app has it: {"boss"}, or None when it is gone."""
        name = box.login(a)[0].lower()
        return next((u for u in people.LISTS[a](box) if name in {str(u["name"] or "").lower(), str(u.get("email") or "").lower()}), None)

    def look_at_owner(self, a, own):
        mine, first = self.box(), None
        for box in self.ways_into(a):
            try:
                there = self.owner_in(a, mine if box is mine else Mixed(box, mine, a))
            except WRONG as e:
                self.hurry = self.hurry or isinstance(e, Refused) and e.status == 429
                first = first or e
                continue
            if there and there["boss"]:
                if isinstance(first, Refused) and first.status in (400, 401, 403):
                    self.knocked.pop(a, None)  # maybe the password. The next step tries it at the door itself
                if self.state.get("owner_away", {}).get(a) == "gone":
                    self.owner_fine(a)
                return
            self.owner_back(a, box, there)
            return
        if a == "immich" and isinstance(first, Refused) and first.status in (401, 403):
            self.owner_back(a, mine, None)
            return

    def owner_back(self, a, box, there):
        """An admin took the rights away, or the whole account."""
        user, password = self.box().login(a)
        name = self.apps[a]["name"]
        login = self.state["login"]
        if self.active():  # its login may be changing right now
            return
        if not there and self.brought(a):  # an app from before only gets accounts that its owner makes. Maybe the account has another name now
            self.owner_away(a, "word")
            return
        try:
            if a == "immich":
                self.immich_owner(user)
            else:
                if not there:
                    people.PEOPLE[a][0](box, {"name": user, "show": login["user"], "password": password, "email": user if a in people.BY_MAIL else self.box().email, "mail": False, "age": 0})
                RAISE[a](box, user, True)
            if not (self.owner_in(a, self.box()) or {}).get("boss"):
                raise Snag("It did not keep the change.")
        except WRONG as e:
            if isinstance(e, Refused) and e.status == 429:
                self.hurry = True
                return
            log.warning("The owner's account in %s could not be put back: %s", a, connect.plain(e)[:200])
            self.owner_away(a, "gone")
            return
        self.owner_fine(a)
        text = f"Somebody had taken {'your rights' if there else 'your account'} in {name} away. {'You have them again' if there else 'It is there again, with your usual login'}."
        self.note(f"Put {'your rights' if there else 'your account'} in {name} back")
        log.warning(text)
        self.tell_owner(f"Your account in {name}", text, "owner")

    def immich_owner(self, mail):
        """Straight in its database, because its key belongs to the owner's account and stops working together with it."""
        c, env, _ = self.database_of("immich", "POSTGRES_PASSWORD")
        worked, text = engine.command(["exec", "-i", "-e", "MAIL", c["Id"], "sh", "-c", r'''exec psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "${POSTGRES_DB:-$POSTGRES_USER}" -v mail="$MAIL"'''], timeout=30, env={"MAIL": mail},
                                      text='''update "user" set "isAdmin" = true, "deletedAt" = null, status = 'active' where lower(email) = lower(:'mail');\n''')
        if not worked or "UPDATE 1" not in text:
            raise Snag(text[-160:] or "Its database did not answer.")

    def knock(self):
        """Now and then: does the owner's login still open the apps?"""
        from .enter import ENTER
        now = time.time()
        for a in list(self.state["apps"]):
            own = self.state["apps"].get(a)
            if a not in ENTER or not own or own.get("off") or a in CLOSED or self.health.get(a, {}).get("state") != "running" or self.needs_login(a) or now - self.knocked.get(a, 0) < SELDOM:
                continue
            self.knocked[a] = now
            for n in range(2):
                try:
                    box = self.box()
                    box.origin = box.url(a)
                    ENTER[a](box)
                    if a not in self.state.setdefault("owner_good", []):
                        self.state["owner_good"].append(a)
                    self.owner_fine(a)
                    break
                except Refused as e:
                    if e.status not in (400, 401, 403):
                        self.hurry = self.hurry or e.status == 429
                        break
                except Snag as e:
                    if "did not take" not in str(e):
                        break
                except WRONG:
                    break
                time.sleep(3)
            else:
                if a in self.state.get("owner_good", []) or not own.get("there"):  # a login that never worked is another matter, and has its own note
                    self.owner_away(a, "word")

    def owner_away(self, a, why):
        """why: "word" (the password is another one, and maybe the owner did that), "gone" (the account could not be put back)."""
        away = self.state.setdefault("owner_away", {})
        if away.get(a) == why:
            return
        with self.lock:
            away[a] = why
            self.save()
        self.changed()
        name = self.apps[a]["name"]
        self.tell_owner(f"Your login in {name}", f"Your password does not open {name} any more. Open OneClickarr to get back in." if why == "word" else f"Your account in {name} is gone. Open OneClickarr to get it back.", "owner")

    def owner_fine(self, a):
        """Its account is there and may do everything."""
        if self.state.get("owner_away", {}).pop(a, None):
            with self.lock:
                self.save()
            self.changed()

    def op_owner(self, ask_):
        """The owner pressed "Give me my login back"."""
        a = self.known(ask_.get("app"), installed=True)
        return {"job": self.queue(f"Getting you back into {self.apps[a]['name']}", lambda job: self.do_owner(job, a), [a])}

    def do_owner(self, job, a):
        name = self.apps[a]["name"]
        self.step(job, f"Giving you your usual login in {name} again")
        if self.state["apps"][a].get("off"):
            raise No(f"{name} is stopped. Start it first.")
        if not self.wait_for(a, 180):
            raise No(f"{name} does not answer yet. Try it again when it runs.")
        user, password = self.box().login(a)
        gone = False
        for box in self.ways_into(a):
            try:
                if a in SINGLE_BACK:
                    SINGLE_BACK[a](box, user, password)
                elif a in people.PEOPLE:
                    if self.brought(a) and a != "immich" and not self.owner_in(a, Mixed(box, self.box(), a)):
                        gone = True
                        break
                    if a == "immich":
                        self.immich_owner(user)
                    p = {"name": user, "show": self.state["login"]["user"], "password": password, "email": user if a in people.BY_MAIL else self.box().email, "mail": False, "age": 0}
                    if a == "calibre-web":
                        RAISE[a](box, user, False)  # its account maker leaves accounts with rights alone
                    people.PEOPLE[a][0](box, p)
                    RAISE[a](box, user, True)
                else:
                    break
                self.knocked.pop(a, None)
                self.owner_fine(a)
                self.entered.clear()
                return
            except WRONG as e:
                log.warning("Getting the owner back into %s: %s", a, connect.plain(e)[:200])
        if gone:
            raise No(f"{name} has no account called {user} any more, and OneClickarr makes no new ones in an app you had before. If it has another name now, type that one under Did you change the password.")
        raise No(f"{name} did not let OneClickarr change it. Press Fix it on the page of {name}, and pick the copy of last night. It has your login in it.")


class Mixed:
    """Signs in as an admin, and still knows the name of the owner's account."""

    def __init__(self, box, mine, app):
        self._box, self._mine, self._app, self._asked = box, mine, app, False

    def __getattr__(self, name):
        return getattr(self._box, name)

    def login(self, app):
        if app == self._app and not self._asked:  # owner_in asks for the name first
            self._asked = True
            return self._mine.login(app)
        return self._box.login(app)


def arr_back(app):
    def go(box, user, password):
        now = connect.arr(app, box, "config/host")
        ask(f"{box.url(app)}/api/{connect.ARR[app]}/config/host/{now['id']}", "PUT", {**now, "authenticationMethod": "forms", "username": user, "password": password, "passwordConfirmation": password}, headers={"X-Api-Key": connect.key_of(app, box)})
    return go


def subtitles_back(box, user, password):
    ask(f"{box.url('bazarr')}/api/system/settings", "POST", form=[("settings-auth-type", "form"), ("settings-auth-username", user), ("settings-auth-password", password)], headers={"X-API-KEY": connect.key_of("bazarr", box)}, timeout=60)


def torrents_back(box, user, password):
    """It only takes a new login from somebody who is signed in, so this goes into its settings file while it is stopped."""
    path = box.file("qbittorrent", "qBittorrent/config/qBittorrent.conf")
    salt = secrets.token_bytes(16)
    new = f"{base64.b64encode(salt).decode()}:{base64.b64encode(hashlib.pbkdf2_hmac('sha512', password.encode(), salt, 100000, 64)).decode()}"
    name = box.desk.container("qbittorrent")
    engine.command(["stop", name], timeout=120)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        text = re.sub(r"(?m)^WebUI\\Username=.*\n|^WebUI\\Password_PBKDF2=.*\n|^Username=.*\n|^Password_PBKDF2=.*\n", "", text)
        top, lead = ("[WebUI]\n", "") if "[WebUI]\n" in text else ("[Preferences]\n", "WebUI\\")  # newer and older versions keep it in different parts
        lines = f'{lead}Username={user}\n{lead}Password_PBKDF2="@ByteArray({new})"\n'
        text = text.replace(top, top + lines, 1) if top in text else f"{text.rstrip()}\n\n{top}{lines}"
        with open(path, "w", encoding="utf-8") as f:  # in place, so that it keeps its owner
            f.write(text)
    finally:
        engine.command(["start", name], timeout=120)


def sab_back(box, user, password):
    for key, value in (("username", user), ("password", password)):
        connect.sab(box, mode="set_config", section="misc", keyword=key, value=value)


SINGLE_BACK = {**{a: arr_back(a) for a in ("sonarr", "radarr", "lidarr", "prowlarr")}, "sabnzbd": sab_back, "bazarr": subtitles_back, "qbittorrent": torrents_back}
