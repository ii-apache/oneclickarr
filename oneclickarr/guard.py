"""CrowdSec: finds out who attacks this computer, and keeps them away.

Two parts: CrowdSec itself reads the logs and decides. The second one puts the addresses into a list of the Linux firewall.
Your home network and Tailscale are in front of that list, so nobody there can be locked out, whatever CrowdSec thinks.
"""
import json
import os
import re
import time

from . import connect, engine
from .connect import Snag, rarely
from .drives import No
from .feeds import FEEDS, ago, many, seconds

HOST = os.environ.get("HOST_ROOT", "/host")
HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "catalog", "crowdsec")
HOME = ["127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10", "fc00::/7", "fe80::/10", "::1/128"]
PORT = 18380  # only this computer itself can reach it


def logs_of(host):
    """Where Linux writes down who tried to sign in. New systems only have the journal."""
    for name in ("auth.log", "secure"):
        path = f"{host}/var/log/{name}"
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < 30 * 86400:
            return {"filenames": [f"/logs/host/{name}"], "labels": {"type": "syslog"}}
    if any(name.endswith(".journal") for _, _, names in os.walk(f"{host}/var/log/journal") for name in names):
        return {"source": "journalctl", "journalctl_filter": ["--directory=/logs/host/journal", "_SYSTEMD_UNIT=ssh.service", "_SYSTEMD_UNIT=sshd.service"], "labels": {"type": "syslog"}}
    return None


def prepare(box):
    folder, own = box.config("crowdsec"), box.own("crowdsec")
    key = own["secrets"]["guard"]
    with open(os.path.join(HERE, "start.sh"), encoding="utf-8") as f:
        box.write(f"{folder}/guard/start.sh", f.read())
    part = lambda on: {"enabled": on, "set-only": True, "table": "oneclickarr", "chain": "input"}  # noqa: E731
    guard = {"mode": "nftables", "update_frequency": "10s", "daemonize": False, "log_mode": "stdout", "log_level": "warning", "api_url": f"http://127.0.0.1:{PORT}/", "api_key": key, "deny_action": "DROP", "deny_log": False, "supported_decisions_types": ["ban"],
             "blacklists_ipv4": "bad", "blacklists_ipv6": "bad", "nftables": {"ipv4": part(True), "ipv6": part("SIX")}, "prometheus": {"enabled": False}}
    box.write(f"{folder}/guard/guard.yaml", json.dumps(guard, indent=1).replace('"SIX"', "SIX") + "\n")
    box.write(f"{folder}/config/parsers/s02-enrich/oneclickarr.yaml", json.dumps({"name": "oneclickarr/home", "description": "Your home network and Tailscale", "whitelist": {"reason": "home", "cidr": HOME}}, indent=1) + "\n")
    sources = [{"filenames": ["/logs/proxy/*_access.log", "/logs/proxy/*_error.log"], "labels": {"type": "nginx-proxy-manager"}}]
    if logs_of(HOST):
        sources.append(logs_of(HOST))
    box.write(f"{folder}/config/acquis.d/oneclickarr.yaml", "\n---\n".join(json.dumps(s, indent=1) for s in sources) + "\n")
    options = own.get("options", {})
    own.setdefault("env", {})["known"] = {"DISABLE_ONLINE_API": "false" if options.get("known", True) else "true"}


def cscli(box, *words, timeout=40):
    worked, text = box.run("crowdsec", [], ["cscli", *words], {}, timeout)
    if not worked:
        raise Snag(f"CrowdSec said: {text[-200:]}")
    return text


def answer(text):
    """cscli can write a warning in front of its answer."""
    at = min((n for n in (text.find("["), text.find("{")) if n >= 0), default=-1)
    try:
        return json.loads(text[at:]) if at >= 0 else None
    except ValueError:
        at = text.find("\n[")
        return json.loads(text[at:]) if at >= 0 else None


def set_up(box):
    own = box.own("crowdsec")
    known = {"DISABLE_ONLINE_API": "false" if own.get("options", {}).get("known", True) else "true"}
    box.give("crowdsec", "known", known)
    have = [c["name"] for c in answer(cscli(box, "collections", "list", "-o", "json"))["collections"]]
    if "crowdsecurity/nginx-proxy-manager" not in have:
        raise Snag("CrowdSec could not download its rules yet. It tries again by itself.")
    if "oneclickarr" not in [a["name"] for a in answer(cscli(box, "allowlists", "list", "-o", "json")) or []]:
        cscli(box, "allowlists", "create", "oneclickarr", "-d", "Let in on the Status page of OneClickarr")


def link_proxy(box):
    """Reads who visits your addresses."""
    folder = box.file("proxy", "logs" if box.there("proxy") else "data/logs")
    want, own = [f"{folder}:/logs/proxy:ro"], box.own("crowdsec")
    if own.get("mounts") != want:
        own["mounts"] = want
        box.desk.save()
        box.restart("crowdsec")


TELL = {"each": ("10s", 20), "day": ("24h", 500)}


def link_messages(box):
    c, own = box.channel, box.own("crowdsec")
    how = own.get("options", {}).get("tell", "day")
    # one line for each address, however many things it tried
    lines = '{{$seen := dict -}}{{range . -}}{{$a := . -}}{{range .Decisions -}}{{if not (hasKey $seen .Value) -}}{{$_ := set $seen .Value 1 -}}{{.Value}}{{if $a.Source.Cn}} ({{$a.Source.Cn}}){{end}}, locked out for {{.Duration}}. It tried: {{.Scenario | trimPrefix "crowdsecurity/" | replace "-" " "}}\\n{{end -}}{{end -}}{{end -}}'
    text = json.dumps({"topic": c["topic"], "title": "CrowdSec keeps attackers away", "message": "LINES", "tags": ["shield"]}).replace("LINES", lines)
    wait, most = TELL.get(how, TELL["day"])
    body = {"type": "http", "name": "ntfy", "log_level": "warning", "group_wait": wait, "group_threshold": most, "max_retry": 3, "timeout": "20s", "format": text, "url": box.url("ntfy", "crowdsec"), "method": "POST", "headers": {"Content-Type": "application/json", **({"Authorization": f"Bearer {c['token']}"} if c["token"] else {})}}
    folder = f"{box.config('crowdsec')}/config"
    with open(f"{folder}/profiles.yaml", encoding="utf-8") as f:
        now = f.read()
    new = re.sub(r"(?m)^notifications:\n - ntfy\n", "", now)
    if how != "never":
        new = re.sub(r"(?m)^on_success: break", "notifications:\n - ntfy\non_success: break", new)
    note = json.dumps(body, indent=1) + "\n"
    try:
        with open(f"{folder}/notifications/ntfy.yaml", encoding="utf-8") as f:
            old = f.read()
    except FileNotFoundError:
        old = ""
    if old != note or new != now:
        box.write(f"{folder}/notifications/ntfy.yaml", note)
        box.write(f"{folder}/profiles.yaml", new)
        box.again("crowdsec")
        box.desk.wait_for("crowdsec", 60)


# ---- The widget ----

DID = (("ssh", "Guessed passwords for this computer"), ("bf", "Guessed passwords"), ("backdoor", "Looked for back doors"), ("cve", "Tried a known hole"), ("probing", "Searched for weak spots"), ("crawl", "Read everything it could find"), ("bad-user-agent", "Used a known attack program"), ("sensitive", "Looked for secret files"), ("path-traversal", "Tried to read files of the computer"),
       ("sqli", "Tried to break into a database"), ("xss", "Tried to plant a program"), ("admin-interface", "Looked for an admin page"), ("wordpress", "Looked for WordPress"), ("open-proxy", "Tried to use you as a detour"))


def did(name):
    name = name.lower()
    return next((words for part, words in DID if part in name), "Behaved like an attacker")


def feed(box):
    found = rarely("blocked", lambda: answer(cscli(box, "alerts", "list", "-o", "json", "--since", "168h", "--limit", "200")) or [], 45)
    rows, here = [], {}
    week = 0
    for a in found:
        who, scope = (a.get("source") or {}).get("value") or (a.get("source") or {}).get("ip"), (a.get("source") or {}).get("scope", "")
        if not who or scope.lower() not in ("ip", "range"):
            continue
        week += 1
        now = [d for d in a.get("decisions") or [] if not str(d.get("duration", "-")).startswith("-")]
        when = seconds(a["created_at"])
        if who in here:
            here[who]["n"] += 1
            here[who]["on"] = here[who]["on"] or bool(now)
            continue
        here[who] = {"n": 1, "on": bool(now), "land": (a.get("source") or {}).get("cn") or "", "what": did(a.get("scenario") or ""), "when": when}
    for who, x in here.items():
        rows.append({"name": who + (f" ({x['land']})" if x["land"] else ""), "text": x["what"] + (f", and {x['n'] - 1} more" if x["n"] > 1 else ""), "word": "Blocked" if x["on"] else ago(x["when"]), "state": "running" if x["on"] else "stopped", "acts": [{"id": "let", "name": "Let in, and never block again", "icon": "door-open", "key": who}] if x["on"] else []})
    rows.sort(key=lambda r: r["state"] != "running")
    guard = engine.mine(engine.recent()).get(("crowdsec", "guard"))
    if not guard or guard["State"] != "running":
        return {"text": "Sees attacks, but can't block them, because its second part does not run.", "show": [("Seen this week", week)], "rows": rows}, ["Can't block anybody. Restart it with the three dots."]
    on = sum(1 for x in here.values() if x["on"])
    return {"text": f"Keeps {many(on, 'address').replace('addresss', 'addresses')} away right now." if on else "Nobody attacks you right now.", "show": [("Blocked now", on), ("Attacks this week", week), ("Known attackers", "Kept away" if box.own("crowdsec").get("options", {}).get("known", True) else "Off")], "rows": rows}, []


def act(desk, box, act_, asked):
    who = str(asked.get("key") or "")
    if act_ != "let" or not re.fullmatch(r"[\da-fA-F.:]+(/\d{1,3})?", who):
        raise No("Unknown button.")
    cscli(box, "decisions", "delete", *(("--range", who) if "/" in who else ("--ip", who)))
    cscli(box, "allowlists", "add", "oneclickarr", who, "-d", "Let in on the Status page")
    connect.kept.pop("blocked", None)


connect.PREPARE["crowdsec"] = prepare
connect.ALONE["crowdsec"] = set_up
connect.MORE += [("crowdsec", "proxy", link_proxy), ("crowdsec", "ntfy", link_messages)]
connect.WHY["crowdsec"] = "guard"
FEEDS["crowdsec"] = feed
