"""The login of OneClickarr in apps that were here before. The account that is there gets the new name, e-mail address and password.

No account is ever made here. The account is the one that the login of the person opens (or the only one that manages everything), it is
known by its number inside the app, and that number and the list of all accounts have to be the same afterwards. When another account
has the wanted name already, nothing is changed. When something goes wrong on the way, the old login is put back.
"""
import base64
import contextlib
import hashlib
import json
import logging
import types

from . import bosses, connect, engine, loaders, people
from .bring import BIG
from .connect import JELLY, Later, Snag, emby, immich, jelly, key_of
from .drives import No
from .enter import ENTER
from .net import Refused, ask

log = logging.getLogger("helper")
WRONG = (Refused, Snag, Later, No, engine.EngineError, OSError, KeyError, IndexError, StopIteration, ValueError, TypeError, AttributeError)


class NoLogin(No):
    """Whoever opens it is in. That stays."""


# Each app: who(box) -> (the number of the account that is signed in, {number: (name, e-mail address)}) and
# put(box, number, have, want), where have and want are name, password and mail. mail is "" when the person has none here.


def both(box, app):
    return dict(zip(("username", "password"), box.login(app)))


def who_jellyfin(box):
    me = ask(f"{box.url('jellyfin')}/Users/AuthenticateByName", "POST", {"Username": box.login("jellyfin")[0], "Pw": box.login("jellyfin")[1]}, headers={"Authorization": JELLY}).json()["User"]["Id"]
    return me, {u["Id"]: (u["Name"], "") for u in jelly(box, "/Users")}


def put_jellyfin(box, i, have, want):
    jelly(box, f"/Users/Password?userId={i}", "POST", {"CurrentPw": have.password, "NewPw": want.password})
    jelly(box, f"/Users?userId={i}", "POST", {**jelly(box, f"/Users/{i}"), "Name": want.name})


def who_emby(box):
    me = ask(f"{box.url('emby')}/emby/Users/AuthenticateByName", "POST", {"Username": box.login("emby")[0], "Pw": box.login("emby")[1]}, headers={"Authorization": JELLY.replace("MediaBrowser", "Emby")}).json()["User"]["Id"]
    return me, {u["Id"]: (u["Name"], "") for u in emby(box, "/Users/Query")["Items"]}


def put_emby(box, i, have, want):
    emby(box, f"/Users/{i}/Password", "POST", {"Id": i, "CurrentPw": have.password, "NewPw": want.password})
    emby(box, f"/Users/{i}", "POST", {**emby(box, f"/Users/{i}"), "Name": want.name})


def who_shelf(box):
    user = ask(f"{box.url('audiobookshelf')}/login", "POST", both(box, "audiobookshelf")).json()["user"]  # once: it counts how often somebody signs in
    have = ask(f"{box.url('audiobookshelf')}/api/users", headers={"Authorization": f"Bearer {user.get('accessToken') or user['token']}"}).json()["users"]
    return user["id"], {u["id"]: (u["username"], u.get("email") or "") for u in have}


def put_shelf(box, i, have, want):
    url, signed, _ = people.shelf(box)
    ask(f"{url}/{i}", "PATCH", {"username": want.name, "password": want.password, **({"email": want.mail} if want.mail else {})}, headers=signed)


def who_kavita(box):
    name, have = box.login("kavita")[0].lower(), [u for u in people.kavita(box)[2] if u.get("username")]
    return next(u["id"] for u in have if name in (u["username"].lower(), (u.get("email") or "").lower())), {u["id"]: (u["username"], u.get("email") or "") for u in have}


def put_kavita(box, i, have, want):
    url, signed, all_ = people.kavita(box)
    me = next(u for u in all_ if u["id"] == i)
    ask(f"{url}/api/Account/reset-password", "POST", {"userName": me["username"], "password": want.password, "oldPassword": have.password}, headers=signed)
    signed = {"Authorization": f"Bearer {ask(f'{url}/api/Account/login', 'POST', {'username': me['username'], 'password': want.password}).json()['token']}"}  # the old sign-in ended with the old password
    ask(f"{url}/api/Account/update", "POST", {"userId": i, "username": want.name, "email": want.mail or me.get("email") or "", "roles": me["roles"], "libraries": [x["id"] for x in me["libraries"]], "ageRestriction": me["ageRestriction"]}, headers=signed)


def who_komga(box):
    url, signed, have = people.komga(box)
    return ask(f"{url}/me", headers=signed).json()["id"], {u["id"]: ("", u["email"]) for u in have}


def put_komga(box, i, have, want):
    url, signed, _ = people.komga(box)
    ask(f"{url}/{i}/password", "PATCH", {"password": want.password}, headers=signed)


def who_navidrome(box):
    me = ask(f"{box.url('navidrome')}/auth/login", "POST", both(box, "navidrome")).json()  # once, because it only takes five in 20 seconds
    have = ask(f"{box.url('navidrome')}/api/user", headers={"X-ND-Authorization": f"Bearer {me['token']}"}).json()
    return me["id"], {u["id"]: (u["userName"], u.get("email") or "") for u in have}


def put_navidrome(box, i, have, want):
    url, signed, all_ = people.navidrome(box)
    me = next(u for u in all_ if u["id"] == i)
    ask(f"{url}/{i}", "PUT", {**me, "userName": want.name, "email": want.mail or me.get("email") or "", "password": want.password, "currentPassword": have.password, "changePassword": True}, headers=signed)


def who_immich(box):
    mail, password = box.login("immich")
    me = immich(box, "auth/login", "POST", {"email": mail, "password": password})["userId"]
    return me, {u["id"]: ("", u["email"]) for u in immich(box, "admin/users?withDeleted=true", signed={"x-api-key": key_of("immich", box)})}


def put_immich(box, i, have, want):
    immich(box, f"admin/users/{i}", "PUT", {"password": want.password, "shouldChangePassword": False, **({"email": want.mail} if want.mail else {})}, {"x-api-key": key_of("immich", box)})


def who_romm(box):
    url, signed, have = people.romm(box)
    return ask(f"{url}/me", headers=signed).json()["id"], {u["id"]: (u["username"], u.get("email") or "") for u in have}


def put_romm(box, i, have, want):
    url, signed, _ = people.romm(box)
    form = {"username": want.name, "password": want.password, "current_password": have.password}
    try:
        ask(f"{url}/{i}", "PUT", form={**form, **({"email": want.mail} if want.mail else {})}, headers=signed)
    except Refused as e:
        if not want.mail or "identity provider" not in str(e):
            raise
        ask(f"{url}/{i}", "PUT", form=form, headers=signed)  # the mail comes from the sign-in they share, so it stays


def port(box):
    url, (user, password) = box.url("portainer"), box.login("portainer")
    word = ask(f"{url}/api/auth", "POST", {"Username": user, "Password": password}).json()["jwt"]
    part = word.split(".")[1]
    return f"{url}/api/users", {"Authorization": f"Bearer {word}"}, json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))["id"]


def who_portainer(box):
    url, signed, me = port(box)
    return me, {u["Id"]: (u["Username"], "") for u in ask(url, headers=signed).json()}


def put_portainer(box, i, have, want):
    url, signed, _ = port(box)
    ask(f"{url}/{i}", "PUT", {"username": want.name, "newPassword": want.password, "password": have.password}, headers=signed)


def who_bindery(box):
    name, have = box.login("bindery")[0].lower(), connect.bindery(box, "auth/users") or []
    ask(f"{box.url('bindery')}/api/v1/auth/login", "POST", both(box, "bindery"))
    return next(u["id"] for u in have if u["username"].lower() == name), {u["id"]: (u["username"], u.get("email") or "") for u in have}


def put_bindery(box, i, have, want):
    connect.bindery(box, f"auth/users/{i}/reset-password", "PUT", {"password": want.password})


# These have no login that OneClickarr was told. Who manages everything is read from the app, and with more than one the person picks
def who_nextcloud(box):
    worked, text = people.cloud(box, ["user:list", "--info", "--limit=100000", "--output=json"])
    every, groups = json.loads(text.splitlines()[-1]) if worked else {}, json.loads(people.cloud(box, ["group:list", "--output=json"])[1].splitlines()[-1])
    return [u for u in every if u in groups.get("admin", []) and every[u].get("enabled")], {u: (u, x.get("email") or "") for u, x in every.items()}


def put_nextcloud(box, i, have, want):
    worked, text = people.cloud(box, ["user:resetpassword", "--password-from-env", i], want.password)
    if not worked:
        raise Snag(f"Nextcloud said: {text.splitlines()[-1][:200] if text else 'nothing'}")
    if want.mail:
        people.cloud(box, ["user:setting", i, "settings", "email", want.mail])


SHELF = """
import json, os, sqlite3
from werkzeug.security import generate_password_hash
db = sqlite3.connect("/config/app.db", timeout=20)
want = json.loads(os.environ["WANT"])
if want:
    n = db.execute("update user set name = ?, password = ?, email = case when ? = '' then email else ? end where id = ?", (want["name"], generate_password_hash(want["password"]), want["mail"], want["mail"], want["id"])).rowcount
    if n != 1:
        raise SystemExit("The account is gone.")
    db.commit()
print(json.dumps(db.execute("select id, name, email, role from user").fetchall()))
"""


def calibre(box, want=None):
    worked, text = box.run("calibre-web", ["-e", "WANT"], ["python3", "-c", SHELF], {"WANT": json.dumps(want)})
    if not worked:
        raise Snag(text.splitlines()[-1][:200] if text else "It did not answer.")
    return json.loads(text.splitlines()[-1])


def who_calibre(box):
    have = calibre(box)
    return [i for i, _, _, role in have if role & 1], {i: (name, mail or "") for i, name, mail, _ in have}


def put_calibre(box, i, have, want):
    calibre(box, {"id": i, "name": want.name, "password": want.password, "mail": want.mail})


# These have one login for everybody. Without one there is nothing to change, because a new one could lock out other programs
def who_arr(app):
    def go(box):
        now = connect.arr(app, box, "config/host")
        if str(now.get("authenticationMethod")).lower() not in ("forms", "basic"):
            raise NoLogin("It has no login of its own, so there is nothing to change.")
        return "one", {"one": (now.get("username") or "", "")}
    return go


def put_arr(app):
    def go(box, i, have, want):
        now = connect.arr(app, box, "config/host")
        ask(f"{box.url(app)}/api/{connect.ARR[app]}/config/host/{now['id']}", "PUT", {**now, "username": want.name, "password": want.password, "passwordConfirmation": want.password}, headers={"X-Api-Key": key_of(app, box)})
    return go


def who_sab(box):
    name = connect.sab(box, mode="get_config", section="misc", keyword="username")["config"]["misc"]["username"]
    if not name:
        raise NoLogin("It has no login of its own, so there is nothing to change.")
    return "one", {"one": (name, "")}


def who_bazarr(box):
    now = ask(f"{box.url('bazarr')}/api/system/settings", headers={"X-API-KEY": key_of("bazarr", box)}).json()["auth"]
    if now.get("type") not in ("form", "basic"):
        raise NoLogin("It has no login of its own, so there is nothing to change.")
    return "one", {"one": (now.get("username") or "", "")}


def who_torrents(box):
    connect.qbit(box)("app/version")
    return "one", {"one": (box.login("qbittorrent")[0], "")}


def put_torrents(box, i, have, want):
    connect.qbit(box)("app/setPreferences", {"json": json.dumps({"web_ui_username": want.name, "web_ui_password": want.password})})


def who_news(box):
    loaders.nzbget(box, "version")
    return "one", {"one": (box.login("nzbget")[0], "")}


def put_news(box, i, have, want):
    """Its settings file, written by NZBGet itself. It reads that again without stopping the downloads for longer than a moment."""
    rows = [{**r, "Value": {"ControlUsername": want.name, "ControlPassword": want.password}.get(r["Name"], r["Value"])} for r in loaders.nzbget(box, "loadconfig")]
    if not loaders.nzbget(box, "saveconfig", rows):
        raise Snag("NZBGet did not save it.")
    loaders.nzbget(box, "reload")


MAILS = ("audiobookshelf", "kavita", "navidrome", "immich", "romm", "nextcloud", "calibre-web")  # the ones that keep an e-mail address
NAME, MAIL = "name", "mail"  # what stays, because the app itself has no way to change it
WAYS = {"jellyfin": (who_jellyfin, put_jellyfin, None), "emby": (who_emby, put_emby, None), "audiobookshelf": (who_shelf, put_shelf, None), "kavita": (who_kavita, put_kavita, None), "komga": (who_komga, put_komga, MAIL), "navidrome": (who_navidrome, put_navidrome, None),
        "immich": (who_immich, put_immich, None), "romm": (who_romm, put_romm, None), "portainer": (who_portainer, put_portainer, None), "bindery": (who_bindery, put_bindery, NAME), "nextcloud": (who_nextcloud, put_nextcloud, NAME), "calibre-web": (who_calibre, put_calibre, None),
        **{a: (who_arr(a), put_arr(a), None) for a in ("sonarr", "radarr", "lidarr", "prowlarr")}, "sabnzbd": (who_sab, lambda box, i, have, want: bosses.sab_back(box, want.name, want.password), None), "bazarr": (who_bazarr, lambda box, i, have, want: bosses.subtitles_back(box, want.name, want.password), None),
        "qbittorrent": (who_torrents, put_torrents, None), "nzbget": (who_news, put_news, None)}
WHY = {"transmission": "Its login is in the file that makes its container, so change it there.", "adguard": "It answers for your whole network and would have to stop for this. Change it in its settings file.", "seerr": "It signs in with Jellyfin, Emby or Plex, so it follows the login there.",
       "plex": "Its account is on plex.tv, not on this computer.", "vaultwarden": "Your passwords are locked with it, so only you can change it, inside Vaultwarden."}
UNTOLD = ("nextcloud", "calibre-web", "sonarr", "radarr", "lidarr", "prowlarr", "sabnzbd", "bazarr")  # asked with a key or from inside, so their login has to be tried apart
CLIENTS = {"qbittorrent": "QBittorrent", "nzbget": "Nzbget", "sabnzbd": "Sabnzbd"}  # what Sonarr and the others call them


class Same:
    """The part of the helper for it."""

    def same_wanted(self):
        login = self.state["login"]
        return types.SimpleNamespace(name=login["user"], password=login["password"], mail=login.get("email") or "")

    def same_mark(self):
        w = self.same_wanted()
        return hashlib.sha256(json.dumps([w.name, w.password, w.mail]).encode()).hexdigest()[:16]

    def same_view(self, a, own):
        """For the page: "yes" it uses the login, "can" it could, or why not"""
        return "yes" if own.get("same") == self.same_mark() else "can" if a in WAYS else WHY.get(a) or "OneClickarr can't change its login. Do that inside the app."

    def op_same(self, ask_):
        """apps: [{app, account}] of the ones that were here before."""
        plan = {}
        for one in ask_.get("apps") or []:
            a = self.known(one.get("app") if isinstance(one, dict) else None, installed=True)
            if not self.brought(a):
                raise No(f"{self.apps[a]['name']} uses this login already, because OneClickarr made it.")
            if a not in WAYS:
                raise No(f"{self.apps[a]['name']}: {self.same_view(a, {})}")
            if self.needs_login(a):
                raise No(f"Sign in to {self.apps[a]['name']} first, so that OneClickarr knows which account is yours.")
            plan[a] = str(one.get("account") or "") or None
        if ask_.get("what") == "look":
            return {"apps": {a: self.same_look(a, pick) for a, pick in plan.items()}}
        if not plan:
            raise No("Pick at least one app.")
        return {"job": self.queue("Changing your login in your apps" if len(plan) > 1 else f"Changing your login in {self.apps[next(iter(plan))]['name']}", lambda job: self.do_same(job, plan), list(plan))}

    def same_look(self, a, pick=None):
        """What would change, without changing it"""
        try:
            me, every = self.same_who(a, pick)
        except WRONG as e:
            return {"why": connect.plain(e)}
        if isinstance(me, list):
            return {"pick": [{"id": str(i), "name": " ".join(filter(None, every[i]))} for i in me]}
        return {"now": every[me][0] or every[me][1], "others": len(every) - 1, "keeps": WAYS[a][2], "mail": bool(self.same_wanted().mail) and a in MAILS}

    def same_who(self, a, pick=None):
        me, every = connect.attempt(WAYS[a][0], self.box(), 3)
        if isinstance(me, list):  # the ones that manage everything
            mine = next((i for i in me if str(i) == pick), None)
            me = mine if mine is not None else me[0] if len(me) == 1 else me
            if me == []:
                raise No("No account there manages everything.")
        return me, every

    def do_same(self, job, plan):
        failed = []
        for a, pick in plan.items():
            name = self.apps[a]["name"]
            self.step(job, f"Changing your login in {name}")
            try:
                kept = self.same_in(a, pick)
            except NoLogin:
                job["steps"][-1]["text"] = f"{name} has no login of its own, so nothing was changed there"
                continue
            except WRONG as e:
                log.warning("The login in %s stays: %s", a, connect.plain(e)[:200])
                job["steps"][-1].update(state="failed", text=f"{name}: {connect.plain(e)}")
                failed.append(name)
                continue
            job["steps"][-1]["text"] = f"{name} opens with your OneClickarr login now{'. Its username there stays' if kept == NAME else '. Its e-mail address there stays' if kept == MAIL else ''}"
            self.note(f"Changed your login in {name} to the one of OneClickarr")
        if failed:
            raise No(f"The login stays the way it was in {', '.join(failed)}. The steps say why.")

    def same_in(self, a, pick=None):
        """One app. Everything is looked at before the first change, and again after the last one."""
        own, want, (_, put, keeps) = self.state["apps"][a], self.same_wanted(), WAYS[a]
        me, every = self.same_who(a, pick)
        if isinstance(me, list):
            raise No("More than one account there manages everything. Pick yours on the page Apps you already have.")
        clash = next((x for i, x in every.items() if i != me and (keeps != NAME and x[0] and x[0].lower() == want.name.lower() or want.mail and keeps != MAIL and x[1] and x[1].lower() == want.mail.lower())), None)
        if clash:
            raise No(f"Another account there is called {clash[0] or clash[1]} already. Nothing was changed, so that the two don't get mixed up.")
        old, was = own.get("login"), every[me]
        have = types.SimpleNamespace(name=was[0], password=(old or {}).get("password", ""), mail=was[1])
        user = was[1] if a == "komga" or a == "immich" and not want.mail else want.mail if a == "immich" else was[0] if keeps == NAME else want.name
        if a not in BIG:
            self.keep_before(a)  # raises when there is no copy to be had, and then nothing is changed
        try:
            put(self.box(), me, have, want)
            self.same_sign(a, {"user": user, "password": want.password})
            self.same_proof(a, me, every)
        except WRONG as e:
            log.warning("Changing the login in %s: %s", a, connect.plain(e)[:200])
            if old:
                self.same_undo(a, me, every, want, have, {"user": user, "password": want.password}, old)
            else:
                self.same_sign(a, None)
            raise No(f"It did not work ({connect.plain(e)[:160]}). {'Your old login works again.' if old else 'Try your old login, and then the new one.'}") from e
        with self.lock:
            own["same"] = self.same_mark()
            self.save()
        self.same_told(a, was[0], user, want.password)
        return keeps

    def same_sign(self, a, login):
        """What OneClickarr itself uses from now on"""
        own = self.state["apps"][a]
        with self.lock:
            if login:
                own["login"] = login
            else:
                own.pop("login", None)
            own.pop("refused", None)
            own.pop("open", None)
            self.save()
        with contextlib.suppress(AttributeError):
            self.entered.clear()
        connect.kept.clear()

    def same_proof(self, a, me, before):
        """The new login has to open the same account, and nobody may have come or gone."""
        def look(box):
            if a in UNTOLD:
                ENTER[a](box)  # a real sign-in, the way a person does it. The others do one to tell who they are
            return WAYS[a][0](box)
        now, every = connect.attempt(look, self.box(), 8)
        if isinstance(now, list):
            now = me if me in now else None
        if now != me or set(every) != set(before) or any(every[i] != before[i] for i in before if i != me):
            raise Snag("The accounts there are not the same as before")

    def same_undo(self, a, me, every, want, have, new, old):
        """Whichever login works puts the old one back. It can have stopped halfway, with only the name or only the password changed."""
        self.same_sign(a, old)
        with contextlib.suppress(*WRONG):
            if connect.attempt(WAYS[a][0], self.box(), 3) == (me, every):  # the app refused it, so nothing was changed
                return
        for login in (new, {**old, "password": new["password"]}, {**new, "password": old["password"]}, old):
            self.same_sign(a, login)
            now = types.SimpleNamespace(name=want.name if login["user"] == new["user"] else have.name, password=login["password"], mail=want.mail)
            try:
                if connect.attempt(WAYS[a][0], self.box(), 4)[0] == me:
                    connect.attempt(lambda box, now=now: WAYS[a][1](box, me, now, have), self.box(), 4)
                    self.same_sign(a, old)
                    if connect.attempt(WAYS[a][0], self.box(), 4)[0] == me:
                        return
            except WRONG as e:
                log.warning("Putting back the login in %s: %s", a, connect.plain(e)[:200])
        self.same_sign(a, old)
        raise No("It did not work, and the old login could not be put back either. Try both logins in the app. A copy of its settings from before is in the folder backups/before.")

    def same_told(self, a, was, user, password):
        """Sonarr and the others sign in to a download app too. Each one tries the new login itself before it keeps it, so one that means another download app stays as it is."""
        if a not in CLIENTS:
            return
        for arr in ("sonarr", "radarr", "lidarr", "prowlarr"):
            if arr not in self.state["apps"] or self.is_off(arr):
                continue
            with contextlib.suppress(*WRONG):
                for client in connect.arr(arr, self.box(), "downloadclient"):
                    fields = {f["name"]: f for f in client["fields"]}
                    if client["implementation"] == CLIENTS[a] and str(fields.get("username", {}).get("value") or "") == was:
                        fields["username"]["value"], fields["password"]["value"] = user, password
                        with contextlib.suppress(Refused, Snag):
                            connect.arr(arr, self.box(), f"downloadclient/{client['id']}", "PUT", client)
