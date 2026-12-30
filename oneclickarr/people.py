"""Family and friends: a person is added once and gets an account, with the same name and password, in every app that was picked."""
import contextlib
import json
import logging
import re
import secrets
import time
import unicodedata
import urllib.parse

from . import connect, engine
from .connect import Later, Snag, basic, emby, immich, jelly, key_of, occ_of, seerr
from .drives import No
from .net import Refused, ask

log = logging.getLogger("helper")
NAME = re.compile(r"[a-z][a-z0-9_-]{2,19}")
PASSWORD = re.compile(r"[\x21-\x7e]{10,64}")
EMAIL = re.compile(r"[^\s@]{1,60}@[^\s@]{1,80}\.[^\s@]{2,20}")
AGES = (0, 7, 10, 13, 16)


# Each app has two functions. The first makes the account, or gives the one that is there the password and name.
# The second takes it away. p: name, show, password, email, age

def jelly_person(box, name):
    return next((u for u in jelly(box, "/Users") if u["Name"].lower() == name.lower()), None)


def in_jellyfin(box, p):
    user = jelly_person(box, p["name"])
    if user and p["password"]:
        jelly(box, f"/Users/Password?userId={user['Id']}", "POST", {"ResetPassword": True})
        jelly(box, f"/Users/Password?userId={user['Id']}", "POST", {"NewPw": p["password"]})
    elif not user:
        user = jelly(box, "/Users/New", "POST", {"Name": p["name"], "Password": p["password"]})
    if p["age"] < 0:  # stays the way it was set there
        return
    rules = jelly(box, f"/Users/{user['Id']}")["Policy"]
    jelly(box, f"/Users/{user['Id']}/Policy", "POST", {**rules, "MaxParentalRating": p["age"] or None, "MaxParentalSubRating": None, "BlockUnratedItems": ["Movie", "Series", "Trailer"] if p["age"] else [], "IsDisabled": False})


def out_jellyfin(box, name):
    user = jelly_person(box, name)
    if user:
        jelly(box, f"/Users/{user['Id']}", "DELETE")


def emby_person(box, name):
    return next((u for u in emby(box, "/Users/Query")["Items"] if u["Name"].lower() == name.lower()), None)


def in_emby(box, p):
    user = emby_person(box, p["name"]) or emby(box, "/Users/New", "POST", {"Name": p["name"]})
    emby(box, f"/Users/{user['Id']}/Password", "POST", {"Id": user["Id"], "ResetPassword": True})
    emby(box, f"/Users/{user['Id']}/Password", "POST", {"Id": user["Id"], "NewPw": p["password"]})


def out_emby(box, name):
    user = emby_person(box, name)
    if user:
        emby(box, f"/Users/{user['Id']}", "DELETE")


def seerr_people(box):
    return seerr(box, "user?take=500")["results"]


def in_seerr(box, p):
    """With Jellyfin or Emby, Seerr uses the accounts from there. Otherwise it gets one of its own."""
    about = ask(f"{box.url('seerr')}/api/v1/settings/public").json()
    if not about["initialized"]:
        raise Later("Seerr waits for its first sign-in.")
    names = lambda u: {str(u.get(k) or "").lower() for k in ("jellyfinUsername", "username", "displayName")}  # noqa: E731
    p = {**p, "name": p["name"].lower()}
    there = next((u for u in seerr_people(box) if p["name"] in names(u)), None)
    if about["mediaServerType"] in (2, 3):
        if not there:
            known = next((u for u in seerr(box, "settings/jellyfin/users") if u["username"].lower() == p["name"]), None)
            if not known:
                raise Snag(f"{p['show']} needs an account in Jellyfin or Emby first, because Seerr uses those.")
            made = seerr(box, "user/import-from-jellyfin", "POST", {"jellyfinUserIds": [known["id"]]})
            there = made[0] if made else next(u for u in seerr_people(box) if p["name"] in names(u))
    elif not there:
        there = seerr(box, "user", "POST", {"username": p["name"], "email": p["email"], "password": p["password"], "permissions": 32})
    else:
        seerr(box, f"user/{there['id']}/settings/password", "POST", {"newPassword": p["password"]})
    if p["mail"] and there:
        with contextlib.suppress(Refused, KeyError, TypeError):
            main = seerr(box, f"user/{there['id']}/settings/main")
            seerr(box, f"user/{there['id']}/settings/main", "POST", {**main, "email": p["email"]})


def out_seerr(box, name):
    for u in seerr_people(box):
        if name.lower() in {str(u.get(k) or "").lower() for k in ("jellyfinUsername", "username")} and u["id"] != 1:
            seerr(box, f"user/{u['id']}", "DELETE")


def shelf(box):
    url = box.url("audiobookshelf")
    user = ask(f"{url}/login", "POST", dict(zip(("username", "password"), box.login("audiobookshelf")))).json()["user"]
    signed = {"Authorization": f"Bearer {user.get('accessToken') or user['token']}"}
    return f"{url}/api/users", signed, ask(f"{url}/api/users", headers=signed).json()["users"]


def in_audiobookshelf(box, p):
    url, signed, have = shelf(box)
    there = next((u for u in have if u["username"].lower() == p["name"].lower()), None)
    about = {"username": p["name"], "password": p["password"], "isActive": True, **({"email": p["email"]} if p["mail"] else {})}
    if there:
        ask(f"{url}/{there['id']}", "PATCH", about, headers=signed)
    else:
        ask(url, "POST", {**about, "type": "user", "permissions": {"download": True, "update": False, "delete": False, "upload": False, "accessAllLibraries": True, "accessAllTags": True, "accessExplicitContent": p["age"] <= 0, "selectedTagsNotAccessible": False}, "librariesAccessible": [], "itemTagsSelected": []}, headers=signed)


def out_audiobookshelf(box, name):
    url, signed, have = shelf(box)
    for u in have:
        if u["username"].lower() == name.lower() and u["type"] != "root":
            ask(f"{url}/{u['id']}", "DELETE", headers=signed)


def kavita(box):
    url = box.url("kavita")
    signed = {"Authorization": f"Bearer {ask(f'{url}/api/Account/login', 'POST', dict(zip(('username', 'password'), box.login('kavita')))).json()['token']}"}
    return url, signed, ask(f"{url}/api/Users?includePending=true", headers=signed).json()


def in_kavita(box, p):
    url, signed, have = kavita(box)
    if any((u.get("username") or "").lower() == p["name"].lower() and not u.get("isPending") for u in have):
        ask(f"{url}/api/Account/reset-password", "POST", {"userName": p["name"], "password": p["password"], "oldPassword": ""}, headers=signed)
        return
    libraries = [x["id"] for x in ask(f"{url}/api/Library/libraries", headers=signed).json()]
    limit = {7: 5, 10: 5, 13: 8, 16: 10}.get(p["age"], -1)  # its own list: Everyone 10+, Teen, Mature 15+
    made = ask(f"{url}/api/Account/invite", "POST", {"email": p["email"], "roles": ["Pleb", "Login", "Download", "Bookmark", "Change Password"], "libraries": libraries, "ageRestriction": {"ageRating": limit, "includeUnknowns": limit < 0}}, headers=signed).json()
    link = urllib.parse.parse_qs(urllib.parse.urlsplit(made["emailLink"]).query)
    ask(f"{url}/api/Account/confirm-email", "POST", {"email": p["email"], "token": link["token"][0], "username": p["name"], "password": p["password"]})


def out_kavita(box, name):
    url, signed, have = kavita(box)
    for u in have:
        if (u.get("username") or "").lower() == name.lower():
            ask(f"{url}/api/Users/delete-user?userId={u['id']}&username={urllib.parse.quote(u['username'])}", "DELETE", headers=signed)


def komga(box):
    signed = basic(*box.login("komga"))
    return f"{box.url('komga')}/api/v2/users", signed, ask(f"{box.url('komga')}/api/v2/users", headers=signed).json()


def in_komga(box, p):
    url, signed, have = komga(box)
    there = next((u for u in have if u["email"].lower() == p["email"].lower()), None)
    if there:
        ask(f"{url}/{there['id']}/password", "PATCH", {"password": p["password"]}, headers=signed)
    else:
        ask(url, "POST", {"email": p["email"], "password": p["password"], "roles": ["FILE_DOWNLOAD", "PAGE_STREAMING"], **({"ageRestriction": {"age": p["age"], "restriction": "ALLOW_ONLY"}} if p["age"] > 0 else {})}, headers=signed)


def out_komga(box, name, email):
    url, signed, have = komga(box)
    for u in have:
        if u["email"].lower() == email.lower():
            ask(f"{url}/{u['id']}", "DELETE", headers=signed)


def navidrome(box):
    url = box.url("navidrome")
    signed = {"X-ND-Authorization": f"Bearer {ask(f'{url}/auth/login', 'POST', dict(zip(('username', 'password'), box.login('navidrome')))).json()['token']}"}
    return f"{url}/api/user", signed, ask(f"{url}/api/user", headers=signed).json()


def in_navidrome(box, p):
    url, signed, have = navidrome(box)
    there = next((u for u in have if u["userName"].lower() == p["name"].lower()), None)
    about = {"userName": p["name"], "name": p["show"], "email": p["email"] if p["mail"] else "", "password": p["password"], "isAdmin": False}
    if there:
        ask(f"{url}/{there['id']}", "PUT", {**there, **about, "changePassword": True}, headers=signed)
    else:
        ask(url, "POST", about, headers=signed)


def out_navidrome(box, name):
    url, signed, have = navidrome(box)
    for u in have:
        if u["userName"].lower() == name.lower() and not u["isAdmin"]:
            ask(f"{url}/{u['id']}", "DELETE", headers=signed)


def immich_person(box, email):
    signed = {"x-api-key": key_of("immich", box)}
    return signed, next((u for u in immich(box, "admin/users?withDeleted=true", signed=signed) if u["email"].lower() == email.lower()), None)


def in_immich(box, p):
    signed, there = immich_person(box, p["email"])
    if there:
        if there.get("deletedAt"):
            immich(box, f"admin/users/{there['id']}/restore", "POST", signed=signed)
        immich(box, f"admin/users/{there['id']}", "PUT", {"password": p["password"], "name": p["show"], "shouldChangePassword": False}, signed)
    else:
        immich(box, "admin/users", "POST", {"email": p["email"], "password": p["password"], "name": p["show"], "shouldChangePassword": False, "notify": False}, signed)


def out_immich(box, name, email):
    """The photos stay: the account only gets a password nobody knows."""
    signed, there = immich_person(box, email)
    if there and not there.get("isAdmin"):
        immich(box, f"admin/users/{there['id']}", "PUT", {"password": secrets.token_urlsafe(30)}, signed)


def cloud(box, words, password=None):
    flags, occ = occ_of(box)
    worked, text = box.run("nextcloud", [*flags, *(["-e", "OC_PASS"] if password else [])], [*occ, "--no-ansi", *words], {"OC_PASS": password} if password else {})
    return worked, text


def in_nextcloud(box, p):
    worked, text = cloud(box, ["user:info", p["name"]])
    if worked:
        cloud(box, ["user:enable", p["name"]])
        worked, text = cloud(box, ["user:resetpassword", "--password-from-env", p["name"]], p["password"])
    else:
        worked, text = cloud(box, ["user:add", "--password-from-env", "--display-name", p["show"], p["name"]], p["password"])
    if not worked:
        raise Snag(f"Nextcloud said: {text.splitlines()[-1][:200] if text else 'nothing'}")
    if p["mail"]:
        cloud(box, ["user:setting", p["name"], "settings", "email", p["email"]])


def out_nextcloud(box, name):
    """The files stay: the account is only switched off."""
    cloud(box, ["user:disable", name])


BOOKS = """
import os, sqlite3
from werkzeug.security import generate_password_hash
name, email, password = os.environ["P_NAME"], os.environ["P_EMAIL"], os.environ["P_PASSWORD"]
db = sqlite3.connect("/config/app.db", timeout=20)
there = db.execute("select id, role from user where lower(name) = ?", (name.lower(),)).fetchone()
if there and (there[1] & 1 or there[0] == 1):
    raise SystemExit("This is an account that manages everything.")
if not password:
    if there:
        db.execute("delete from user where id = ?", (there[0],))
elif there:
    db.execute("update user set password = ? where id = ?", (generate_password_hash(password), there[0]))
else:
    show, language, locale = db.execute("select config_default_show, config_default_language, config_default_locale from settings").fetchone()
    db.execute("insert into user (name, email, role, password, kindle_mail, locale, sidebar_view, default_language, denied_tags, allowed_tags, denied_column_value, allowed_column_value, view_settings, kobo_only_shelves_sync, theme) values (?, ?, ?, ?, '', ?, ?, ?, '', '', '', '', '{}', 0, (select theme from user where id = 1))", (name, email, 2 | 16 | 256, generate_password_hash(password), locale or "en", show or 1, language or "all"))
db.commit()
"""


def in_calibre_web(box, p, password=None):
    worked, text = box.run("calibre-web", ["-e", "P_NAME", "-e", "P_EMAIL", "-e", "P_PASSWORD"], ["python3", "-c", BOOKS], {"P_NAME": p["name"], "P_EMAIL": p["email"], "P_PASSWORD": p["password"]})
    if not worked:
        raise Snag(text.splitlines()[-1][:200] if text else "It did not take the account.")


def out_calibre_web(box, name):
    in_calibre_web(box, {"name": name, "email": "", "password": ""})


def romm(box):
    signed = basic(*box.login("romm"))
    return f"{box.url('romm')}/api/users", signed, ask(f"{box.url('romm')}/api/users", headers=signed).json()


def in_romm(box, p):
    url, signed, have = romm(box)
    there = next((u for u in have if u["username"].lower() == p["name"].lower()), None)
    if there:
        ask(f"{url}/{there['id']}", "PUT", form={"password": p["password"]}, headers=signed)
    else:
        ask(url, "POST", {"username": p["name"], "password": p["password"], "email": p["email"], "role": "viewer"}, headers=signed)


def out_romm(box, name):
    url, signed, have = romm(box)
    for u in have:
        if u["username"].lower() == name.lower() and u["role"].lower() != "admin":
            ask(f"{url}/{u['id']}", "DELETE", headers=signed)


def in_bindery(box, p):
    """Bindery's role for family: somebody who can look at the library and ask for books, but can't delete or change anything."""
    there = next((u for u in connect.bindery(box, "auth/users") or [] if u["username"].lower() == p["name"].lower()), None)
    if there and there["role"] == "admin":
        raise Snag("This is an account that manages everything.")
    if there:
        connect.bindery(box, f"auth/users/{there['id']}/reset-password", "PUT", {"password": p["password"]})
    else:
        connect.bindery(box, "auth/users", "POST", {"username": p["name"], "password": p["password"], "role": "requester"})


def out_bindery(box, name):
    """Books that somebody brought in stay in the library, for everybody."""
    for u in connect.bindery(box, "auth/users") or []:
        if u["username"].lower() == name.lower() and u["role"] != "admin":
            ask(f"{box.url('bindery')}/api/v1/auth/users/{u['id']}?strategy=reassign", "DELETE", headers={"X-Api-Key": key_of("bindery", box)})


BY_MAIL = ("komga", "immich")  # these know people by their e-mail address
PEOPLE = {"jellyfin": (in_jellyfin, out_jellyfin), "emby": (in_emby, out_emby), "seerr": (in_seerr, out_seerr), "audiobookshelf": (in_audiobookshelf, out_audiobookshelf), "calibre-web": (in_calibre_web, out_calibre_web), "kavita": (in_kavita, out_kavita), "komga": (in_komga, out_komga),
          "navidrome": (in_navidrome, out_navidrome), "immich": (in_immich, out_immich), "nextcloud": (in_nextcloud, out_nextcloud), "romm": (in_romm, out_romm), "bindery": (in_bindery, out_bindery)}


# ---- Who is in an app already ----
# Each gives [{name, email, show, boss}]. boss: may change everything there, so that account is left alone. Switched off accounts are left out.

def of_jellyfin(box):
    return [{"name": u["Name"], "boss": u["Policy"]["IsAdministrator"]} for u in jelly(box, "/Users") if not u["Policy"]["IsDisabled"]]


def of_emby(box):
    return [{"name": u["Name"], "boss": u["Policy"]["IsAdministrator"]} for u in emby(box, "/Users/Query")["Items"] if not u["Policy"]["IsDisabled"]]


def of_seerr(box):
    out = []
    for u in seerr_people(box):
        mail = u.get("email") or ""
        out.append({"name": u.get("jellyfinUsername") or u.get("username") or u.get("plexUsername") or mail.split("@")[0], "show": u.get("displayName"), "email": mail, "boss": u["id"] == 1 or bool(u.get("permissions", 0) & 2)})
    return out


def of_nextcloud(box):
    worked, text = cloud(box, ["user:list", "--info", "--output=json", "--limit=500"])
    if not worked or "{" not in text:
        raise Snag("It did not give its list of accounts.")
    found = json.loads(text[text.index("{"):])
    return [{"name": i, "show": u.get("display_name"), "email": u.get("email") or "", "boss": "admin" in (u.get("groups") or [])} for i, u in found.items() if u.get("enabled", True)]


BOOK_LIST = """
import json, sqlite3
db = sqlite3.connect("file:/config/app.db?mode=ro", uri=True, timeout=20)
print(json.dumps([{"name": n, "email": e or "", "boss": bool(r & 1) or i == 1} for i, n, e, r in db.execute("select id, name, email, role from user where role & 32 = 0")]))
"""


def of_calibre_web(box):
    worked, text = box.run("calibre-web", [], ["python3", "-c", BOOK_LIST], {})
    if not worked:
        raise Snag("It did not give its list of accounts.")
    return json.loads(text.splitlines()[-1])


LISTS = {
    "jellyfin": of_jellyfin, "emby": of_emby, "seerr": of_seerr, "nextcloud": of_nextcloud, "calibre-web": of_calibre_web,
    "audiobookshelf": lambda box: [{"name": u["username"], "email": u.get("email") or "", "boss": u["type"] in ("root", "admin")} for u in shelf(box)[2] if u["isActive"] and u["type"] != "guest"],
    "kavita": lambda box: [{"name": u["username"], "email": u.get("email") or "", "boss": "Admin" in (u.get("roles") or [])} for u in kavita(box)[2] if u.get("username") and not u.get("isPending")],
    "komga": lambda box: [{"name": u["email"].split("@")[0], "email": u["email"], "boss": "ADMIN" in u["roles"]} for u in komga(box)[2]],
    "navidrome": lambda box: [{"name": u["userName"], "show": u.get("name"), "email": u.get("email") or "", "boss": u["isAdmin"]} for u in navidrome(box)[2]],
    "immich": lambda box: [{"name": u["email"].split("@")[0], "show": u.get("name"), "email": u["email"], "boss": u.get("isAdmin")} for u in immich(box, "admin/users", signed={"x-api-key": key_of("immich", box)}) if not u.get("deletedAt")],
    "bindery": lambda box: [{"name": u["username"], "show": u.get("displayName"), "email": u.get("email") or "", "boss": u["role"] == "admin"} for u in connect.bindery(box, "auth/users") or []],
    "romm": lambda box: [{"name": u["username"], "email": u.get("email") or "", "boss": u["role"].lower() == "admin"} for u in romm(box)[2] if u.get("enabled", True)],
}


def tidy_name(name, taken):
    """A short name out of one that an app has, for OneClickarr's own list and for apps the person gets later."""
    plain = unicodedata.normalize("NFD", name.split("@")[0]).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"[^a-z0-9_-]+", "", plain).lstrip("0123456789_-")[:18] or "person"
    plain = plain if len(plain) > 2 else f"{plain}00"[:3]
    out, n = plain, 2
    while out in taken:
        out, n = f"{plain[:17]}{n}", n + 1
    return out


def merge(everyone, found, owner, own_mail):
    """Puts what the apps said together: one person per name or e-mail address. Changes `everyone`, and gives back who is new and how many were left alone.

    found: {app: list}. everyone: {id: person}, as they are saved.
    """
    new, bosses, real = [], 0, lambda m: "" if m.lower().endswith(("@example.com", "@example.org")) else m  # noqa: E731
    for a in sorted(found, key=lambda a: a in BY_MAIL):  # the ones with real names first
        for u in found[a]:
            name, mail = str(u["name"] or "").strip(), str(u.get("email") or "").strip()
            if u.get("boss") or name.lower() == owner or mail and mail.lower() == own_mail:
                bosses += 1
                continue
            if not name or name.lower() in ("guest", "anonymous"):
                continue
            known = next((p for p in everyone.values() if name.lower() in {p["name"], *(n.lower() for n in p.get("names", {}).values())} or real(mail) and mail.lower() in {p["email"].lower(), *(m.lower() for m in p.get("mails", {}).values())}), None)
            if not known:
                short = tidy_name(name, {p["name"] for p in everyone.values()} | {owner, "admin", "root", "guest", "oneclickarr"})
                show = re.sub(r"[\r\n<>\"]", "", str(u.get("show") or name)).strip()[:40] or short
                known = {"name": short, "show": show[0].upper() + show[1:], "password": "", "email": real(mail) or f"{short}@example.com", "mail": bool(real(mail)), "age": -1, "later": False, "have": [], "want": [], "snags": {}, "met": [], "found": True, "names": {}, "mails": {}}
                known["old_email"] = known["email"]
                everyone[secrets.token_hex(3)] = known
                new.append(known["show"])
            elif real(mail) and not known["mail"] and known.get("found"):
                known.update(email=mail, mail=True, old_email=mail)
            if name != known["name"]:
                known.setdefault("names", {})[a] = name
            if mail and mail != known["email"]:
                known.setdefault("mails", {})[a] = mail
            for key in ("have", "want"):
                if a not in known[key]:
                    known[key].append(a)
    return new, bosses


class People:
    """The part of the helper that looks after family and friends."""

    def people_view(self):
        return [{"id": i, "name": p["name"], "show": p["show"], "email": p["email"] if p["mail"] else "", "sign_in": p["email"], "age": p["age"], "later": p["later"], "want": p["want"], "have": p["have"], "snags": p.get("snags", {}), "names": p.get("names", {}), "mails": p.get("mails", {}), "found": bool(p.get("found")), "boss": bool(p.get("boss")), "raised": p.get("raised", []), "secret": not p["password"], "invite": self.invite_view(p.get("invite") or self.state.get("invite")), "shared": not p.get("invite") and bool(self.state.get("invite")), "far": p.get("far")} for i, p in self.state.get("people", {}).items()]

    def op_people(self, ask_):
        what, everyone = ask_.get("what"), self.state.setdefault("people", {})
        if what == "look":  # accounts that were made in the apps themselves
            names = [a for a, own in self.state["apps"].items() if a in LISTS and not own.get("off")]
            if not names:
                raise No("There is no app with accounts yet.")
            return {"job": self.queue("Looking for accounts in your apps", lambda job: self.import_people(job, names))}
        if what == "add":
            p = {"have": [], "want": [], "snags": {}}
            i = secrets.token_hex(3)
        else:
            i = str(ask_.get("id"))
            p = everyone.get(i)
            if not p:
                raise No("This person is not in the list any more.")
        if what == "remove":
            return {"job": self.queue(f"Taking {p['show']} out of your apps", lambda job: self.do_people(job, i, [], gone=True))}
        if what == "message":
            return {"password": p["password"], "home": next(iter(self.home_addresses()), None)}
        if what == "boss":
            return self.boss_people(ask_, i, p)
        if what == "word":  # an admin changes their own password, see page.py
            ask_ = {"show": p["show"], "email": p["email"] if p["mail"] else "", "age": p["age"], "later": p["later"], "apps": p["want"], "password": ask_.get("password")}
            what = "change"
        if what not in ("add", "change"):
            raise No("Unknown request.")
        new = self.check_person(ask_, p, {k: v for k, v in everyone.items() if k != i})
        with self.lock:
            fresh = new.pop("fresh")
            p.update(new, passed=[a for a in p.get("passed", []) if a not in new["want"]])
            p["met"] = sorted({*p.get("met", []), *(a for a in self.state["apps"] if a in PEOPLE and a not in p["passed"])})
            everyone[i] = p
            self.save()
        if p.get("boss"):
            self.tell_page()
        return {"id": i, "job": self.queue(f"Making accounts for {p['show']}" if what == "add" else f"Changing the accounts of {p['show']}", lambda job: self.do_people(job, i, fresh))}

    def check_person(self, ask_, old, others):
        show = str(ask_.get("show") or "").strip()[:40]
        name = old.get("name") or str(ask_.get("name") or "").strip().lower()
        password, email = str(ask_.get("password") or "") or old.get("password", ""), str(ask_.get("email") or "").strip()
        if not show or any(c in show for c in "\r\n<>\""):
            raise No("Type a name first.")
        if not NAME.fullmatch(name):
            raise No("The username needs 3 to 20 small letters or numbers and starts with a letter.")
        if name == self.state["login"]["user"] or name in ("admin", "root", "guest", "oneclickarr") or name in {p["name"] for p in others.values()}:
            raise No(f"The username {name} is taken. Pick another one.")
        if not password and set(ask_.get("apps") or []) - set(old.get("have", [])):
            raise No(f"Give {show} a new password first. Apps never tell a password, so OneClickarr does not know the one they have. The new one then counts in all their apps.")
        if password and not PASSWORD.fullmatch(password) or not password and not old.get("found"):
            raise No("The password needs at least 10 characters, without spaces or accents.")
        if old.get("boss") and len(password) < 12:
            raise No("An admin needs a password with at least 12 characters.")
        if email and not EMAIL.fullmatch(email):
            raise No("This e-mail address does not look right.")
        if email and email.lower() in {self.state["login"].get("email", "").lower(), *(p["email"].lower() for p in others.values())}:
            raise No("Somebody else has this e-mail address already. Each person needs their own.")
        want = [a for a in PEOPLE if a in (ask_.get("apps") or [])]
        if "seerr" in want and not {"jellyfin", "emby"} & set(want):
            player = next((a for a in ("jellyfin", "emby") if a in self.state["apps"]), None)
            want = [player, *want] if player else want
        age = ask_.get("age") or 0
        if age not in AGES and not (age == -1 and old.get("found")):
            raise No("Pick an age from the list.")
        if old.get("boss") and age > 0:
            raise No("An admin sees everything. Take the admin rights away first.")
        whole = email or f"{name}@example.com"
        changed = password != old.get("password") or show != old.get("show") or bool(email) != old.get("mail") or age != old.get("age") or whole != old.get("email")
        return {"show": show, "name": name, "password": password, "email": whole, "mail": bool(email), "age": age, "later": ask_.get("later") is not False, "want": want, "old_email": old.get("email"), "fresh": (want if password else ["jellyfin"] if "jellyfin" in want and age != old.get("age") else []) if changed else [a for a in want if a not in old["have"]]}

    def do_people(self, job, i, fresh, gone=False):
        """Brings the accounts of one person in line with what was picked."""
        p, box, failed = self.state["people"][i], self.box(), []
        self.tell_single()
        here = [a for a, own in self.state["apps"].items() if a in PEOPLE]
        away = [a for a in p["have"] if gone or a not in p["want"]]
        if p.get("old_email") not in (None, p["email"]):  # these know a person by the address, so a new one is a new account
            away += [a for a in p["have"] if a in BY_MAIL and a not in away and not p.get("found")]  # never one that somebody made themselves
        for a in away:
            if a in here:
                self.step(job, f"Closing the account in {self.apps[a]['name']}")
                try:
                    self.rights(None, p, a, box, False)  # the apps don't let go of somebody who manages them
                    self.patient(a, PEOPLE[a][1], box, p.get("names", {}).get(a, p["name"]), *([p.get("mails", {}).get(a) or p.get("old_email") or p["email"]] if a in BY_MAIL else []))
                except (Refused, Snag, KeyError, ValueError, TypeError, IndexError, StopIteration, engine.EngineError) as e:
                    job["steps"][-1]["state"] = "failed"
                    failed.append(f"{self.apps[a]['name']}: {connect.plain(e)[:200]}")
                    if self.state["apps"][a].get("off"):
                        failed[-1] = f"{self.apps[a]['name']} is stopped. Start it and try again."
                    continue
            p["have"].remove(a)
            for key in ("names", "mails"):
                p.get(key, {}).pop(a, None)
        if gone:
            if failed:
                raise No(f"Not all accounts could be closed. {' '.join(failed)}")
            with self.lock:
                self.state["people"].pop(i)
                self.state["former"] = [*(f for f in self.state.get("former", []) if f[0] != p["name"]), [p["name"], p["email"], p.get("ever", [])]][-100:]
                self.save()
            self.tell_single()
            self.tell_page()
            return
        p["old_email"] = p["email"]
        off = [a for a in p["have"] if (a in p.get("raised", [])) != bool(p.get("boss")) and a in here]
        for a in sorted((a for a in {*fresh, *(x for x in p["want"] if x not in p["have"] or x in p["snags"])} if a in here), key=list(PEOPLE).index):  # Seerr comes after Jellyfin
            self.person_in(job, p, a, box)
        for a in off:  # only the rights are new
            if (a in p.get("raised", [])) != bool(p.get("boss")) and a in p["have"]:
                p["snags"].pop(a, None)
                try:
                    self.rights(job, p, a, box, bool(p.get("boss")))
                except (Refused, Snag, KeyError, ValueError, TypeError, IndexError, StopIteration, engine.EngineError) as e:
                    job["steps"][-1]["state"] = "failed"
                    p["snags"][a] = f"It said: {connect.plain(e)[:200]}"
        with self.lock:
            self.save()
        if off and p.get("boss"):
            self.step(job, "Making sure that your own login works everywhere")
            self.knock()
        failed += [f"{self.apps[a]['name']}: {t}" for a, t in p["snags"].items() if a in self.apps]
        if failed:
            raise No("Not every account is right yet. " + " ".join(failed))

    def patient(self, a, work, *what):
        """Tries once more after a while, because an app may only just have started."""
        try:
            work(*what)
        except (Refused, KeyError, ValueError, TypeError, IndexError, StopIteration):
            if self.state["apps"][a].get("off"):
                raise
            time.sleep(2)
            self.wait_for(a, 90)
            work(*what)

    def person_in(self, job, p, a, box):
        self.step(job, f"An account for {p['show']} in {self.apps[a]['name']}")
        p["snags"].pop(a, None)
        try:
            if self.state["apps"][a].get("off"):
                raise Snag("It is stopped. This is done when you start it.")
            try:
                self.rights(None, p, a, box, False)
                if a not in p["have"]:
                    self.lower(a, box, p.get("mails", {}).get(a, p["email"]) if a in BY_MAIL else p.get("names", {}).get(a, p["name"]), p.get("ever", []))
                self.patient(a, PEOPLE[a][0], box, {**p, "name": p.get("names", {}).get(a, p["name"]), "email": p.get("mails", {}).get(a, p["email"])})
            except (Refused, KeyError, ValueError, TypeError, IndexError, StopIteration) as e:
                raise Snag(f"It said: {connect.plain(e)[:200]}") from e
            if a not in p["have"]:
                p["have"].append(a)
            if p.get("boss"):
                try:
                    self.rights(job, p, a, box, True)
                except (Refused, KeyError, ValueError, TypeError, IndexError, StopIteration) as e:
                    raise Snag(f"The account is there, but without admin rights yet. It said: {connect.plain(e)[:200]}") from e
        except Snag as e:
            job["steps"][-1]["state"] = "failed"
            p["snags"][a] = str(e)
            log.warning("%s, %s", a, e)

    def pass_by(self):
        """After an update of OneClickarr: apps that can be shared from now on, but were here before. Nobody gets into those by themselves."""
        for p in self.state.get("people", {}).values():
            seen = {*p.get("met", p["want"]), *p["want"], *p.get("passed", [])}
            if new := [a for a in self.state["apps"] if a in PEOPLE and a not in seen]:
                p["passed"] = sorted({*p.get("passed", []), *new})

    def people_into(self, job, names):
        """After an app was added, or started again: whoever should be in it gets in."""
        for a in names:
            own = self.state["apps"].get(a)
            if a in PEOPLE and own and not own.get("checked"):  # its settings may be from before somebody was taken out
                own["checked"] = self.close_old(a)
        for p in self.state.get("people", {}).values():
            for a in sorted((a for a in names if a in PEOPLE and a in self.state["apps"]), key=list(PEOPLE).index):
                missed = a in p.get("passed", [])  # it was there already when OneClickarr learned to give people accounts in it: the owner decides
                if a not in p["want"] and (p.get("boss") or not missed and a not in p.get("met", p["want"]) and p["later"]) and p["password"]:
                    p["want"].append(a)
                if not missed or a in p["want"]:
                    p["met"] = sorted({*p.get("met", p["want"]), a})  # so an app that was left out on purpose stays out
                if a in p["want"] and (a not in p["have"] or a in p["snags"]):
                    self.person_in(job, p, a, self.box())

    def import_people(self, job, names):
        """Finds the accounts that are in the apps already, and puts them in the list. Nothing changes in the apps."""
        self.step(job, "Looking for accounts of other people")
        found, missed = {}, []
        for a in names:
            if a in LISTS:
                try:
                    found[a] = connect.attempt(LISTS[a], self.box(), tries=2)
                except (Snag, engine.EngineError) as e:
                    missed.append(f"{self.apps[a]['name']}: {e}")
        with self.lock:
            everyone, login = self.state.setdefault("people", {}), self.state["login"]
            owner = {login["user"], *(str((own.get("login") or {}).get("user", "")).lower() for own in self.state["apps"].values())} - {""}
            for a in found:
                found[a] = [{**u, "boss": u.get("boss") or u["name"].lower() in owner} for u in found[a]]
            new, bosses = merge(everyone, found, login["user"], login.get("email", "").lower())
            for p in everyone.values():
                p["met"] = sorted({*p.get("met", p["want"]), *found})
            back = {p["name"] for p in everyone.values()}
            self.state["former"] = [f for f in self.state.get("former", []) if f[0] not in back]
            self.save()
        text = f"Found {', '.join(new[:12])}{f' and {len(new) - 12} more' if len(new) > 12 else ''}" if new else "Found no new accounts"
        job["steps"][-1]["text"] = text + (f". {bosses} that can change everything {'was' if bosses == 1 else 'were'} left alone" if bosses else "")
        if missed:
            job["steps"][-1]["text"] += ". Not answered: " + " ".join(missed)

    def close_old(self, a):
        """Settings that stayed, or came from a backup, can still have the accounts of people who should not be in any more."""
        everyone = list(self.state.get("people", {}).values())
        inside = {x for p in everyone if a in p["want"] for x in (p["name"], p["email"])}
        out = [(p["name"], p["email"], p.get("ever", [])) for p in everyone if a not in p["want"] and a in p.get("met", [])] + [(*f, [])[:3] for f in self.state.get("former", [])]
        fine = True
        for name, email, ever in out:
            if (email if a in BY_MAIL else name) in inside:
                continue
            self.lower(a, self.box(), email if a in BY_MAIL else name, ever)
            try:
                self.patient(a, PEOPLE[a][1], self.box(), name, *([email] if a in BY_MAIL else []))
            except (Refused, Snag, KeyError, ValueError, TypeError, IndexError, StopIteration, engine.EngineError) as e:
                log.warning("Closing an old account in %s failed: %s", a, connect.plain(e)[:200])
                fine = False
        self.state["apps"][a].pop("still_in", None)
        if out and a in LISTS:  # an account that manages everything and was not made from here is not ours to delete, but the owner has to know
            with contextlib.suppress(Refused, Snag, KeyError, ValueError, TypeError, engine.EngineError):
                gone = {(x[1] if a in BY_MAIL else x[0]).lower() for x in out if (x[1] if a in BY_MAIL else x[0]) not in inside}
                left = [u["name"] for u in LISTS[a](self.box()) if str(u.get("email" if a in BY_MAIL else "name", "")).lower() in gone]
                if left:
                    self.state["apps"][a]["still_in"] = f"{' and '.join(left)}, who you took out, can still sign in there. Delete that account in the app, if they should not."
                    fine = False
        return fine

    def people_out(self, a):
        """The accounts in an app are gone, or from an older day. Whoever should be in it gets in again the next time it is connected."""
        for p in self.state.get("people", {}).values():
            p["have"] = [x for x in p["have"] if x != a]
            p["snags"].pop(a, None)
            p["raised"] = [x for x in p.get("raised", []) if x != a]
            if not p["password"]:  # nobody can make it again without one
                p["want"] = [x for x in p["want"] if x != a]
        self.state["apps"].get(a, {}).pop("checked", None)
