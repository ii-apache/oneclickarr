"""Containers that OneClickarr did not make: what is running on this computer already, and looking after it."""
import functools
import json
import os
import re
import time
import urllib.parse

from . import engine, places

# Ports that never hold a web page
NOT_WEB = {21, 22, 25, 53, 67, 123, 137, 139, 143, 161, 389, 445, 465, 587, 853, 993, 995, 1194, 1433, 1883, 2049, 3306, 3478, 5353, 5432, 5672, 6379, 6881, 8388, 11211, 25565, 27017, 51413, 51820}
USUAL = (80, 8080, 3000, 8000, 5000, 443, 8443, 9443)
TEAMS = ("linuxserver/", "hotio/", "binhex/arch-", "home-operations/", "onedr0p/")
# Other names under which the same app is offered
ALSO = {"vpn": ("gluetun",), "proxy": ("nginx-proxy-manager",), "watchtower": ("containrrr/watchtower",), "seerr": ("jellyseerr", "overseerr"), "calibre-web": ("calibre-web", "calibre-web-automated"), "adguard": ("adguardhome",),
        "plex": ("plex", "pms-docker"), "emby": ("emby", "embyserver"), "qbittorrent": ("qbittorrent", "qbittorrent-nox", "qbittorrentvpn"), "portainer": ("portainer-ce", "portainer-ee"), "unbound": ("unbound",), "nextcloud": ("nextcloud", "nextcloud/all-in-one"),
        "immich": ("immich-server",), "vaultwarden": ("vaultwarden/server",), "scrutiny": ("scrutiny",), "sabnzbd": ("sabnzbd", "sabnzbdvpn")}


def same_app(image, apps):
    """Which app of the App store an image is, or None."""
    name = engine.split_image(image)[0].lower()
    name = re.sub(r"^[^/]+\.[^/]+(:\d+)?/", "", name)  # ghcr.io/, lscr.io/ and the like
    for team in TEAMS:
        name = name.removeprefix(team)
    short = name.rsplit("/", 1)[-1]
    for a, app in apps.items():
        own = engine.split_image(app["services"][a if a in app["services"] else next(iter(app["services"]))]["image"])[0].rsplit("/", 1)[-1]
        if name in ALSO.get(a, ()) or short in (own if own != "server" else a, a, *(n for n in ALSO.get(a, ()) if "/" not in n)):
            return a
    return None


@functools.cache
def known():
    """Well-known apps that are not in the App store: {end of an image name: (name, what is known)}, and the helpers that belong to other apps."""
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalog", "known.json"), encoding="utf-8") as f:
        all_ = json.load(f)
    return {i: (name, app) for name, app in all_["apps"].items() for i in app["images"]}, {i: kind for kind, some in all_["helpers"].items() for i in some}


def plain_image(image):
    """'ghcr.io/team/app:1' -> 'team/app'"""
    return re.sub(r"^(localhost|[^/]+\.[^/]+|[^/]+:\d+)/", "", engine.split_image(image)[0].lower())


def web_link(text):
    """An address somebody wrote into a label, when it is a safe one."""
    try:
        at = urllib.parse.urlsplit(str(text or "").strip())
        ok = at.scheme in ("http", "https") and at.hostname and "@" not in at.netloc and not re.search(r"[\s\"'<>\\\[\]{}]", text.strip())
    except ValueError:
        return ""
    return text.strip()[:300] if ok else ""


PLAIN = {"app", "web", "server", "main", "frontend", "ui", "www", "service", "webserver", "core"}  # says nothing without the name of what it is part of
STORES = {"db", "database", "data", "postgres", "mysql", "mariadb", "mongo", "mongodb", "redis", "cache"}


def spoken_name(name, project):
    """'media-my_app-1' -> 'My app'. Only for the page: everything else uses the real name."""
    short = re.sub(r"[-_]\d{1,2}$", "", name) if project else name
    if project and re.match(rf"{re.escape(project)}[-_].", short):
        short = short[len(project) + 1:]
        if short.lower() in PLAIN:
            short = project
        elif short.lower() in STORES:
            short = f"{project} {short}"
    short = re.sub(r"[-_.]+", " ", short).strip() or name
    return short[:1].upper() + short[1:]


def called(name, image, labels, project):
    """What a container says about itself, and what its image is known for: {title, text, icon, color, link, port, kind}"""
    path = plain_image(image)
    short = path.rsplit("/", 1)[-1]
    apps, helpers = known()
    word = lambda key, most: " ".join(str(labels.get(key) or "").split())[:most]  # noqa: E731
    title, app = apps.get(path) or apps.get(short) or ("", {})
    kind = helpers.get(short) or ("database" if short.startswith(("postgres", "pgvecto")) else None)
    says = word("homepage.name", 40)
    return {"title": says or title or spoken_name(name, project), "text": word("homepage.description", 90) or app.get("text", ""), "icon": app.get("icon") or ("database" if kind else "box"), "color": app.get("color", "#5b6472"),
            "link": web_link(labels.get("homepage.href")), "port": app.get("port"), "kind": kind}


def long_up(status):
    """'Up 12 minutes' or longer"""
    m = re.match(r"Up (?:About an? )?(\d+)? ?(second|minute|hour|day|week|month|year)", status)
    return bool(m) and (m[2] not in ("second", "minute") or m[2] == "minute" and int(m[1] or 1) >= 10)


def crashed(status):
    """Whether one that stopped did so by itself with an error. 0 is a normal end, and the others are what Docker or a person sends."""
    m = re.match(r"Exited \((\d+)\)", status)
    return bool(m) and int(m[1]) not in (0, 2, 130, 137, 143)


def tailscale_there(found=None):
    """The name of a container from before that is the Tailscale of this whole computer, or None. One in a network of its own only serves its neighbours."""
    for c in engine.containers() if found is None else found:
        if c.get("State") == "running" and not (c.get("Labels") or {}).get(engine.LABEL) and (c.get("HostConfig") or {}).get("NetworkMode") == "host" and engine.split_image(c.get("Image", ""))[0].rsplit("/", 1)[-1] == "tailscale":
            return c["Names"][0].lstrip("/")
    return None


def web_port(ports, app, usual=None):
    """[(inside, outside)] -> (port in the browser, whether it is https), or None. usual: where this app has its page inside."""
    ports = [(i, o) for i, o in ports if i not in NOT_WEB]
    if not ports:
        return None
    inside = app and app.get("inside") or usual
    best = min(ports, key=lambda p: (p[0] != inside, USUAL.index(p[0]) if p[0] in USUAL else len(USUAL), p[0]))
    return best[1], best[0] in (443, 8443, 9443)


def doors(about):
    """The ports of a container on this computer: {inside: [(address, or None for all of them, outside)]}. Leaves out what only this computer itself can use."""
    out = {}
    for inside, spots in (about["NetworkSettings"].get("Ports") or {}).items():
        for p in spots or [] if inside.endswith("/tcp") else []:
            at = p.get("HostIp", "")
            if at not in ("127.0.0.1", "::1", "::"):
                out.setdefault(int(inside.split("/")[0]), []).append((None if at in ("", "0.0.0.0") else at, int(p["HostPort"])))
    return out


def find(apps, found=None):
    """Everything that is not OneClickarr's, with what the page shows of it."""
    found = engine.containers() if found is None else found
    by_id, out = {c["Id"]: c for c in found}, []
    for c in found:
        labels = c.get("Labels") or {}
        project = labels.get("com.docker.compose.project", "")
        if labels.get(engine.LABEL) or "oneclickarr.brief" in labels or project == "oneclickarr" or labels.get("com.docker.compose.oneoff") == "True" or not c.get("Names"):
            continue
        name = min((n.lstrip("/") for n in c["Names"]), key=lambda n: n.count("/"))
        if name in engine.THERE:
            continue
        if c.get("State") == "created" and not project:
            continue  # one that was never started is no app somebody uses
        app = same_app(c["Image"], apps)
        mode = (c.get("HostConfig") or {}).get("NetworkMode", "")
        carrier = by_id.get(mode.removeprefix("container:")) if mode.startswith("container:") else c  # an app behind a VPN has its ports there
        ports = sorted({(p["PrivatePort"], p["PublicPort"]) for p in (carrier or c).get("Ports") or [] if p.get("PublicPort") and p.get("Type") == "tcp" and p.get("IP", "") not in ("127.0.0.1", "::1")})
        if carrier is not c:
            ports = [p for p in ports if app and p[0] == apps[app].get("inside")]
        about = called(name, c["Image"], labels, project)
        if not app and about["kind"]:
            ports = []  # a database has no page
        web = web_port(ports, apps.get(app), about["port"])
        if mode == "host" and app and apps[app].get("inside") and apps[app]["inside"] != "same":
            web = apps[app]["inside"], False
        status = c.get("Status", "")
        state = {"running": "problem" if "(unhealthy)" in status else "starting" if "health: starting" in status else "running", "restarting": "problem", "dead": "problem"}.get(c["State"], "stopped")
        out.append({"name": name, "id": c["Id"], "app": app, "image": c["Image"], "state": state, "status": status, "project": project, "web": web and {"port": web[0], "safe": web[1]}, **{k: about[k] for k in ("title", "text", "icon", "color", "link", "kind") if about[k]}, **({"keeps": True} if places.of_immich(c["Image"], labels, found) else {})})  # keeps: never updated from here
    # A database stands with the app that needs it, and is no app of its own
    for o in out:
        if o.get("kind") and o["project"]:
            o["helps"] = next((x["name"] for x in out if x["project"] == o["project"] and not x.get("kind")), None)
    return sorted(out, key=lambda o: (o["project"] == "", o["project"].lower(), o["name"].lower()))


def details(one):
    """What a person may want to know about one of them."""
    about = engine.inspect(one["id"])
    ports = [{"outside": o["HostPort"], "inside": i} for i, all_ in (about["NetworkSettings"].get("Ports") or {}).items() for o in all_ or [] if ":" not in o.get("HostIp", "")]
    return {"folders": [{"outside": m["Source"] if m["Type"] == "bind" else f"Docker volume {m.get('Name', '')[:40]}", "inside": m["Destination"], "read_only": not m.get("RW", True)} for m in about.get("Mounts", []) if m["Type"] in ("bind", "volume")],
            "ports": ports, "boot": about["HostConfig"]["RestartPolicy"]["Name"] in ("always", "unless-stopped"), "started": about["State"].get("StartedAt", ""), "made": about.get("Created", ""),
            "by": (about["Config"].get("Labels") or {}).get("com.docker.compose.project.config_files", "")}


class Stuck(Exception):
    """Told to the person."""


def followers(cid):
    """Containers that use the network of this one."""
    return [c for c in engine.containers() if (c.get("HostConfig") or {}).get("NetworkMode") == f"container:{cid}"]


def newest(one, step, progress, ready=None):
    """Downloads the newest version and starts the container again with it. Says whether there was one.
    ready: asked just before the start, with the old and the new image. With it, the old image stays."""
    about = engine.inspect(one["id"])
    image = about["Config"]["Image"]
    if not engine.call("GET", f"/images/{about['Image']}/json").get("RepoDigests"):
        raise Stuck("This one was built on this computer, so there is nothing to download for it. Update it the way it was made.")
    if places.of_immich(image, about["Config"].get("Labels"), engine.containers()):
        raise Stuck(places.KEEP_OUT)
    if "@" in image or image.startswith("sha256:"):
        raise Stuck("This one is fixed to one exact version on purpose, so it stays as it is.")
    check_places(about)
    step(f"Downloading the newest {one['name']}")
    engine.pull(image, progress)
    if engine.image_id(image) == about["Image"]:
        return False
    if ready and not ready(about, engine.image_id(image)):
        return False
    step(f"Starting the new {one['name']}")
    again(one)
    if not ready:
        engine.command(["rmi", about["Image"]])  # Docker keeps it when something still uses it
    return True


def compose_files(labels):
    """The person's own compose files of a container, when all of them can be read."""
    files = [f for f in labels.get("com.docker.compose.project.config_files", "").split(",") if f.startswith("/")]
    return files if files and all(os.path.isfile("/host" + os.path.realpath(f)) for f in files) else []


def check_places(about):
    """Before anything is stopped: will it find the same folders again? Raises Stuck when not."""
    why, labels = places.away(about), about["Config"].get("Labels") or {}
    files = compose_files(labels)
    if not why and files:
        call, _ = compose_call(labels, files)
        worked, text = engine.command([*call, "config", "--format", "json"], timeout=60)
        try:
            plan = places.planned_places(text, labels["com.docker.compose.service"]) if worked else None
        except (ValueError, KeyError, TypeError, AttributeError):
            plan = None
        if plan is None:
            why = "Its compose file can't be read, so it is not sure that it would find its folders again."
        else:
            image = engine.call("GET", f"/images/{about['Image']}/json").get("Config") or {}
            why = places.moved(about.get("Mounts") or [], plan, image.get("Volumes") or {})
    if why:
        raise Stuck(f"{why} Nothing was changed.")


def again(one):
    """Makes the container again, with the image its name stands for now."""
    about = engine.inspect(one["name"])
    labels = about["Config"].get("Labels") or {}
    files = compose_files(labels)
    if files:
        with_compose(labels, files, followers(about["Id"]))
    elif followers(about["Id"]):
        raise Stuck("Other containers use the internet connection of this one, so updating it here would cut them off. The new version is downloaded. Update it the way it was made.")
    else:
        by_hand(about, one["name"])


def compose_call(labels, files):
    """The start of every call of Docker Compose with the person's own file: (call, project)"""
    project, work = labels["com.docker.compose.project"], labels.get("com.docker.compose.project.working_dir") or os.path.dirname(files[0])
    env = [f for f in labels.get("com.docker.compose.project.environment_file", "").split(",") if f.startswith("/")]
    folders = sorted({work, *map(os.path.dirname, files + env)} - {"/"})
    if not folders:
        raise Stuck("Its compose file is in a place OneClickarr can't use. The new version is downloaded. Update it the way it was made.")
    call = ["run", "--rm", "--network", "none", "-v", "/var/run/docker.sock:/var/run/docker.sock"]
    for folder in folders:
        call += ["-v", f"{folder}:{folder}:ro"]
    call += ["-w", work, "oneclickarr:local", "docker", "compose", "-p", project]
    for f in files:
        call += ["-f", f]
    for f in env:
        call += ["--env-file", f]
    return call, project


def with_compose(labels, files, others):
    """Asks Docker Compose, with the person's own file, so everything stays the way that file says."""
    call, project = compose_call(labels, files)
    services = [labels["com.docker.compose.service"], *(c["Labels"]["com.docker.compose.service"] for c in others if (c.get("Labels") or {}).get("com.docker.compose.project") == project)]
    if len(services) <= len(others):
        raise Stuck("Containers from another place use the internet connection of this one, so updating it here would cut them off. The new version is downloaded. Update it the way it was made.")
    worked, text = engine.command([*call, "up", "-d", "--no-deps", "--no-build", "--pull", "never", *(["--force-recreate"] if others else []), *services], timeout=280)
    if not worked:
        raise Stuck(f"Docker Compose said: {text[-300:]}")


def without_defaults(config, image):
    """What the person set, without what came with the old image: the new image brings its own."""
    out = dict(config)
    for key in ("Cmd", "Entrypoint", "WorkingDir", "User", "Healthcheck", "StopSignal", "Shell"):
        if out.get(key) == image.get(key):
            out.pop(key, None)
    out["Env"] = [e for e in config.get("Env") or [] if e not in (image.get("Env") or [])]
    out["Labels"] = {k: v for k, v in (config.get("Labels") or {}).items() if (image.get("Labels") or {}).get(k) != v}
    for key in ("Volumes", "ExposedPorts"):
        out[key] = {k: v for k, v in (config.get(key) or {}).items() if k not in (image.get(key) or {})}
    return out


def by_hand(about, name):
    """Makes the same container again with the new image. The old one comes back if the new one does not start."""
    host, networks = dict(about["HostConfig"]), about["NetworkSettings"]["Networks"]
    config = without_defaults(about["Config"], engine.call("GET", f"/images/{about['Image']}/json")["Config"] or {})
    if config.get("Hostname") == about["Id"][:12] or host["NetworkMode"].startswith(("container:", "host")):
        config.pop("Hostname", None)
    held = {b.split(":")[1] for b in host.get("Binds") or [] if b.count(":")} | {m["Target"] for m in host.get("Mounts") or []}
    host["Binds"] = (host.get("Binds") or []) + [f"{m['Name']}:{m['Destination']}" for m in about["Mounts"] if m["Type"] == "volume" and m["Destination"] not in held]  # volumes without a name of their own would start empty
    ends = {n: {k: v for k, v in {"Aliases": [a for a in e.get("Aliases") or [] if a != about["Id"][:12]], "IPAMConfig": e.get("IPAMConfig")}.items() if v} for n, e in networks.items()}
    if host["NetworkMode"].startswith(("container:", "host", "none")):
        ends = {}
    old, aside = about["Id"], f"{name}-old-{int(time.time())}"
    engine.call("POST", f"/containers/{old}/rename", {"name": aside})
    new = None
    try:
        engine.command(["stop", old], timeout=100)
        new = engine.call("POST", "/containers/create", {"name": name}, data={**config, "HostConfig": host, "NetworkingConfig": {"EndpointsConfig": ends}})["Id"]
        if about["State"]["Running"]:
            engine.call("POST", f"/containers/{new}/start")
            time.sleep(8)
            now = engine.inspect(new)["State"]
            if not now["Running"] or now.get("Restarting"):
                raise engine.EngineError("the new version stopped right after its start")
    except engine.EngineError as e:
        if new:
            engine.command(["rm", "-f", new])
        engine.call("POST", f"/containers/{old}/rename", {"name": name})
        if about["State"]["Running"]:
            engine.command(["start", old])
        raise Stuck(f"The new version did not start, so the old one is back. Docker said: {e}") from e
    engine.command(["rm", old])
