"""How each app is told about the one login, and how that is taken back. See single.py.

one: {"issuer": address of Authelia, "id", "secret", "base": the address of the app, "word": what its button says}
Every app keeps its own login, only knows people it already has, and makes no new accounts.
"""
import contextlib
import json
import sqlite3

from . import connect, engine, tdarr
from .connect import Later, Snag, immich, key_of, next_words, strange
from .feeds import FEEDS, ago, seconds
from .net import Refused, ask
from .single import BACK, CLIENTS, LINKS

ASKS = "openid profile email"


def app(name, to, **more):
    """to: where the app wants its visitors back. owner: only the owner may use it, because it knows no other people."""
    CLIENTS[name] = {"to": to, **more}

    def keep(pair):
        LINKS[name], BACK[name] = pair
        return pair
    return keep


# ---- Told through their own settings ----

def shelf(box, values):
    url = box.url("audiobookshelf")
    try:
        user = ask(f"{url}/login", "POST", dict(zip(("username", "password"), box.login("audiobookshelf")))).json()["user"]
    except Refused as e:
        raise strange(e, "Audiobookshelf does not know the login that OneClickarr has for it.") from None
    ask(f"{url}/api/auth-settings", "PATCH", values, headers={"Authorization": f"Bearer {user.get('accessToken') or user['token']}"})


def shelf_on(box, one):
    at = f"{one['issuer']}/api/oidc"
    shelf(box, {
        "authActiveAuthMethods": ["local", "openid"], "authOpenIDIssuerURL": one["issuer"], "authOpenIDAuthorizationURL": f"{at}/authorization", "authOpenIDTokenURL": f"{at}/token", "authOpenIDUserInfoURL": f"{at}/userinfo",
        "authOpenIDJwksURL": f"{one['issuer']}/jwks.json", "authOpenIDLogoutURL": None, "authOpenIDClientID": one["id"], "authOpenIDClientSecret": one["secret"], "authOpenIDTokenSigningAlgorithm": "RS256", "authOpenIDButtonText": one["word"],
        "authOpenIDAutoLaunch": False, "authOpenIDAutoRegister": False, "authOpenIDMatchExistingBy": "username", "authOpenIDMobileRedirectURIs": ["audiobookshelf://oauth"], "authOpenIDSubfolderForRedirectURLs": ""})


app("audiobookshelf", ["/auth/openid/callback", "/auth/openid/mobile-redirect"], more=["audiobookshelf://oauth"], pkce=True)((shelf_on, lambda box: shelf(box, {"authActiveAuthMethods": ["local"]})))


def photos(box, change):
    signed = {"x-api-key": key_of("immich", box)}
    now = immich(box, "system-config", signed=signed)
    now["oauth"].update({k: v for k, v in change.items() if k in now["oauth"]})
    immich(box, "system-config", "PUT", now, signed)


def photos_on(box, one):
    if box.mail("immich").lower() != box.email.lower():
        raise Later(f"Immich knows you as {box.mail('immich')}, and the one login uses {box.email}. Change the address in Immich, under Account settings.")
    photos(box, {"enabled": True, "issuerUrl": one["issuer"], "clientId": one["id"], "clientSecret": one["secret"], "scope": ASKS, "buttonText": one["word"], "autoRegister": False, "autoLaunch": False, "tokenEndpointAuthMethod": "client_secret_post", "signingAlgorithm": "RS256", "profileSigningAlgorithm": "none"})


app("immich", ["/auth/login", "/user-settings"], more=["app.immich:///oauth-callback"], auth="client_secret_post", pkce=True)((photos_on, lambda box: photos(box, {"enabled": False})))


def kavita_on(box, one):
    if not one["locked"]:
        raise Later("Kavita only takes the one login over an address with https. Switch on Easy addresses under Settings, Network.")
    kavita(box, {"authority": one["issuer"], "clientId": one["id"], "secret": one["secret"], "provisionAccounts": False, "requireVerifiedEmail": True, "syncUserSettings": False, "autoLogin": False, "disablePasswordAuthentication": False, "providerName": one["word"]})


def kavita(box, change):
    url = box.url("kavita")
    try:
        me = ask(f"{url}/api/Account/login", "POST", dict(zip(("username", "password"), box.login("kavita")))).json()
    except Refused as e:
        raise strange(e, "Kavita does not know the login that OneClickarr has for it.") from None
    signed = {"Authorization": f"Bearer {me['token']}"}
    if change and (me.get("email") or "").lower() != box.email.lower():  # it finds people by their address
        ask(f"{url}/api/Account/update/email", "POST", {"email": box.email, "password": box.login("kavita")[1]}, headers=signed)
    now = ask(f"{url}/api/Settings", headers=signed).json()
    now["oidcConfig"] = {**(now.get("oidcConfig") or {}), **(change or {"authority": "", "clientId": "", "secret": ""})}
    ask(f"{url}/api/Settings", "POST", now, headers=signed, timeout=40)
    box.again("kavita")  # it only reads this when it starts


app("kavita", ["/signin-oidc"], safe=True, auth="client_secret_post", pkce=True)((
    kavita_on, lambda box: kavita(box, None)))


def port(box, change):
    url = box.url("portainer")
    try:
        token = ask(f"{url}/api/auth", "POST", dict(zip(("Username", "Password"), box.login("portainer")))).json()["jwt"]
    except Refused as e:
        raise strange(e, "Portainer does not know the login that OneClickarr has for it.") from None
    ask(f"{url}/api/settings", "PUT", change, headers={"Authorization": f"Bearer {token}"})


app("portainer", ["", "/"], auth="client_secret_post", owner=True, fixed=True)((
    lambda box, one: port(box, {"AuthenticationMethod": 3, "OAuthSettings": {"ClientID": one["id"], "ClientSecret": one["secret"], "AuthorizationURI": f"{one['issuer']}/api/oidc/authorization", "AccessTokenURI": f"{one['issuer']}/api/oidc/token", "ResourceURI": f"{one['issuer']}/api/oidc/userinfo",
                                                                                 "RedirectURI": one["base"], "LogoutURI": "", "UserIdentifier": "preferred_username", "Scopes": "openid profile email groups", "OAuthAutoCreateUsers": False, "SSO": True, "AuthStyle": 1}}),
    lambda box: port(box, {"AuthenticationMethod": 1})))


def cleaner(box, change):
    signed = {"X-Api-Key": key_of("cleanuparr", box)}
    now = ask(f"{box.url('cleanuparr')}/api/account/oidc", headers=signed).json()
    ask(f"{box.url('cleanuparr')}/api/account/oidc", "PUT", {**now, **change}, headers=signed)


app("cleanuparr", ["/api/auth/oidc/callback"], auth="client_secret_post", owner=True, pkce=True)((
    lambda box, one: cleaner(box, {"enabled": True, "issuerUrl": one["issuer"], "clientId": one["id"], "clientSecret": one["secret"], "scopes": ASKS, "providerName": "one login", "redirectUrl": "", "exclusiveMode": False}),
    lambda box: cleaner(box, {"enabled": False})))


def cloud_on(box, one):
    names = json.loads(next_words(box, "app:list", "--output=json"))
    if "user_oidc" not in names["enabled"]:
        next_words(box, *(("app:enable", "user_oidc") if "user_oidc" in names["disabled"] else ("app:install", "user_oidc")), timeout=240)
    next_words(box, "security:certificates:import", "/usr/share/oneclickarr/home.pem")
    for key, value, kind in (("auto_provision", "false", "boolean"), ("httpclient.allow_local_address", "true", "boolean"), ("login_label", one["word"], "string"), ("default_token_endpoint_auth_method", "client_secret_post", "string")):
        next_words(box, "config:system:set", "user_oidc", key, f"--value={value}", f"--type={kind}")
    if not box.run("nextcloud", [], ["sh", "-c", "grep -rq allow_local_address /var/www/html/custom_apps/user_oidc/lib /var/www/html/apps/user_oidc/lib 2>/dev/null"], None)[0]:  # an older copy only knows the switch for everything
        next_words(box, "config:system:set", "allow_local_remote_servers", "--value=true", "--type=boolean")
        box.own("nextcloud")["opened"] = True
    next_words(box, "config:app:set", "--type=boolean", "--lazy", "--value=1", "user_oidc", "allow_insecure_http")  # at home it is opened by its number
    next_words(box, "user_oidc:provider", "one-login", f"--clientid={one['id']}", "--clientsecret-env=ONE_SECRET" if cloud_env(box) else f"--clientsecret={one['secret']}", f"--discoveryuri={one['issuer']}/.well-known/openid-configuration",
               f"--scope={ASKS}", "--unique-uid=0", "--mapping-uid=preferred_username", env={"ONE_SECRET": one["secret"]})


def cloud_env(box):
    """Newer copies take the secret from the environment, so that it is not in the list of running programs."""
    return "--clientsecret-env" in next_words(box, "help", "user_oidc:provider")


def cloud_off(box):
    with contextlib.suppress(Snag):  # it is gone already
        next_words(box, "user_oidc:provider:delete", "one-login", "--force")
        if box.own("nextcloud").pop("opened", None):
            next_words(box, "config:system:delete", "allow_local_remote_servers")


app("nextcloud", ["/apps/user_oidc/code", "/index.php/apps/user_oidc/code"], auth="client_secret_post", pkce=True)((cloud_on, cloud_off))


# ---- Told when they start ----

def through(name, values):
    return lambda box, one: box.give(name, "single", values(box, one)), lambda box: box.give(name, "single", {})


app("komga", ["/login/oauth2/code/authelia"])(through("komga", lambda box, one: {
    "KOMGA_OAUTH2_ACCOUNT_CREATION": "false", "KOMGA_OIDC_EMAIL_VERIFICATION": "true", **{f"SPRING_SECURITY_OAUTH2_CLIENT_{k}": v for k, v in {
        "REGISTRATION_AUTHELIA_PROVIDER": "authelia", "REGISTRATION_AUTHELIA_CLIENT_ID": one["id"], "REGISTRATION_AUTHELIA_CLIENT_SECRET": one["secret"], "REGISTRATION_AUTHELIA_CLIENT_NAME": "one login", "REGISTRATION_AUTHELIA_SCOPE": "openid,profile,email",
        "REGISTRATION_AUTHELIA_AUTHORIZATION_GRANT_TYPE": "authorization_code", "REGISTRATION_AUTHELIA_REDIRECT_URI": "{baseScheme}://{baseHost}{basePort}{basePath}/login/oauth2/code/authelia", 
        # Each address by itself. With only the issuer, Komga asks it at every start, and does not start at all while Authelia is away
        "PROVIDER_AUTHELIA_AUTHORIZATION_URI": f"{one['issuer']}/api/oidc/authorization", "PROVIDER_AUTHELIA_TOKEN_URI": f"{one['issuer']}/api/oidc/token", "PROVIDER_AUTHELIA_JWK_SET_URI": f"{one['issuer']}/jwks.json", "PROVIDER_AUTHELIA_USER_INFO_URI": f"{one['issuer']}/api/oidc/userinfo", "PROVIDER_AUTHELIA_USER_NAME_ATTRIBUTE": "preferred_username"}.items()}}))

def games_on(box, one):
    """RomM only connects an account that has a password when it knows the number of the person, so it gets told."""
    text = "".join(f"update users set oidc_issuer = {hexed(one['issuer'])}, oidc_sub = {hexed(number)} where username = {hexed(name)};" for name, _, number in one["people"])
    worked, said = engine.command(["exec", "-i", "oneclickarr-romm-database", "sh", "-c", 'MYSQL_PWD="$MARIADB_PASSWORD" exec mariadb -u"$MARIADB_USER" "$MARIADB_DATABASE"'], timeout=40, text=text)
    if not worked:
        raise Snag(f"RomM did not take it: {said[-200:]}")
    games_told(box, one)


def hexed(text):
    return f"cast(0x{text.encode().hex()} as char character set utf8mb4)"


games_told, games_off = through("romm", lambda box, one: {
    "OIDC_ENABLED": "true", "OIDC_ALLOW_REGISTRATION": "false", "OIDC_AUTOLOGIN": "false", "OIDC_PROVIDER": "one login", "OIDC_CLIENT_ID": one["id"], "OIDC_CLIENT_SECRET": one["secret"], "OIDC_REDIRECT_URI": f"{one['base']}/api/oauth/openid", "OIDC_SERVER_APPLICATION_URL": one["issuer"],
    "OIDC_TLS_CACERTFILE": "/usr/share/oneclickarr/home.pem"})
app("romm", ["/api/oauth/openid"], fixed=True, each=True)((games_on, games_off))

PAPERS = """
import json, os
from allauth.account.models import EmailAddress
from django.contrib.auth.models import User
name, password = json.loads(os.environ["ONE"])
for u in User.objects.exclude(email=""):
    EmailAddress.objects.update_or_create(user=u, email=u.email.lower(), defaults={"verified": True, "primary": True})
me = User.objects.filter(username=name).first()
if me and not me.has_usable_password():
    me.set_password(password)
    me.save()
"""


def papers_on(box, one):
    """Paperless takes the password away from an account whose address nobody confirmed, at the first visit with another login. So the addresses are confirmed first."""
    worked, said = engine.command(["exec", "-i", "-e", "ONE", "-w", "/usr/src/paperless/src", "oneclickarr-paperless", "python3", "manage.py", "shell"], timeout=90, text=PAPERS, env={"ONE": json.dumps(box.login("paperless"))})
    if not worked:
        raise Snag(f"Paperless did not take it: {said[-200:]}")
    papers_told(box, one)


papers_told, papers_off = through("paperless", lambda box, one: {
    "PAPERLESS_APPS": "allauth.socialaccount.providers.openid_connect", "PAPERLESS_SOCIALACCOUNT_ALLOW_SIGNUPS": "false", "PAPERLESS_ACCOUNT_DEFAULT_HTTP_PROTOCOL": one["base"].split(":")[0],
    "PAPERLESS_SOCIALACCOUNT_PROVIDERS": json.dumps({"openid_connect": {"SCOPE": ASKS.split(), "OAUTH_PKCE_ENABLED": True, "APPS": [{"provider_id": "authelia", "name": "one login", "client_id": one["id"], "secret": one["secret"], "settings": {
        "server_url": f"{one['issuer']}/.well-known/openid-configuration", "verified_email": True, "email_authentication": True, "token_auth_method": "client_secret_basic"}}]}})})
app("paperless", ["/accounts/oidc/authelia/login/callback/"], pkce=True, each=True)((papers_on, papers_off))


def logs_on(box, one):
    path = box.file("dozzle", "users.yml")
    with open(path, encoding="utf-8") as f:
        now = f.read()
    try:
        known = json.loads(now)
    except ValueError as e:  # the person writes this file, which is their right
        raise Snag(f"You changed the list of people of Dozzle yourself. Add your address {box.email} there as `email`, and its button works.") from e
    me = known["users"].get(box.user)
    if me is not None and me.get("email") != box.email:
        me["email"] = box.email
        box.write(path, json.dumps(known, indent=1) + "\n")
    logs_told(box, one)


logs_told, logs_off = through("dozzle", lambda box, one: {"DOZZLE_AUTH_OIDC_ISSUER": one["issuer"], "DOZZLE_AUTH_OIDC_CLIENT_ID": one["id"], "DOZZLE_AUTH_OIDC_CLIENT_SECRET": one["secret"], "DOZZLE_AUTH_OIDC_NAME": "one login"})
app("dozzle", ["/api/auth/callback"], owner=True)((logs_on, logs_off))

app("vaultwarden", ["/identity/connect/oidc-signin"], pkce=True)(through("vaultwarden", lambda box, one: {
    "SSO_ENABLED": "true", "SSO_ONLY": "false", "SSO_SIGNUPS_MATCH_EMAIL": "true", "SSO_ALLOW_UNKNOWN_EMAIL_VERIFICATION": "false", "SSO_AUTHORITY": one["issuer"], "SSO_CLIENT_ID": one["id"], "SSO_CLIENT_SECRET": one["secret"], "SSO_PKCE": "true", "SSO_SCOPES": "email profile offline_access"}))


def books_on(box, one):
    url, signed = f"{box.url('bindery')}/api/v1/auth/oidc/providers", {"X-Api-Key": key_of("bindery", box)}
    others = [p for p in ask(url, headers=signed).json() or [] if p["id"] != "one-login"]
    ask(url, "PUT", [*others, {"id": "one-login", "name": "one login", "issuer": one["issuer"], "client_id": one["id"], "client_secret": one["secret"], "scopes": ASKS.split()}], headers=signed)
    try:  # its own way to set this is missing: it only connects by an address, and has no field for one
        with contextlib.closing(sqlite3.connect(box.file("bindery", "bindery.db"), timeout=10)) as db, db:
            for name, mail, number in one["people"]:
                db.execute("update users set oidc_issuer = ?, oidc_sub = ?, email = coalesce(nullif(email, ''), ?) where username = ?", (one["issuer"], number, mail, name))
    except sqlite3.Error as e:
        raise Snag(f"Bindery did not take it: {e}") from e
    box.give("bindery", "single", {"BINDERY_OIDC_AUTO_PROVISION": "false", "BINDERY_OIDC_EMAIL_LINK": "false", "BINDERY_TRUSTED_PROXY": "172.16.0.0/12"})


def books_off(box):
    url, signed = f"{box.url('bindery')}/api/v1/auth/oidc/providers", {"X-Api-Key": key_of("bindery", box)}
    ask(url, "PUT", [p for p in ask(url, headers=signed).json() or [] if p["id"] != "one-login"], headers=signed)
    box.give("bindery", "single", {})


app("bindery", ["/api/v1/auth/oidc/one-login/callback"], pkce=True, each=True)((books_on, books_off))

app("tdarr", ["/api/v2/public/auth/sso/oidc/callback"], owner=True, fixed=True)((tdarr.single_on, tdarr.single_off))


def feed(box):
    """Which apps have the button, and who came in lately."""
    told = box.desk.state["apps"]["authelia"].get("told", {})
    mine = [a for a in LINKS if a in box.desk.state["apps"] and not box.there(a)]
    rows = [{"name": box.name(a), "text": "Has the button for the one login" if a in told else "Does not have the button yet", "word": "Connected" if a in told else "Waits", "state": "running" if a in told else "stopped"} for a in mine]
    last, wrong = [], 0
    with contextlib.suppress(sqlite3.Error, OSError):
        db = sqlite3.connect(f"file:{box.file('authelia', 'db.sqlite3')}?mode=ro", uri=True, timeout=3)
        try:
            last = db.execute("select username, max(time) from authentication_logs where successful = 1 group by username order by 2 desc limit 5").fetchall()
            wrong = db.execute("select count(*) from authentication_logs where successful = 0 and time > datetime('now', '-7 days')").fetchone()[0]
        finally:
            db.close()
    said = ", ".join(f"{who} {ago(seconds(str(when)))}" for who, when in last)
    return {"text": f"Signed in last: {said}." if said else "Nobody signed in with it yet.", "show": [("Apps with it", len(told)), ("Wrong tries this week", wrong)], "rows": rows}, []


FEEDS["authelia"] = feed


def single(name):
    return lambda box: box.desk.link_single(name)(box)


connect.MORE += [(name, "authelia", single(name)) for name in LINKS]
connect.PREPARE["authelia"] = lambda box: box.desk.write_single()
