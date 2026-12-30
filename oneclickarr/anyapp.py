"""Any app, also one that is not in the App store: from its Docker name, a GitHub link, or the setup text of its website.

All of it ends in the same description that the apps in catalog/ have (app.json), so an app added this way gets everything the others
get: updates, copies, Fix it, a guide, a widget. Nothing here starts anything. The texts come from strangers, so: paths of this
computer in them are never used, only the person can hand out a folder, and whatever can reach further than its own walls is
listed in "risks", which the person has to agree to.
"""
import html
import json
import logging
import os
import re
import shlex
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from . import engine, others
from .drives import No
from .outsiders import server_kind

log = logging.getLogger("helper")
MOST = 1 << 20
IMAGE = re.compile(r"[a-z0-9][a-z0-9._-]*(?::\d+)?(?:/[a-z0-9][a-z0-9._-]*)*(?::[\w][\w.-]{0,127})?(?:@sha256:[0-9a-f]{64})?")
FILES = ("docker-compose.yml", "docker-compose.yaml", "compose.yaml", "compose.yml", "docker/docker-compose.yml", "docker/docker-compose.yaml", "docker/compose.yml", "docker/compose.yaml", "deploy/docker-compose.yml", "docker-compose.example.yml",
         "docker-compose.prod.yml", "docker-compose.example.yaml", "docker-compose-example.yml", "docker-compose.sample.yml", "docker-compose.yml.example", "examples/docker-compose.yml", "example/docker-compose.yml")
READMES = ("README.md", "readme.md", "Readme.md", "README.MD", "docs/README.md", "README", "README.rst", "docs/installation.md", "docs/install.md", "docs/docker.md")
SAMPLES = (".env.example", ".env.sample", "example.env", ".env.template", "env.example", "sample.env", ".env.dist", "stack.env")


# ---- Asking the internet ----

def fetch(url, headers=None, most=MOST):
    """A public file. None when it is not there."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "OneClickarr", **(headers or {})}), timeout=20) as got:
            return got.read(most + 1)[:most]
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404, 410, 429):
            return None
        raise No(f"{urllib.parse.urlsplit(url).hostname} answers with an error ({e.code}). Try it again later.") from e
    except (OSError, ValueError) as e:
        raise No(f"{urllib.parse.urlsplit(url).hostname} could not be reached. Is the internet there?") from e


class Keep(urllib.request.HTTPRedirectHandler):
    """The word for a store of images must not travel on to the server that keeps the files."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new and urllib.parse.urlsplit(newurl).netloc != urllib.parse.urlsplit(req.full_url).netloc:
            new.headers.pop("Authorization", None)
        return new


KINDS = "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"


def registry(image):
    """What a store of images knows about one, without downloading it: {"config": …, "size": bytes, "fits": bool}. None when it does not have it."""
    name, tag = engine.split_image(image)
    host, _, path = name.partition("/")
    if not path or "." not in host and ":" not in host and host != "localhost":
        host, path = "registry-1.docker.io", name if "/" in name else f"library/{name}"
    host = {"docker.io": "registry-1.docker.io", "index.docker.io": "registry-1.docker.io"}.get(host, host)
    word, opener = {}, urllib.request.build_opener(Keep)

    def ask(what, tries=2):
        try:
            with opener.open(urllib.request.Request(f"https://{host}/v2/{path}/{what}", headers={"User-Agent": "OneClickarr", "Accept": f"{KINDS}, */*", **word}), timeout=20) as got:
                return json.loads(got.read(4 * MOST))
        except urllib.error.HTTPError as e:
            said = dict(re.findall(r'(\w+)="([^"]*)"', e.headers.get("WWW-Authenticate", "")))
            if e.code == 401 and tries > 1 and said.get("realm", "").startswith("https://"):
                got = fetch(said["realm"] + "?" + urllib.parse.urlencode({k: v for k, v in (("service", said.get("service", "")), ("scope", f"repository:{path}:pull")) if v}))
                if got:
                    got = json.loads(got)
                    word["Authorization"] = f"Bearer {got.get('token') or got.get('access_token')}"
                    return ask(what, 1)
            if e.code in (401, 403, 404):
                return None
            raise No("Docker Hub allows no more questions from this address for now. Try it again in an hour." if e.code == 429 else f"{host} answers with an error ({e.code}). Try it again later.") from e
        except (OSError, ValueError) as e:
            raise No(f"{host} could not be reached. Is the internet there?") from e

    top = ask(f"manifests/{tag}")
    if not top:
        return None
    here = engine.call("GET", "/version") or {}
    if "manifests" in top:
        arch, all_ = here.get("Arch", "amd64"), [m for m in top["manifests"] if (m.get("platform") or {}).get("os") == "linux"]
        fits = [m for m in all_ if m["platform"].get("architecture") == arch]
        if not fits:
            return {"config": {}, "size": 0, "fits": False, "for": sorted({m["platform"].get("architecture", "?") for m in all_} - {"unknown"})}
        top = ask(f"manifests/{fits[0]['digest']}") or {}
    about = ask(f"blobs/{top['config']['digest']}") if top.get("config") else {}
    about = about or {}
    fits = about.get("architecture") in (None, "", here.get("Arch", "amd64"))
    return {"config": about.get("config") or {}, "size": sum(x.get("size", 0) for x in top.get("layers", [])), "fits": fits, "for": [about.get("architecture")]}


# ---- What somebody typed or pasted ----

def is_image(text):
    return bool(IMAGE.fullmatch(text)) and len(text) < 256


def typed(text):
    """Sorts out what it is: ("image", name), ("github", owner, repo, path), ("page", address), ("compose", text), ("run", text) or ("file", app)."""
    text = text.replace("\r\n", "\n").replace("\u00a0", " ").strip()
    text = re.sub(r"\A```\w*\n(.*?)\n?```\Z", r"\1", text, flags=re.S).strip()
    if not text:
        raise No("Paste a Docker name, a GitHub link or the setup text first.")
    if text.startswith("{"):
        try:
            got = json.loads(text)
        except ValueError:
            raise No("This looks like an app file, but a part of it is missing. Copy all of it.") from None
        if isinstance(got, dict) and got.get("oneclickarr") and isinstance(got.get("app"), dict):
            return "file", got["app"]
        text = json.dumps(got)
        if isinstance(got, dict) and "services" in got:
            return "compose", text
        raise No("OneClickarr can't use this text. It wants an app file, a Docker name, a GitHub link or the setup text.")
    if re.search(r"^\s*services\s*:", text, re.M):
        return "compose", text
    run = re.search(r"\bdocker\s+(?:container\s+)?(?:run|create)\b|\bpodman\s+run\b", text)
    if run:
        return "run", text[run.start():]
    if "\n" in text and re.search(r"^\s+image\s*:", text, re.M):
        return "compose", "services:\n" + "\n".join("  " + line for line in text.split("\n"))
    one = text.split("\n")[0].strip().strip("'\"<>")
    pull = re.match(r"(?:\$\s*)?(?:sudo\s+)?docker\s+(?:image\s+)?pull\s+(?:-\S+\s+)*(\S+)$", one)
    if pull:
        one = pull[1]
    if "\n" in text:
        raise No("OneClickarr finds no setup in this text. Copy the part that begins with “services:” or with “docker run”.")
    if re.match(r"(https?://)?(www\.)?(github\.com|hub\.docker\.com|raw\.githubusercontent\.com|gitlab\.com|codeberg\.org)/", one, re.I):
        return link(one if "://" in one else f"https://{one}")
    if "://" in one:
        raise No("OneClickarr can read links from GitHub and Docker Hub. For another website, copy the setup text from it: the part that begins with “services:” or with “docker run”.")
    if is_image(one.lower() if "/" in one else one):
        return "image", one.lower() if one.lower() != one and "@" not in one and ":" not in one else one
    raise No("This is not a Docker name, a GitHub link or a setup text. A Docker name looks like linuxserver/heimdall.")


def link(url):
    at = urllib.parse.urlsplit(url)
    host, path = at.hostname.removeprefix("www."), [urllib.parse.unquote(p) for p in at.path.split("/") if p]
    if any(not re.fullmatch(r"[\w.@+ ~-]+", p) or p in (".", "..") for p in path):
        raise No("This link has signs in it that don't belong there.")
    if host == "hub.docker.com":
        if path[:1] == ["_"] and len(path) > 1:
            return "image", path[1]
        rest = path[1:] if path[:1] in (["r"], ["repository"]) else path
        rest = rest[1:] if rest[:1] == ["docker"] else rest
        if len(rest) >= 2:
            return "image", f"{rest[0]}/{rest[1]}".lower()
    if host == "github.com" and len(path) >= 2:
        owner, repo = path[0], path[1].removesuffix(".git")
        if path[2:4] == ["pkgs", "container"] and len(path) > 4:
            return "image", f"ghcr.io/{owner}/{path[4]}".lower()
        if len(path) > 4 and path[2] in ("blob", "raw"):
            return "github", owner, repo, "/".join(path[3:])
        return "github", owner, repo, "HEAD" + ("/" + "/".join(path[4:]) + "/" if len(path) > 4 and path[2] == "tree" else "")
    if host == "raw.githubusercontent.com" and len(path) > 3:
        return "github", path[0], path[1], "/".join(path[2:])
    if host in ("gitlab.com", "codeberg.org") and re.search(r"\.ya?ml$", at.path):
        return "page", url.replace("/blob/", "/raw/").replace("/src/branch/", "/raw/branch/")
    raise No("OneClickarr can't read this page. Copy the setup text from it: the part that begins with “services:” or with “docker run”.")


def blocks(text):
    """The setup texts in a readme: first those for Docker Compose, then commands."""
    found = [b for _, b in re.findall(r"^[ \t]*(```+|~~~+)[^\n]*\n(.*?)^[ \t]*\1", text, re.M | re.S)]
    compose = [b for b in found if re.search(r"^\s*services\s*:", b, re.M) and re.search(r"^\s*(- )?image\s*:", b, re.M)]
    run = [b[re.search(r"docker\s+run\b", b).start():] for b in found if re.search(r"docker\s+run\b", b)]
    return [("compose", _less(b)) for b in compose] + [("run", b) for b in run]


def _less(text):
    """Takes away the space in front of every line, for a block inside of a list."""
    lines = text.expandtabs(4).split("\n")
    front = min((len(x) - len(x.lstrip()) for x in lines if x.strip()), default=0)
    return "\n".join(x[front:] for x in lines)


def from_github(owner, repo, path):
    """Reads a project: (kind, text, a function that gets its other files). Looks for its Docker Compose file, then in its readme."""
    branch, _, at = path.partition("/")
    raw = lambda file: fetch(f"https://raw.githubusercontent.com/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}/{urllib.parse.quote(branch)}/{urllib.parse.quote(file)}")  # noqa: E731
    text = lambda file: (raw(file) or b"").decode("utf-8", errors="replace")  # noqa: E731
    if at and not at.endswith("/"):
        got = text(at)
        if not got:
            raise No("There is no such file on GitHub, or it is not public.")
        spot = at.rpartition("/")[0]
        near = lambda file: raw(f"{spot}/{file}" if spot else file)  # noqa: E731
        if re.search(r"\.(md|rst|txt)$", at, re.I):
            some = blocks(got)
            if not some:
                raise No("This page has no setup for Docker in it.")
            return [(*b, near) for b in some]
        return [(*typed(got), near)]
    out = []
    for file in FILES:
        got = text(at + file)
        if got and re.search(r"^\s*services\s*:", got, re.M):
            spot = (at + file).rpartition("/")[0]
            out.append(("compose", got, lambda f, spot=spot: raw(f"{spot}/{f}" if spot else f)))
            if re.search(r"^\s*image\s*:", got, re.M):
                break
    seen = False
    if not any(re.search(r"^\s*image\s*:", t, re.M) for _, t, _ in out):
        for file in READMES:
            got = text(at + file)
            if got:
                seen = True
                out += [(*b, lambda f: raw(at + f)) for b in blocks(got)]
                break
    ready = [("image", f"ghcr.io/{owner}/{repo}".lower(), None)] + ([("image", f"{owner}/{repo}".lower(), None)] if not out else [])
    if not out and not seen and not fetch(f"https://github.com/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}"):
        raise No("GitHub has no public project with this address.")
    return out + ready


# ---- Reading a setup ----

LETTER = {"-e": "environment", "--env": "environment", "-p": "ports", "--publish": "ports", "-v": "volumes", "--volume": "volumes", "--name": "container_name", "-u": "user", "--user": "user", "--device": "devices", "--cap-add": "cap_add",
          "--cap-drop": "cap_drop", "--security-opt": "security_opt", "--shm-size": "shm_size", "--tmpfs": "tmpfs", "--entrypoint": "entrypoint", "-w": "working_dir", "--workdir": "working_dir", "--add-host": "extra_hosts", "--network": "network_mode", "--net": "network_mode",
          "--mount": "mount", "--hostname": "hostname", "-h": "hostname", "--pid": "pid", "--sysctl": "sysctls", "--gpus": "gpus", "--link": None, "--expose": "expose", "--env-file": None, "--restart": None, "-l": None, "--label": None, "-m": None, "--memory": None,
          "--cpus": None, "--log-driver": None, "--log-opt": None, "--ulimit": None, "--dns": None, "--ip": None, "--platform": None, "--pull": None, "--stop-timeout": None, "--health-cmd": None, "--health-interval": None, "--memory-swap": None, "--group-add": "group_add",
          "--runtime": None, "--network-alias": None, "--mac-address": None, "--cpuset-cpus": None, "--device-cgroup-rule": None, "--volumes-from": None, "--ipc": None, "--userns": None, "--stop-signal": None, "--health-retries": None, "--health-timeout": None, "--cidfile": None}
MANY = ("environment", "ports", "volumes", "devices", "cap_add", "cap_drop", "security_opt", "tmpfs", "extra_hosts", "sysctls", "expose", "group_add")


def from_run(text):
    """'docker run …' as one service of a Docker Compose file."""
    line = re.sub(r"`#[^`\n]*`", " ", text)  # LinuxServer writes notes like this
    line = re.sub(r"[\\^`][ \t]*\n", " ", line)
    line = re.split(r"\n\s*\n|\n(?=\s*(?:#|docker|sudo|\$|curl|then|Then)\b)", line.strip())[0].replace("\n", " ")
    try:
        words = shlex.split(line)
    except ValueError:
        raise No("A quotation mark is missing in this command. Copy all of it.") from None
    for stop in ("&&", ";", "|", "||", ">"):
        words = words[:words.index(stop)] if stop in words else words
    words = words[next(i for i, w in enumerate(words) if w in ("run", "create")) + 1:]
    out, i = {}, 0

    def take(key, value):
        to = LETTER[key]
        if to == "mount":
            m = dict(x.partition("=")[::2] for x in value.split(","))
            to, value = "volumes", f"{m.get('source') or m.get('src') or 'data'}:{m.get('target') or m.get('dst') or m.get('destination')}" + (":ro" if "readonly" in m or "ro" in m else "")
        if to in MANY:
            out.setdefault(to, []).append(value)
        elif to:
            out[to] = value
    while i < len(words):
        w = words[i]
        i += 1
        if not w.startswith("-"):
            out["image"] = w
            break
        key, eq, value = w.partition("=")
        if key in LETTER and key.startswith("--"):
            if not eq:
                value, i = words[i] if i < len(words) else "", i + 1
            take(key, value)
        elif w == "--privileged" or w.startswith("--privileged="):
            out["privileged"] = not w.endswith("=false")
        elif w == "--init":
            out["init"] = True
        elif w.startswith("--"):
            pass  # a switch, such as --rm or --detach
        else:  # short ones, also written together: -dp 80:80, -p80:80, -it
            letters = w[1:]
            for n, x in enumerate(letters):
                if f"-{x}" in LETTER:
                    value = letters[n + 1:].removeprefix("=")
                    if not value:
                        value, i = words[i] if i < len(words) else "", i + 1
                    take(f"-{x}", value)
                    break
    if not out.get("image"):
        raise No("This command does not say which app to start. Copy all of it, also its last line.")
    if words[i:]:
        out["command"] = words[i:]
    out["volumes"] = [v for v in out.get("volumes", [])]
    name = re.sub(r"[^a-z0-9_-]", "-", (out.pop("container_name", "") or others.plain_image(out["image"]).rsplit("/", 1)[-1]).lower()).strip("-_") or "app"
    if out.get("network_mode") and out["network_mode"] != "host":
        out.pop("network_mode")
    gpus = out.pop("gpus", None)
    return {"services": {name: {**out, **({"gpus": "all"} if gpus else {})}}}


SECRET = re.compile(r"(PASS(WORD|WD|PHRASE)?|SECRET|TOKEN|SALT|PEPPER|(^|_)KEY|_KEY(_BASE)?)(_?\d)?$", re.I)
NOT_SECRET = re.compile(r"(API_?KEY|LICENSE|PUBLIC|ACCESS_KEY|TMDB|OPENAI|_FILE$|CLIENT_|STRIPE|SMTP|MAIL|OIDC|OAUTH|DISCORD|TELEGRAM|WEBHOOK|S3_|AWS|CF_|CLOUDFLARE|TS_AUTH|AUTHKEY|CLAIM)", re.I)
STORE = re.compile(r"(DB|DATABASE|POSTGRES|PG|MYSQL|MARIADB|MONGO|REDIS|VALKEY|RABBIT|MQTT|MINIO|ELASTIC|MEILI|TYPESENSE|SQL|CLICKHOUSE|INFLUX)", re.I)
BLANK = re.compile(r"(?i)^(|<.*>|\[.*\]|x{3,}|\*{3,}|\.{3}|change[-_ ]?(me|this|it).*|.*(your|my)[-_ ].*|(your|my)(secure|strong|secret|password).*|replace.*|.*change[-_ ]?me.*|todo|example|.*(generate|openssl|random).*|secret|password|supersecret.*|mysecret.*|somesecret.*|password123)$")
MADE = "ocrsecret"  # stands for a password while a setup is read


def filled(text, samples, path=False):
    """Answers the ${QUESTIONS} in a setup: from the sample file that came with it, or with something that fits. Returns ({name: value}, [names nobody can answer])."""
    known, out, open_ = {}, {}, []
    for line in samples.splitlines():
        m = re.match(r"\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*)$", line)
        if m:
            v = m[2].strip()
            known[m[1]] = v[1:-1] if len(v) > 1 and v[0] == v[-1] and v[0] in "\"'" else re.sub(r"\s+#.*$", "", v)
    names = {}
    for m in re.finditer(r"(?<!\$)\$(?:\{([A-Za-z_]\w*)(?:(:?[-?+])([^}]*))?\}|([A-Za-z_]\w*))", text):
        name = m[1] or m[4]
        names[name] = names.get(name) or (m[2] or "").endswith("-") and m[3]
    for name in {**names, **known}:
        given, own = known.get(name), names.get(name)
        value = given if given not in (None, "") else own or ""
        if SECRET.search(name) and not NOT_SECRET.search(name) and (BLANK.match(value) or name in known):
            value = f"{MADE}{len(out)}x"
        elif re.fullmatch(r"TZ|TIME_?ZONE", name):
            value = "ocrzone"
        elif re.fullmatch(r"PUID|UID|USER_ID|USERID", name):
            value = "1000"
        elif re.fullmatch(r"PGID|GID|GROUP_ID|GROUPID", name):
            value = "1000"
        elif not value and name in names:
            if re.search(r"DIR|PATH|FOLDER|LOCATION|VOLUME|ROOT|CONFIG|DATA|STORAGE|LIBRARY", name):
                value = f"./{name.lower()}"
            elif re.search(r"VERSION|TAG", name):
                value = "latest"
            elif re.search(r"PORT", name):
                value = str(8080 + len(out))
            elif not re.search(r"PROXY|OPTIONAL|EXTRA", name):
                open_.append(name)
        out[name] = value
    return out, open_


def parse(text, get=None):
    """Lets Docker Compose itself read a setup, so that it is understood exactly like Docker would. Returns (services, open questions, the files next to it)."""
    if len(text) > 200_000:
        raise No("This text is too long for a setup.")
    if re.search(r"(^|[\s{,\"'])(include|extends|label_file)[\"']?\s*:", re.sub(r"(^|\s)#.*$", "", text, flags=re.M)):
        raise No("This setup is spread over several files, and OneClickarr can only read one. Look on the website for a setup in one piece.")
    samples, extra = "", {}
    for file in SAMPLES if get else ():
        got = get(file)
        if got:
            samples = got.decode("utf-8", errors="replace")
            break
    for file in set(re.findall(r"env_file\s*:\s*[\"']?([\w./-]+)", text) + re.findall(r"^\s*-\s*(?:path:\s*)?[\"']?([\w./-]*\.env)\b", text, re.M)):
        extra[file] = samples
    values, open_ = filled(text, samples)
    with tempfile.TemporaryDirectory(prefix="oneclickarr-") as at:
        def put(name, what):
            path = os.path.normpath(os.path.join(at, name))
            if not path.startswith(at + "/"):
                raise No("This setup wants files from outside of its own folder. OneClickarr does not do that.")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(what)
        put("compose.yaml", text.expandtabs(2))
        lines = "".join(f"{k}='{v}'\n" for k, v in values.items() if "'" not in v and "\n" not in v)
        put("answers.env", lines)
        for name in extra:
            put(name, lines)
        for where, _, names in os.walk(at):  # it is read by somebody without any rights, because a setup from a stranger can ask for files
            for one in [where, *(os.path.join(where, n) for n in names)]:
                if os.geteuid() == 0:
                    os.chown(one, 65534, 65534)
        run = ["docker", "compose", "-f", "compose.yaml", "--env-file", "answers.env", "--project-name", "any", "--profile", "*", "config", "--format", "json", "--no-path-resolution", "--no-consistency", "--no-env-resolution"]
        try:
            done = subprocess.run(run, cwd=at, capture_output=True, text=True, timeout=40, env={"PATH": os.environ["PATH"], "HOME": at}, **({"user": 65534, "group": 65534, "extra_groups": []} if os.geteuid() == 0 else {}))
        except subprocess.TimeoutExpired:
            raise No("Reading this setup took too long.") from None
    if done.returncode:
        why = next((x for x in reversed(done.stderr.strip().splitlines()) if "level=warning" not in x), "").replace(at, "").strip()
        raise No(f"There is a mistake in this setup: {why[:220] or 'Docker can not read it'}. Copy all of it, with the empty space in front of the lines.")
    services = json.loads(done.stdout)["services"]
    if samples:
        given = {m[1]: values.get(m[1], "") for m in re.finditer(r"^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=", samples, re.M)}
        for s in services.values():
            if s.pop("env_file", None):
                s["environment"] = {**given, **(s.get("environment") or {})}
    return services, open_, samples


# ---- From a setup to an app ----

FOLDERS = [("movies", r"movies?|films?|kino"), ("tv", r"tv([-_ ]?shows?)?|shows?|series"), ("anime", r"animes?"), ("music", r"music|songs|albums"), ("audiobooks", r"audio[-_ ]?books?"), ("podcasts", r"podcasts?"), ("books", r"(e[-_]?)?books?|calibre|epubs?"),
           ("comics", r"comics?|manga|mangas"), ("games", r"games?|roms?|romm"), ("photos", r"photos?|pictures?|originals"), ("downloads", r"downloads?|torrents?|completed?|nzb"), ("media", r"media|videos?|video|library")]
HOST = {"/proc", "/sys", "/", "/etc/os-release", "/etc/passwd", "/etc/group", "/var/log", "/run/udev", "/etc/hostname", "/etc/lsb-release", "/run/dbus/system_bus_socket", "/var/run/dbus/system_bus_socket", "/var/lib/docker", "/var/lib/docker/containers", "/dev/disk", "/lib/modules"}
CAN = {"SYS_ADMIN", "SYS_MODULE", "SYS_RAWIO", "SYS_PTRACE", "DAC_READ_SEARCH", "ALL", "SYS_BOOT", "BPF", "PERFMON"}
SKIP = ("/etc/localtime", "/etc/timezone", "/usr/share/zoneinfo")
KEEP = ("command", "entrypoint", "working_dir", "hostname", "shm_size", "stop_grace_period", "cap_add", "cap_drop", "security_opt", "init", "healthcheck", "tmpfs", "sysctls", "ulimits", "tty", "stdin_open", "read_only")


def guess(*paths):
    """What a folder holds, by its name inside the app or in the setup. None: the app's own things."""
    inside = [p for p in paths[0].lower().split("/") if p]
    if len(inside) > 3:  # deep inside of the app: its own, whatever it is called
        return None
    for path in paths:
        if not path or not path.startswith("/"):
            continue
        last = [p for p in path.lower().split("/") if p]
        for kind, names in FOLDERS:
            if last and re.fullmatch(names, last[-1]) and (kind != "media" or len(inside) < 3 and len(last) < 4 and inside[0] not in ("app", "config", "usr", "var", "opt")):
                return kind
    return None


def slug(name, taken):
    out = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:28].strip("-") or "app"
    out = out if out[0].isalpha() else f"app-{out}"
    n, first = 1, out
    while out in taken:
        n += 1
        out = f"{first}-{n}"
    return out


def quote(text):
    """A text with {words} in it that must stay as they are: catalog.fill puts values in places written like that."""
    return re.sub(r"\{(?=[a-z0-9_.]+\})", "{lb}", str(text))


def doors_of(s):
    """The ports of a part: [{"target", "published", "protocol"}], also from the short way of writing them (127.0.0.1:8080:80/tcp, 9000-9002:9000-9002)."""
    out = []
    for p in s.get("ports") or []:
        if isinstance(p, dict):
            out.append(p)
            continue
        text, _, kind = str(p).partition("/")
        bits = re.sub(r"^\[.*\]:", "", text).split(":")
        ends = lambda x: [int(n) for n in x.split("-") if n.isdigit()]  # noqa: E731
        inside, outside = ends(bits[-1]), ends(bits[-2]) if len(bits) > 1 else []
        if inside:
            out += [{"target": n, "published": outside[0] + n - inside[0] if outside else n, "protocol": kind or "tcp"} for n in range(inside[0], min(inside[-1], inside[0] + 20) + 1)]
    return out


def main_of(services, facts, hint=""):
    """Which part has the page. The others belong to it."""
    def score(item):
        name, s = item
        path, helper = others.plain_image(s["image"]), others.known()[1]
        short = path.rsplit("/", 1)[-1]
        ports = [p for p in doors_of(s) if int(p.get("target") or 0) not in others.NOT_WEB]
        side = bool(server_kind(s["image"]) or helper.get(short)) or short in ("nginx", "caddy", "traefik", "adminer", "phpmyadmin", "pgadmin4", "watchtower", "alpine", "busybox")
        return (side, not ports and s.get("network_mode") != "host", not (hint and hint in (name.lower(), short)), bool(s.get("profiles")), bool(re.search(r"work|db|redis|cron|migrat|init|proxy|cache|queue", name)), list(services).index(name))
    return min(services.items(), key=score)[0]


def describe(services, facts, taken, hint="", open_=(), link_="", files=None):
    """Turns services, as Docker Compose reads them, into the description of an app. facts(image): what its image says. files(name): a file that comes with the setup.

    Returns (app, draft): draft holds what the person can still choose."""
    ready = {n: s for n, s in services.items() if s.get("image")}
    built = [n for n, s in services.items() if s.get("build")]
    if not ready:
        raise No("This project only has a building plan, and nobody offers the finished app. OneClickarr can't build apps." if built else "This setup has no app in it.")
    main = main_of(ready, facts, hint)
    if built and main in built and not facts(ready[main]["image"]):
        raise No("This project only has a building plan, and nobody offers the finished app. OneClickarr can't build apps.")
    chosen, known, risks, notes, folders, options, words, extra = ready[main], {}, [], [], [], [], {}, []
    for n, s in ready.items():
        known[n] = facts(s["image"])
        if known[n] is None:
            raise No(f"There is no {engine.split_image(s['image'])[0]} to download, or it is not public. Check the name for typing mistakes.")
        if not known[n].get("fits", True):
            raise No(f"{engine.split_image(s['image'])[0]} does not run on the processor of this computer. It is only made for {', '.join(x for x in known[n].get('for', []) if x) or 'another kind'}.")
    image = chosen["image"]
    labels = {**(known[main]["config"].get("Labels") or {}), **{k: str(v) for k, v in (chosen.get("labels") or {}).items()}}
    says = others.called(chosen.get("container_name") or main, image, labels, None)
    path = others.plain_image(image)
    title = " ".join(str(labels.get("org.opencontainers.image.title") or "").split())
    if others.known()[0].get(path) or others.known()[0].get(path.rsplit("/", 1)[-1]) or labels.get("homepage.name"):
        name = says["title"]
    else:
        short = hint if hint and hint not in others.PLAIN else path.rsplit("/", 1)[-1]
        short = short if short not in others.PLAIN else path.split("/")[0]
        name = title if 1 < len(title) < 32 and (title != title.lower() or "." in title) and "/" not in title and title.lower() not in others.PLAIN and short.replace("-", "").lower()[:4] in title.replace("-", "").replace(" ", "").lower() else spoken(short)
    text = says["text"] or " ".join(str(labels.get("org.opencontainers.image.description") or "").split())[:140]
    site = others.web_link(labels.get("org.opencontainers.image.url")) or others.web_link(labels.get("org.opencontainers.image.source")) or link_
    app_id = slug(name, taken)
    parts = {main: app_id}
    for n in ready:
        if n != main:
            parts[n] = slug(re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-") or "part", {*parts.values(), "lock"})

    # Passwords: one that several parts share has to become the same new one in all of them
    env_of = {n: {k: "" if v is None else str(v) for k, v in (s.get("environment") if isinstance(s.get("environment"), dict) else dict(str(x).partition("=")[::2] for x in s.get("environment") or [])).items()} for n, s in ready.items()}
    plain = {v for env in env_of.values() for k, v in env.items() if not SECRET.search(k)}
    made, admin = {}, False

    def secret(value):
        if value not in made:
            made[value] = f"s{len(made) + 1}"
        return "{secret." + made[value] + "}"

    for n, env in env_of.items():
        for k, v in env.items():
            if SECRET.search(k) and not NOT_SECRET.search(k) and v and not k.upper().endswith("_FILE"):
                shared = sum(v in e.values() for e in env_of.values()) > 1
                if MADE in v or BLANK.match(v) or shared or STORE.search(k):
                    if n == main and not shared and not STORE.search(k) and re.search(r"(ADMIN|ROOT|INITIAL|DEFAULT|USER|LOGIN|WEB|UI|^|AUTH)_?PASS(WORD|WD)?$", k, re.I) and re.search(r"PASS", k, re.I):
                        words[k], admin = "{login.password}", True
                        stem = re.sub(r"_?PASS(WORD|WD)?$", "", k, flags=re.I)
                        for other in env:
                            if other != k and other.upper().startswith(stem.upper()) and re.search(r"(USER(NAME)?|LOGIN|(^|_)NAME)$", other, re.I):
                                words[other] = "{login.user}"
                            elif other.upper().startswith(stem.upper()) and re.search(r"E?MAIL$", other, re.I):
                                words[other] = "{login.email}"
                    else:
                        secret(v)
                elif not v:
                    secret(v)

    def safe(value, own=False):
        """A text of the setup with the new passwords in it."""
        value = quote(value)
        for old, key in made.items():
            new = "{secret." + key + "}"
            if value == quote(old) and own:
                return new
            if MADE in old or old not in plain and len(old) > 3:
                value = value.replace(quote(old), new)
            else:
                value = re.sub(rf"(?<=:){re.escape(quote(old))}(?=@)", lambda _, new=new: new, value)
        return re.sub(MADE + r"\d+x", lambda m: secret(m[0]), value).replace("ocrzone", "{timezone}")

    specs, stays = {}, []
    for n, s in ready.items():
        own, about = parts[n], known[n]["config"]
        spec = {"image": s["image"] if "@" in s["image"] or ":" in s["image"].rsplit("/", 1)[-1] else f"{s['image']}:latest"}
        env = {}
        for k, v in env_of[n].items():
            if k == "TZ":
                continue
            if k in ("PUID", "UID", "USER_ID", "USERID", "PGID", "GID", "GROUP_ID", "GROUPID") and (v == "1000" or not v):
                env[k] = "{uid}" if "U" in k.replace("GROUP", "") else "{gid}"
            elif n == main and k in words:
                env[k] = words[k]
            else:
                hide = SECRET.search(k) and not k.upper().endswith("_FILE")
                env[k] = safe(v, own=bool(hide))
                home = n == main and re.fullmatch(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[?::1\]?|[\w.-]*example\.\w+|[\w.-]*(?:your|my)[\w.-]*|<[^>]*>)(?::(?:\d+|<[^>]*>))?(/[^\s]*)?", v, re.I)
                if home and re.search(r"(URL|URI|HOST|DOMAIN|DOMAIN_?NAME|FQDN|ORIGINS?|ADDRESS|SITE|ENDPOINT|BASE|HREF)$", k, re.I) and not STORE.search(k):  # its own address, which it wants to know
                    env[k] = "http://{host}:{port}" + quote(home[1] or "")
                elif n == main and re.fullmatch(r"ALLOWED_HOSTS?|TRUSTED_(HOSTS?|DOMAINS?)", k, re.I) and re.fullmatch(r"|localhost(:\d+)?|[\w.-]*(example|your|domain)[\w.-]*(:\d+)?", v, re.I):
                    env[k] = "{host}:{port}"
                if n == main and "{" not in env[k].replace("{lb}", ""):
                    key = re.sub(r"[^a-z0-9_]", "_", k.lower())
                    if key not in {o["key"] for o in options} and len(v) <= 300 and "\n" not in v and len(options) < 60:
                        blank = bool(v) and bool(BLANK.match(v))
                        options.append({"key": key, "type": "password" if hide else "text", "label": k, "default": "" if blank or hide and not v else v, "pattern": ".{0,300}", "advanced": True, **({"hint": f"The setup says: {v[:80]}"} if blank and v else {})})
                        env[k] = "{option." + key + "}"
        if env:
            spec["env"] = env
        user = str(s.get("user") or "")
        if user:
            spec["user"] = "{uid}:{gid}" if re.fullmatch(r"1000(:1000)?|ocr.*", user) else quote(user)
            if re.fullmatch(r"(0|root)(:.*)?", user) and n == main:
                spec["user"] = quote(user)
        for key in KEEP:
            if s.get(key) not in (None, "", [], {}):
                spec[key] = _map(s[key], safe)
        if isinstance(spec.get("command"), str):
            spec["command"] = shlex.split(spec["command"])
        if isinstance(spec.get("entrypoint"), str):
            spec["entrypoint"] = shlex.split(spec["entrypoint"])
        if s.get("shm_size"):
            spec["shm_size"] = str(s["shm_size"])
        # What reaches further than the walls around an app
        bad = {c.removeprefix("CAP_") for c in map(str.upper, s.get("cap_add") or [])} & CAN
        if s.get("privileged"):
            spec["privileged"] = True
            risks.append(["privileged", "It may do everything on this computer, like you with the password of the administrator."])
        elif bad or any("unconfined" in str(x) or "disable" in str(x) for x in s.get("security_opt") or []):
            risks.append(["deep", "It may do things that only the system itself usually does."])
        if s.get("pid") == "host":
            spec["pid"] = "host"
            risks.append(["deep", "It sees every program that runs on this computer."])
        if s.get("network_mode") == "host":
            spec["host_network"] = True
            risks.append(["network", "It is in your home network directly, without the wall that other apps have around them."])
        devices = []
        for d in s.get("devices") or []:
            d = d if isinstance(d, str) else ":".join(x for x in (d.get("source"), d.get("target"), d.get("permissions")) if x)
            if d.startswith("/dev/dri"):
                spec["graphics"] = True
            elif d.startswith("/dev/"):
                devices.append(d)
        if s.get("gpus") or ((s.get("deploy") or {}).get("resources") or {}).get("reservations", {}).get("devices"):
            notes.append("The setup asks for an NVIDIA graphics card. OneClickarr leaves that out, so it uses the processor.")
        if devices:
            spec["devices"] = devices
            risks.append(["device", f"It uses a device of this computer: {', '.join(d.split(':')[0] for d in devices[:4])}. Without it, it does not start."])
        # Folders
        volumes, seen, subs = [], set(), set()
        given = [v if isinstance(v, dict) else _short(v) for v in s.get("volumes") or []]
        for target in about.get("Volumes") or {}:  # what the image wants to keep, also when the setup forgot it
            if not any(v.get("target", "").rstrip("/") == target.rstrip("/") or target.startswith(v.get("target", "/").rstrip("/") + "/") for v in given):
                given.append({"type": "volume", "target": target})
        for v in given:
            target, source = str(v.get("target") or "").rstrip("/") or "/", str(v.get("source") or "")
            if target in seen or v.get("type") == "tmpfs":
                continue
            seen.add(target)
            if source.startswith(SKIP) or target.startswith(SKIP):
                continue
            how = ":ro" if v.get("read_only") else ""
            if ":" in target or not target.startswith("/"):
                raise No("One of the folders in this setup has a name that Docker does not take.")
            if "docker.sock" in source or "docker.sock" in target or "podman.sock" in source:
                volumes.append(f"/var/run/docker.sock:{quote(target)}{how}")
                risks.append(["docker", "It can control Docker, and with it every app and the whole computer."])
                continue
            if source.rstrip("/") in HOST or source == "/" or source.startswith(("/proc/", "/sys/", "/run/udev")):
                volumes.append(f"{source}:{quote(target)}:ro")
                risks.append(["look", "It may look at the files and programs of this computer. It can't change them."])
                continue
            if source.startswith("/dev/") and not source.startswith("/dev/shm"):
                volumes.append(f"{source}:{quote(target)}{how}")
                risks.append(["device", f"It uses {source} of this computer."])
                continue
            sub = _sub(target, source, subs, own if n != main else "")
            name_ = target.rsplit("/", 1)[-1]
            if re.search(r"\.(ya?ml|json|toml|conf|cfg|ini|env|txt|xml|js|cnf|sql|sh|crt|key|pem|properties)$", name_, re.I) and v.get("type") != "volume" and re.search(r"\.\w+$", source):
                got = files(source.removeprefix("./")) if files and not source.startswith(("/", "~", "..")) else None
                stays.append({"path": sub, "text": (got or b"").decode("utf-8", errors="replace")[:200_000]})
                if not got:
                    notes.append(f"It wants a file called {name_}, and the setup does not say what is in it. OneClickarr makes an empty one, which you can fill in at config/{app_id}/{sub}.")
                volumes.append("{config}/" + quote(sub) + f":{quote(target)}{how}")
                continue
            kind = None if server_kind(s["image"]) or n != main and v.get("type") == "volume" else guess(target, "" if v.get("type") == "volume" else source)
            if kind or n == main and v.get("type") == "bind" and target not in ("/config", "/data", "/app/data", "/etc", "/var/lib") and not re.search(r"config|conf|data|cache|log|db|database|settings|tmp|temp", target.rsplit("/", 1)[-1], re.I):
                folders.append({"part": own, "target": target, "kind": kind or "own", "sub": sub, "ro": bool(how)})
                volumes.append(f"@{len(folders) - 1}")
                continue
            volumes.append("{config}/" + quote(sub) + f":{quote(target)}{how}")
        if volumes:
            spec["volumes"] = volumes
        wants = s.get("depends_on") or {}
        wants = [parts[x] for x in (wants if isinstance(wants, list) else list(wants)) if x in parts]
        if wants:
            spec["depends_on"] = wants
        spec["called"] = sorted({n, *([s["container_name"]] if s.get("container_name") else [])})  # how the other parts look for it
        specs[own] = spec
        # Doors
        for p in doors_of(s):
            if p.get("target"):
                out = str(p.get("published") or p["target"]).split("-")[0]
                extra.append({"part": own, "inside": int(p["target"]), "port": int(out) if out.isdigit() else int(p["target"]), "kind": p.get("protocol") or "tcp"})
    offered = [int(x.split("/")[0]) for x in known[main]["config"].get("ExposedPorts") or {} if x.split("/")[0].isdigit() and not x.endswith("/udp")]
    offered += [int(str(x).split("/")[0]) for x in chosen.get("expose") or [] if str(x).split("/")[0].isdigit()]
    told = [(p["inside"], p["port"]) for p in extra if p["part"] == app_id and p["kind"] == "tcp"]
    door = others.web_port(told, None, says["port"])
    inside = next((i for i, o in told if door and o == door[0]), None)
    if not inside:
        door = others.web_port([(p, p) for p in offered], None, says["port"])
        inside = door[0] if door else says["port"]
    outside = next((p["port"] for p in extra if p["part"] == app_id and p["inside"] == inside and p["kind"] == "tcp"), inside)
    more = [p for p in extra if not (p["part"] == app_id and p["inside"] == inside and p["kind"] == "tcp") and p["part"] == app_id]
    app = {"name": name, "tagline": text[:60].rstrip(" .") if text and len(text) < 61 else "Added by you", "about": text or f"You added {name} yourself.", "icon": says["icon"] if says["icon"] != "box" else "package", "color": says["color"] if says["color"] != "#5b6472" else color(app_id),
           "port": max(1024, outside if outside and outside >= 1024 else 8000 + (inside or 0) % 1000) if inside else 8090, "inside": inside or 80, "download": room(sum(k["size"] for k in known.values())), "website": site or f"https://hub.docker.com/{'_/' + path if '/' not in path else 'r/' + path}",
           "signin": "login" if admin else "own", "answers": "/", "mine": True, "does": [], "options": options, "secrets": list(made.values()), "services": specs}
    if known[main].get("size") == 0:
        app["download"] = "here already"
    if chosen.get("network_mode") == "host" and inside:
        app["port"] = inside
    doors = [{"port": p["port"] if p["port"] > 0 else p["inside"], "inside": p["inside"], "kind": p["kind"]} for p in more]
    if doors:
        app["extra_ports"] = doors[:12]
    if stays:
        app["files"] = stays
    if not inside:
        app["unsure"] = True
        notes.append("The setup does not say where its page is. OneClickarr looks for it once it runs.")
    if door and door[1]:
        app["https"] = True
    if not any(v for s in specs.values() for v in s.get("volumes", [])):
        notes.append("It does not say where it keeps its settings. If it has any, they are gone after an update. Type the folder under More settings if you know it.")
    for q in open_:
        key = q.lower()
        one = next((o for o in options if o["key"] == key), None)
        if one:
            one.pop("advanced", None)
    seen, unique = set(), []
    for key, why in risks:
        if (key, why) not in seen:
            seen.add((key, why))
            unique.append({"key": key, "text": why})
    return app_id, app, {"folders": folders, "risks": unique, "notes": list(dict.fromkeys(notes)), "app_store": others.same_app(image, engine_apps()) if engine_apps() else None}


store = {}


def engine_apps():
    """The apps of the App store, to say so when something is in there already. Filled by the helper."""
    return store


def _map(value, fn):
    if isinstance(value, dict):
        return {k: _map(v, fn) for k, v in value.items()}
    if isinstance(value, list):
        return [_map(v, fn) for v in value]
    return fn(value) if isinstance(value, str) else value


def _short(text):
    """'data:/config:ro'"""
    bits = str(text).split(":")
    if len(bits) == 1:
        return {"type": "volume", "target": bits[0]}
    return {"type": "bind" if bits[0].startswith((".", "/", "~", "$")) else "volume", "source": bits[0], "target": bits[1], "read_only": "ro" in (bits[2].split(",") if len(bits) > 2 else [])}


def _sub(target, source, taken, part):
    """A folder of its own for each thing the app keeps."""
    last = [p for p in target.split("/") if p]
    out = re.sub(r"[^A-Za-z0-9._-]", "-", last[-1] if last else "data").strip(".") or "data"
    out = f"{part}-{out}" if part else out
    if out in taken and len(last) > 1:
        out = f"{part + '-' if part else ''}{last[-2]}-{last[-1]}"
    n, first = 1, out
    while out in taken:
        n += 1
        out = f"{first}-{n}"
    taken.add(out)
    return out


def spoken(short):
    words = [w for w in re.split(r"[-_. ]+", short) if w and w.lower() not in ("docker", "server", "ce", "app")] or [short]
    return " ".join(w if any(c.isupper() for c in w) else w[:1].upper() + w[1:] for w in words)[:40]


def color(name):
    """The same one for the same app every time."""
    return ("#1d6fd1", "#7c4dbe", "#c2410c", "#0f766e", "#b8325e", "#3a7d2c", "#8a6d1c", "#46518c")[sum(name.encode()) % 8]


def room(size):
    return f"about {size / 1e9:.1f} GB" if size >= 1e9 else f"about {max(1, round(size / 1e7)) * 10} MB"


def placed(app, folders, answers):
    """Puts the folders in that the person chose. answers: {number: kind of thing, "own", or a folder of this computer or a drive}"""
    out = json.loads(json.dumps(app))
    for part in out["services"].values():
        lines = []
        for v in part.get("volumes", []):
            m = re.fullmatch(r"@(\d+)", v)
            if not m:
                lines.append(v)
                continue
            f = folders[int(m[1])]
            to, how = str(answers.get(m[1], f["kind"])), ":ro" if f["ro"] else ""
            target = quote(f["target"])
            if to == "own":
                lines.append("{config}/" + quote(f["sub"]) + f":{target}{how}")
            elif to in ("movies", "tv", "anime", "music", "books", "comics", "audiobooks", "podcasts", "games"):
                lines.append("{data}/media/" + to + f":{target}{how}")
            elif to in ("photos", "downloads", "media"):
                lines.append("{data}/" + to + f":{target}{how}")
            elif to == "none":
                continue
            elif re.fullmatch(r"(/|@[a-z0-9]{6})[^:{}\r\n\"]*", to) and ".." not in to.split("/") and to.rstrip("/") not in ("", "/etc", "/proc", "/sys", "/dev", "/boot", "/usr", "/var", "/root", "/bin", "/sbin", "/lib", "/run"):
                lines.append(f"{to.rstrip('/')}:{target}{how}")
            else:
                raise No("Pick another folder. This one belongs to the system, or its name has a sign that Docker does not take.")
        if lines:
            part["volumes"] = lines
        else:
            part.pop("volumes", None)
    return out


def look_up(text, taken=()):
    """The whole way from what somebody pasted to a description: (id, app, draft)."""
    kind, *rest = typed(text)
    known = {}

    def facts(image):
        if image not in known:
            known[image] = registry(image)
        return known[image]

    if kind == "file":
        return from_file(rest[0], taken)
    if kind == "page":
        got = fetch(rest[0])
        if not got:
            raise No("There is no such file, or it is not public.")
        kind, rest = "compose", [got.decode("utf-8", errors="replace")]
    if kind == "run":
        return describe(from_run(rest[0])["services"], facts, taken)
    if kind == "compose":
        services, open_, _ = parse(rest[0])
        return describe(services, facts, taken, open_=open_)
    if kind == "github":
        return from_project(*rest, facts, taken)
    image, about = rest[0], facts(rest[0])
    if about is None and "/" in image and "." not in image.split("/")[0]:  # many live on GitHub only
        about = facts(f"ghcr.io/{image}")
        image = f"ghcr.io/{image}" if about else image
    if about is None:
        raise No(f"There is no {engine.split_image(rest[0])[0]} on Docker Hub, or it is not public. Check the name for typing mistakes.")
    source = re.match(r"https?://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?(?:#.*)?$", str((about.get("config", {}).get("Labels") or {}).get("org.opencontainers.image.source") or ""))
    if source and about.get("fits", True):  # its own setup knows more than the image: folders, helpers, passwords
        try:
            return from_project(source[1], source[2], "HEAD", facts, taken, only=image)
        except No as e:
            log.info("%s without its setup: %s", image, e)
    short = others.plain_image(image).rsplit("/", 1)[-1]
    return describe({short: {"image": image}}, facts, taken)


def from_project(owner, repo, path, facts, taken, only=None):
    """The first setup of a project that works. only: it has to start this image."""
    why, site = [], f"https://github.com/{owner}/{repo}"
    for kind, text, near in from_github(owner, repo, path):
        try:
            if kind == "image":
                if only or not facts(text):
                    continue
                return told_by(site, describe({repo.lower(): {"image": text}}, facts, taken, hint=repo.lower(), link_=site))
            services, open_ = (from_run(text)["services"], []) if kind == "run" else parse(text, near)[:2]
            if only and not any(others.plain_image(x.get("image") or "") == others.plain_image(only) for x in services.values()):
                continue
            return told_by(site, describe(services, facts, taken, hint=repo.lower(), open_=open_, link_=site, files=near))
        except No as e:
            why.append(str(e))
    raise No(why[0] if why else "This project does not say how to start it with Docker. Look on its website for a text that begins with “services:” or “docker run”, and paste that.")


def told_by(site, got):
    """What the app is for, in the words of its project page. Without them it goes on without."""
    app = got[1]
    if app["about"].startswith("You added "):
        try:
            page = (fetch(site) or b"").decode("utf-8", errors="replace")
        except No:
            return got
        said = re.search(r'<meta (?:property|name)="og:description" content="([^"]*)"', page)
        text = " ".join(re.sub(r"[^\w\s.,:;!?&()'’/+-]", "", html.unescape(said[1])).split()) if said else ""
        text = re.sub(r"( - [\w.-]+/[\w.-]+|\.? ?Contribute to .*)$", "", text).strip()
        if len(text) > 12:
            app["about"] = text[:200] if len(text) <= 200 else text[:200].rsplit(" ", 1)[0] + "…"
            app["tagline"] = text.rstrip(".") if len(text) < 61 else app["tagline"]
    return got


def from_file(app, taken):
    """An app file that somebody shared. Everything in it is looked at like a setup from a stranger, because it is one."""
    if not isinstance(app.get("setup"), dict):
        raise No("This app file is not complete.")
    known = {}

    def facts(image):
        if image not in known:
            known[image] = registry(image)
        return known[image]
    app_id, out, draft = describe(parse(json.dumps({"services": app["setup"]}).replace("$", "$$"))[0], facts, taken, hint=str(app.get("name") or "").lower())
    for key, rule in (("name", r"[^\r\n<>{}]{1,40}"), ("tagline", r"[^\r\n<>{}]{1,60}"), ("about", r"[^\r\n<>{}]{1,300}"), ("icon", r"[a-z0-9-]{1,30}"), ("color", r"#[0-9a-f]{6}")):
        if isinstance(app.get(key), str) and re.fullmatch(rule, app[key]):
            out[key] = app[key]
    new = slug(out["name"], {*taken, *(p for p in out["services"] if p != app_id)})
    return new, renamed(out, app_id, new), draft


def renamed(app, old, new):
    """The main part of an app is called like the app."""
    if old != new:
        app["services"] = {(new if p == old else p): s for p, s in app["services"].items()}
        for s in app["services"].values():
            if s.get("depends_on"):
                s["depends_on"] = [new if p == old else p for p in s["depends_on"]]
    return app


def from_container(about, team=()):
    """The same from containers that run already, for the app file. about: what Docker says of the main one, team: of the others."""
    services = {}
    for c in (about, *team):
        cfg, host = c["Config"], c["HostConfig"]
        name = (cfg.get("Labels") or {}).get("com.docker.compose.service") or c["Name"].lstrip("/")
        env = dict(e.partition("=")[::2] for e in cfg.get("Env") or [])
        base = {}
        try:
            base = engine.call("GET", f"/images/{urllib.parse.quote(c['Image'], safe=':')}/json")["Config"]
        except engine.EngineError:  # its image is gone, so what belongs to that is taken out by name
            env = {k: v for k, v in env.items() if not re.fullmatch(r"PATH|HOME|LANG|LC_ALL|GPG_KEY|PYTHON\w*|\w+_(VERSION|SHA256|HOME)", k)}
        default = dict(e.partition("=")[::2] for e in base.get("Env") or [])
        ports = [{"target": int(i.split("/")[0]), "published": p[0]["HostPort"], "protocol": i.split("/")[1]} for i, p in (host.get("PortBindings") or {}).items() if p]
        services[name] = {"image": cfg["Image"], "environment": {k: v for k, v in env.items() if default.get(k) != v}, "ports": ports, "container_name": c["Name"].lstrip("/"),
                          "volumes": [{"type": m["Type"], "source": m.get("Name") if m["Type"] == "volume" else m["Source"], "target": m["Destination"], "read_only": not m.get("RW", True)} for m in c.get("Mounts") or []],
                          **({"command": cfg["Cmd"]} if cfg.get("Cmd") and cfg["Cmd"] != base.get("Cmd") else {}), **({"entrypoint": cfg["Entrypoint"]} if cfg.get("Entrypoint") and cfg["Entrypoint"] != base.get("Entrypoint") else {}),
                          **({"user": cfg["User"]} if cfg.get("User") and cfg["User"] != base.get("User") else {}), **({"network_mode": "host"} if host.get("NetworkMode") == "host" else {}), **({"privileged": True} if host.get("Privileged") else {}),
                          **({"cap_add": host["CapAdd"]} if host.get("CapAdd") else {}), **({"devices": [f"{d['PathOnHost']}:{d['PathInContainer']}" for d in host["Devices"]]} if host.get("Devices") else {})}
    return services
