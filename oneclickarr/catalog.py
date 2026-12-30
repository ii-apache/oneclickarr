"""Reads the app descriptions in catalog/<app>/app.json and turns them into a compose file."""
import json
import os
import re

from . import brings, connect, drives, extras, guard, papers, single_apps, smarthome, tdarr, widgets  # noqa: F401  they add their apps to connect.py

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalog")
SLOT = re.compile(r"\{([a-z0-9_]+(?:\.[a-z0-9_]+)?)\}")
NETWORK = "oneclickarr-apps"
# Every kind of thing, and its folder inside the main folder. Each can also be kept somewhere else, for example on a NAS.
SPOTS = {**{k: f"media/{k}" for k in ("movies", "tv", "anime", "music", "books", "comics", "audiobooks", "podcasts", "games")}, "photos": "photos", "cloud": "cloud"}


def load():
    """All apps by id, in the order of catalog/order.json."""
    with open(os.path.join(HERE, "order.json"), encoding="utf-8") as f:
        order = json.load(f)
    with open(os.path.join(HERE, "help.json"), encoding="utf-8") as f:
        places = json.load(f)
    apps = {}
    for group in order["groups"]:
        for name in group["apps"]:
            with open(os.path.join(HERE, name, "app.json"), encoding="utf-8") as f:
                app = json.load(f)
            with open(os.path.join(HERE, name, "guide.md"), encoding="utf-8") as f:
                app["guide"] = f.read()
            app["id"], app["group"] = name, group["id"]
            app["plugins"] = plugins(name)
            app["guide"] = app["guide"].rstrip() + "\n" + more_help(app, places.get(name, []))
            for p in app["plugins"]["list"]:
                p["guide"] = p["guide"].rstrip() + "\n" + more_help(app, places.get(f"{name}/{p['id']}", []), p)
            apps[name] = app
    return order, apps


def more_help(app, places, plugin=None):
    """The last chapter of every guide: what to try here, and who else can help. The addresses are in catalog/help.json."""
    spot, links = f"page:app/{app['id']}", list(places)
    own = plugin or app
    if own["website"].rstrip("/") not in {to.rstrip("/") for _, to in links}:
        links.append([f"The website of {own['name']}", own["website"]])
    lines = [f"1. Press **Fix it** behind the three dots on [the page of {app['name']}]({spot}). It repairs the usual problems by itself.",
             f"2. Look at [the log]({spot}/log). The last lines often name the problem.",
             "3. Is something missing in this guide? These pages go further:",
             *(f"- [{text}]({to})" for text, to in links)]
    if plugin:
        lines.append(f"- [More help for {app['name']}](guide:{app['id']}/where-to-get-more-help)")
    lines.append("Do you want to ask somebody? [Getting help](page:guides/help) shows how, and what to leave out.")
    return "\n".join(["## Where to get more help", *lines, ""])


def plugins(name):
    """The plugins that go inside an app, each with its own guide."""
    try:
        with open(os.path.join(HERE, name, "plugins.json"), encoding="utf-8") as f:
            found = json.load(f)
    except FileNotFoundError:
        return {"list": []}
    for plugin in found["list"]:
        with open(os.path.join(HERE, name, "plugins", f"{plugin['id']}.md"), encoding="utf-8") as f:
            plugin["guide"] = f.read()
    return found


MORE, DEEP = ("entrypoint", "working_dir", "hostname"), ("privileged", "pid", "sysctls", "ulimits", "tty", "stdin_open", "read_only")  # only in apps that the person added, see anyapp.py


def alone(app):
    """An app that somebody added and that has several parts: they get a network of their own."""
    return bool(app.get("mine")) and len(app["services"]) > 1


def own_net(a):
    return f"oneclickarr-own-{a}"


def deep(value, fn):
    if isinstance(value, dict):
        return {k: deep(v, fn) for k, v in value.items()}
    if isinstance(value, list):
        return [deep(v, fn) for v in value]
    return fn(value) if isinstance(value, str) else value


LOGS = {"driver": "local", "options": {"max-size": "10m", "max-file": "3"}}  # Docker alone would keep everything an app ever said


def fill(text, values):
    """Puts values in the {places} of a text. An unknown place is a mistake in the catalog."""
    return SLOT.sub(lambda m: str(values[m.group(1)]), text)


def home_of(path, data, places):
    """Where 'media/books/Calibre' really is, when books are kept somewhere else than in the main folder."""
    for kind, spot in SPOTS.items():
        if places.get(kind) and (path == spot or path.startswith(spot + "/")):
            return places[kind] + path[len(spot):]
    return f"{data}/{path}"


def fast_places(fast):
    """Downloads that go to a fast drive first: {part of the downloads folder: where it really is}"""
    return {part: f"{fast['path']}/{part}" for part in ("usenet", "torrents") if part == "usenet" or fast.get("torrents")} if fast else {}


def holds(app):
    """The kinds of things an app works with."""
    parts = list(app["services"].values())
    inside = lambda path, spot: path == spot or path.startswith(spot + "/")  # noqa: E731
    out = {k for part in parts for k in part.get("media", [])}
    out |= {k for k, spot in SPOTS.items() if any(inside(p, spot) for p in app.get("data", [])) or any(inside(v.split(":")[0].removeprefix("{data}/"), spot) for part in parts for v in part.get("volumes", []))}
    return sorted(out)


def _yaml(value, depth=0):
    pad = "  " * depth
    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            if isinstance(item, (dict, list)) and item:
                lines.append(f"{pad}{key}:\n{_yaml(item, depth + 1)}")
            else:
                lines.append(f"{pad}{key}: {json.dumps(item, ensure_ascii=False)}")
        return "\n".join(lines)
    return "\n".join(f"{pad}- {json.dumps(item, ensure_ascii=False)}" for item in value)


def parts_of(app, own):
    """The parts of an app that can run now: some wait for a key another part makes first."""
    return [p for p, spec in app["services"].items() if not spec.get("waits_for") or own.get("secrets", {}).get(spec["waits_for"])]


def inner_door(port):
    """The number that Nginx Proxy Manager uses inside its container for the https door of an app. Its own ones are all below 10000."""
    return port + 20000 if port < 40000 else port - 20000


def services_of(app, own, common, vpn):
    """The compose services of one installed app.

    own: what is saved for this app (port, options, secrets). common: values every app shares.
    vpn: True when this app goes through the VPN, or the name of the Gluetun somebody made themselves.
    """
    port = own["port"]
    values = {**common, "lb": "{", "port": port, "config": f"{common['folder']}/config/{app['id']}"}
    values.update({f"option.{k}": str(v).lower() if isinstance(v, bool) else v for k, v in own.get("options", {}).items()})
    values.update({f"secret.{k}": v for k, v in own.get("secrets", {}).items()})
    # An app with a database next to it keeps its own files apart. A Nextcloud from before that has them in the folder itself.
    values["files"] = f"{values['config']}/files" if own.get("secrets", {}).get("database") else values["config"]
    out, running = {}, parts_of(app, own)
    for part in running:
        spec = app["services"][part]
        service = part if part == app["id"] else f"{app['id']}-{part}"
        image = own.get("images", {}).get(part) or spec["image"]
        entry = {
            "image": image,
            "container_name": f"oneclickarr-{service}",
            "restart": "unless-stopped",
            "logging": LOGS,
            "labels": {"oneclickarr.app": f"{app['id']}/{part}", "com.centurylinklabs.watchtower.enable": "false"},
        }
        if own.get("images", {}).get(part) or spec.get("made"):
            entry["pull_policy"] = "never"
        env = {"TZ": common["timezone"]}
        env.update({k: fill(v, values).replace("$", "$$") for k, v in spec.get("env", {}).items()})
        if own.get("secrets", {}).get("database"):
            env.update({k: fill(v, values).replace("$", "$$") for k, v in spec.get("env_database", {}).items()})
        if common.get("network"):
            env.update(spec.get("env_network", {}))
        if part == app["id"]:  # what an app learned about the others, such as their keys
            env.update({k: str(v).replace("$", "$$") for part_of in own.get("env", {}).values() for k, v in part_of.items()})
        volumes = []
        if common.get("seal"):  # every app accepts the certificates of this server. The names are those that OpenSSL, Python, Node and curl look for
            trust = "/usr/share/oneclickarr"
            env = {"SSL_CERT_FILE": f"{trust}/all.pem", "REQUESTS_CA_BUNDLE": f"{trust}/all.pem", "CURL_CA_BUNDLE": f"{trust}/all.pem", "NODE_EXTRA_CA_CERTS": f"{trust}/home.pem", **env} if spec.get("trusts", True) else env
            for name in spec.get("without", []):  # an image that takes a name for something else
                env.pop(name, None)
            if spec.get("java"):
                env["JAVA_TOOL_OPTIONS"] = f"-Djavax.net.ssl.trustStore={trust}/all.jks -Djavax.net.ssl.trustStorePassword=changeit -Djavax.net.ssl.trustStoreType=JKS {env.get('JAVA_TOOL_OPTIONS', '')}".strip()
            volumes += [f"{common['folder']}/seal/trust:{trust}:ro"] if spec.get("trusts", True) else []
            volumes += [f"{common['folder']}/seal/server:/seal:ro"] if spec.get("keys") else []
        entry["environment"] = {k: v for k, v in env.items() if v != ""}
        for v in spec.get("volumes", []):  # "from:to", or "from:to:ro"
            source, target, *how = v.split(":")
            outside = home_of(source[7:], common["data"], common["places"]) if source.startswith("{data}/") else fill(source, values)
            volumes.append(drives.bind(outside, target, common.get("volumes", {}), how == ["ro"], source == "{data}/cloud"))
        if any(v.split(":")[0] == "{data}" for v in spec.get("volumes", [])):  # the apps see the same path as always, so none of them has to know
            volumes += [drives.bind(p, f"/data/downloads/{part_of}", common.get("volumes", {})) for part_of, p in fast_places(common.get("fast")).items()]
        for kind in spec.get("media", []):  # folders the person keeps somewhere else
            if common["places"].get(kind):
                volumes.append(drives.bind(common["places"][kind], f"/data/media/{kind}", common.get("volumes", {}), spec.get("media_read_only")))
        if part == app["id"]:  # folders of other apps that this one was given, see guard.py
            volumes += own.get("mounts", [])
        if volumes:
            entry["volumes"] = [v.replace("$", "$$") if isinstance(v, str) else v for v in volumes]
        for key in ("user", "command", "shm_size", "stop_grace_period", *(MORE if app.get("mine") else ())):
            if key in spec:
                entry[key] = [fill(v, values) for v in spec[key]] if isinstance(spec[key], list) else fill(spec[key], values)
        for key in ("cap_add", "cap_drop", "security_opt", "devices", "init", "healthcheck", "extra_hosts", "tmpfs", *(DEEP if app.get("mine") else ())):
            if key in spec:
                entry[key] = spec[key]
        if app.get("mine"):  # a stranger wrote these, so no sign in them may mean something to Docker Compose
            entry.update({k: deep(entry[k], lambda v: fill(v, values).replace("$", "$$")) for k in ("command", "entrypoint", "healthcheck", "user", "working_dir", "hostname") if k in entry and k not in ("user",)})
        if spec.get("graphics") and common["graphics"] and own.get("options", {}).get("graphics", True):
            entry["devices"] = entry.get("devices", []) + ["/dev/dri:/dev/dri"]
            entry["group_add"] = [str(g) for g in common["graphics"]]
        if spec.get("depends_on"):
            entry["depends_on"] = [p if p == app["id"] else f"{app['id']}-{p}" for p in spec["depends_on"] if p in running]
        if spec.get("drives"):
            entry["devices"] = [f"{d}:{d}" for d in common["drives"]]
        if spec.get("host_network"):
            entry["network_mode"] = "host"
        elif vpn and part == app["id"]:
            entry["network_mode"] = "service:vpn" if vpn is True else f"container:{vpn}"
            if vpn is True:
                entry["depends_on"] = ["vpn"]
        else:
            entry["networks"] = [NETWORK] if not alone(app) else {own_net(app["id"]): {"aliases": spec.get("called") or [part]}, **({NETWORK: {}} if part == app["id"] else {})}  # the parts call each other by names such as "db", which other apps have too
            ports = publish(app, own, common) if part == app["id"] and not own.get("locked") else []
            if ports:
                entry["ports"] = ports
        if spec.get("only_here"):  # for another part that runs in the network of the computer itself
            entry["ports"] = entry.get("ports", []) + [f"127.0.0.1:{outside}:{inside}" for outside, inside in spec["only_here"]]
        out[service] = entry
    return out


def inside_port(app, own):
    """The port the app listens on inside its container (some follow the outside port)."""
    return own["port"] if app.get("inside") == "same" else app.get("inside", own["port"])


EVERYWHERE = "0.0.0.0"  # at home. Without it, Docker also opens the newer kind of address (IPv6), which not every router protects


def publish(app, own, common):
    at = f"{common.get('listen') or EVERYWHERE}:"
    if app.get("inward") and common.get("alone"):  # only for the other apps. It has no password, so nobody else gets to it
        at = "127.0.0.1:"
    kinds = app.get("port_kinds", ["tcp"])
    ports = [f"{at}{own['port']}:{inside_port(app, own)}/{kind}" for kind in kinds] if app.get("port") else []
    for p in app.get("extra_ports", []):
        if p["port"] in own.get("without", []):
            continue
        places = [f"{ip}:" for ip in common.get("dns_at", [])] if p["port"] == 53 and not common.get("listen") else []
        ports += [f"{place}{p['port']}:{p.get('inside', p['port'])}/{p.get('kind', 'tcp')}" for place in places or [at]]
    return ports


def compose(apps, installed, common, vpn_apps, extra=None, tunnel=None):
    """The whole compose file as text."""
    services = {}
    installed = {name: own for name, own in installed.items() if not own.get("there")}  # the others have a compose file of their own
    for name, own in installed.items():
        services.update(services_of(apps[name], own, common, name in vpn_apps and (tunnel or True)))
    services.update({name: {**s, "logging": LOGS, "cpu_shares": 256} for name, s in (extra or {}).items()})  # OneClickarr itself lets the apps go first
    if "proxy" in services:  # apps that only work with https are reached through it, on their own number
        services["proxy"]["ports"] = services["proxy"].get("ports", []) + [f"{common.get('listen') or EVERYWHERE}:{own['port']}:{inner_door(own['port'])}" for own in installed.values() if own.get("locked")]
    if "vpn" in services:
        shared = [p for name in installed if name in vpn_apps for p in publish(apps[name], installed[name], common)]
        if shared:
            services["vpn"]["ports"] = services["vpn"].get("ports", []) + shared
    if common.get("selinux"):
        for s in services.values():
            s["security_opt"] = [*s.get("security_opt", []), "label=disable"]
    body = {"name": "oneclickarr-apps", "services": services, "networks": {NETWORK: {"external": True}, **{own_net(a): {"name": own_net(a)} for a in installed if alone(apps[a])}, **({"family": {"name": "oneclickarr-family"}} if "family" in services else {})}}
    used = sorted({v["source"] for s in services.values() for v in s.get("volumes", []) if isinstance(v, dict) and v.get("type") == "volume"})
    if used:
        body["volumes"] = {name: {"name": name} if name == "oneclickarr-tunnel" else {"external": True, "name": name} for name in used}
    return "# Written by OneClickarr. Change things on its page: edits made here are overwritten.\n" + _yaml(body) + "\n"


def widgets_of(app):
    """What an app brings to the Status page. Several apps can fill the same one, such as Downloads."""
    out = [brings.BOX[app]] if app in brings.BOX else []
    if app in connect.SORTS:
        out.append("stuck")
    if app == "tailscale":
        out.append("devices")
    return out + ([f"feed:{app}"] if app in widgets.ALL_FEEDS else [])


def everything():
    """All that the page needs once: the same for everybody who has this version."""
    from .people import PEOPLE  # knows every app, so not at the top
    with open(os.path.join(HERE, "choose.json"), encoding="utf-8") as f:
        return {**client_view(*load()), "choose": json.load(f), "accounts": list(PEOPLE)}


def client_view(order, apps):
    """What the page may know about the catalog."""
    with open(os.path.join(HERE, "start.md"), encoding="utf-8") as f:
        start = f.read()
    more = {}
    for name in ("stacks", "storage", "backup", "ups", "people", "alerts", "family", "names", "dns", "safety", "help", "already", "grows", "look", "systems", "signin", "anyapp"):
        with open(os.path.join(HERE, f"{name}.md"), encoding="utf-8") as f:
            more[name] = f.read()
    with open(os.path.join(HERE, "stacks.json"), encoding="utf-8") as f:
        more["bundles"] = json.load(f)
    with open(os.path.join(HERE, "features.json"), encoding="utf-8") as f:
        more["features"] = json.load(f)
    more["links"] = [[a, b, connect.why(a, b)] for a, b, _ in connect.pairs()]
    return {"groups": order["groups"], "suggestions": order["suggestions"], "goes": [g for g in order["goes"] if g["app"] in apps], "start": start, **more, "apps": {k: client_app(k, a) for k, a in apps.items()}}


def client_app(k, a):
    """What the page may know about one app."""
    keep = ("id", "name", "tagline", "about", "group", "icon", "color", "port", "options", "needs", "better_with", "does", "vpn", "open", "website", "signin", "no_page", "guide", "download", "risk", "loses", "ends", "stays_for", "addon_to", "addon_only", "maker", "plugins", "widget", "tells", "memory", "unlisted", "mine")
    return {**{f: a[f] for f in keep if f in a}, "holds": holds(a), "widgets": widgets_of(k), "images": [s["image"].rsplit(":", 1)[0] for s in a["services"].values()]}
