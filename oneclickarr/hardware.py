"""Does an app fit on this computer? Worked out from what is free right now, with every container that runs here counted in.

Memory: what Linux says is available, less what apps that are just starting will still take, less what the new ones need. Then
whether the hungriest one could also do its heaviest work. Room: what the images take after unpacking. Processor: what the makers
name as the least, and whether it is busy already. It only warns. Whoever wants to install it anyway can.
"""
import contextlib
import json
import os
import platform
import re
import time

from . import engine, live, outside
from .catalog import HERE

HOST = os.environ.get("HOST_ROOT", "/host")
MB, GB = 10 ** 6, 10 ** 9
with open(os.path.join(HERE, "use.json"), encoding="utf-8") as _f:
    USE = {k: v for k, v in json.load(_f).items() if k != "about"}
FRESH = re.compile(r"Up (?:Less than a second|About a minute|\d+ seconds?|[2-9] minutes)\b")  # it still takes the memory it needs


def words(n):
    return f"{n / GB:.1f} GB" if n >= 0.95 * GB else f"{max(0, round(n / MB / 10) * 10)} MB"


def host_file(path):
    with open(path, encoding="ascii") as f:
        return f.read()


def memory():
    """(all, free, free swap) in bytes. What ZFS holds as a cache counts as free above its lower limit, because it gives that back."""
    m = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in host_file("/proc/meminfo").splitlines()}
    free = m["MemAvailable"]
    with contextlib.suppress(OSError, ValueError, KeyError, IndexError):
        arc = {line.split()[0]: int(line.split()[2]) for line in host_file("/proc/spl/kstat/zfs/arcstats").splitlines()[2:]}
        free += max(0, arc["size"] - arc["c_min"])
    return m["MemTotal"], min(free, m["MemTotal"]), m.get("SwapFree", 0)


def modern():
    """x86-64-v2, which every processor since about 2009 has."""
    if platform.machine() not in ("x86_64", "AMD64"):
        return True
    with contextlib.suppress(OSError, StopIteration):
        flags = set(next(line for line in host_file("/proc/cpuinfo").splitlines() if line.startswith("flags")).split())
        return {"sse4_2", "ssse3", "popcnt", "cx16"} <= flags
    return True


def judge(new, now, names):
    """What it means to add these apps. new: [app]. now: what look() found."""
    need = lambda what: sum(USE.get(a, {}).get(what, 0) for a in new) * MB  # noqa: E731
    rest, keep = need("rest"), max(300 * MB, now["all"] // 25)  # some stays free, so that the computer itself does not get slow
    more = lambda some: max(((max(0, USE.get(a, {}).get("work", 0) * MB - some[a]), a) for a in some), default=(0, None))  # noqa: E731
    hers, his = more({a: USE.get(a, {}).get("rest", 0) * MB for a in new}), more(now["uses"])
    left = now["free"] - now["coming"] - rest
    extra, who = max(hers, his)
    before = now["free"] - now["coming"] - his[0] < keep  # it was tight already, also without them
    why, level, title = [], "ok", ""

    def say(how, text, head):
        nonlocal level, title
        why.append(text)
        if level != "bad" and (how == "bad" or level == "ok"):
            level, title = how, head
    them = names[0] if len(names) == 1 else "These apps"
    if left < keep:
        full = left < keep / 3  # nothing is left for the files that Linux keeps at hand, so everything crawls
        say("bad" if full else "warn", f"{them} need{'s' if len(names) == 1 else ''} about {words(rest)} of memory all the time, and {words(max(0, now['free'] - now['coming']))} is free. " + ("Your apps would get slow, or be stopped by the computer." if full else "That leaves almost nothing for the rest."), "Not enough memory for this" if full else "This fills the memory of this computer")
    elif left - extra < keep and not (before and rest < 100 * MB and hers[0] < 300 * MB):
        what = f"{now['names'].get(who, who)} {USE.get(who, {}).get('does', 'is busy')}"
        say("warn", f"It fits while everything is quiet. But when {what}, that takes up to {words(extra)} more for a while, and only {words(left)} would be left.", "The memory can get tight")
    for a in new:
        u, name = USE.get(a, {}), now["names"].get(a, a)
        if u.get("machine") and now["all"] < u["machine"] * GB * 0.9:
            say("warn", f"The makers of {name} name {u['machine']} GB of memory as the least, and this computer has {words(now['all'])}.", "This computer is small for it")
        if u.get("cores", 1) > now["cores"]:
            say("warn", f"The makers of {name} name {u['cores']} processor cores as the least, and this computer has {now['cores']}.", "This computer is small for it")
        if u.get("v2") and not now["modern"]:
            say("bad", f"The processor of this computer is too old for a part of {name}, so its search and faces can't work.", "This processor is too old for it")
        if u.get("threads", 0) > now["cores"] and not now["chip"]:
            say("warn", f"This computer has no graphics chip for video and {now['cores']} processor core{'s' if now['cores'] != 1 else ''}. Videos that your screen plays as they are work fine. When {name} has to change one first, it will stutter.", "Fine for most videos, not for all")
        if (u.get("threads") or u.get("hard") or u.get("cores", 1) > 1) and now["load"] > now["cores"] * 0.85:
            say("warn", f"The processor is busy already: {round(100 * now['load'] / now['cores'])}% in the last 15 minutes. {name} works it hard too.", "The processor is busy already")
    disk = sum(USE.get(a, {}).get("disk", 0) * MB + (now["packed"].get(a, 0) if now["keeps"] else 0) for a in new if a not in now["there"])
    if now["room"] is not None and disk:
        rest_room = now["room"] - now["fetching"] - disk
        if rest_room < 2 * GB:
            say("bad", f"The download{'s' if len(new) > 1 else ''} take{'' if len(new) > 1 else 's'} about {words(disk)} on the disk, and {words(max(0, now['room'] - now['fetching']))} is free there.", "Not enough room on the disk")
        elif rest_room < 6 * GB:
            say("warn", f"After the download only {words(rest_room)} stay free on the disk of this computer.", "The disk gets almost full")
    sums = [["Memory in this computer", words(now["all"])], [f"In use by your {now['own']} apps" if now["own"] != 1 else "In use by your app", words(now["mine"])]]
    if now["strange"]:
        sums.append([f"In use by {now['strange']} other container{'s' if now['strange'] != 1 else ''}", words(now["theirs"])])
    sums.append(["In use by the computer itself", words(max(0, now["all"] - now["free"] - now["mine"] - now["theirs"]))])
    if now["coming"] >= 5 * MB:
        sums.append(["Still taken by apps that just start", words(now["coming"])])
    sums += [["Free now", words(max(0, now["free"] - now["coming"]))], [f"{names[0]}, all the time" if len(names) == 1 else "The new apps, all the time", words(rest)], ["Free after that", words(max(0, left))]]
    if extra:
        sums.append([f"{now['names'].get(who, who)} at its busiest, on top", words(extra)])
    if now["room"] is not None:
        sums.append(["Room on the disk, free now", words(now["room"])])
        sums.append(["The download, unpacked", words(disk) if disk else "On the disk already"])
    short = {"Not enough memory for this": "Needs more memory than is free", "Not enough room on the disk": "Not enough room on the disk"}.get(title, title)
    return {"level": level, "title": title, "short": short, "why": why, "sums": sums}


class Hardware:
    def look_at_hardware(self):
        """What is used and free now, by everything that runs on this computer."""
        old = self.hardware
        if old and time.time() - old["at"] < 5:
            return old
        whole, free, swap = memory()
        found = engine.containers()
        own = {c["Id"]: app for (app, _), c in engine.mine(found).items() if app in self.apps}
        known = {o["name"]: o["app"] for o in self.others.values() if o.get("app")}
        uses, fresh, mine, theirs, strange = {}, {}, 0, 0, 0
        for c in found:
            if c.get("State") != "running":
                continue
            name = next(iter(c.get("Names") or []), "").lstrip("/")
            got = live.kernel_says(c["Id"])
            if got is None:
                with contextlib.suppress(engine.EngineError, KeyError, TypeError):
                    got = live.docker_says(c["Id"])
            took = got[1] if got else 0
            app = own.get(c["Id"]) or known.get(name)
            if c["Id"] in own:
                mine += took
            elif not (c.get("Labels") or {}).get(engine.LABEL) and not name.startswith("oneclickarr"):
                theirs, strange = theirs + took, strange + 1
            else:
                mine += took  # OneClickarr itself
            if app:
                uses[app] = uses.get(app, 0) + took
                fresh[app] = fresh.get(app, False) or bool(FRESH.match(c.get("Status") or ""))
        coming = sum(max(0, USE.get(a, {}).get("rest", 0) * MB - uses[a]) for a in uses if fresh[a])
        queued = {a for j in self.jobs if j["state"] in ("waiting", "running") and j.get("title", "").startswith("Installing") for a in j["apps"]}
        soon = [a for a in queued if a not in uses]
        coming += sum(USE.get(a, {}).get("rest", 0) for a in soon) * MB
        info, room = {}, None
        with contextlib.suppress(engine.EngineError):
            info = engine.call("GET", "/info")
        with contextlib.suppress(OSError):
            room = (at := outside.statvfs(HOST + (info.get("DockerRootDir") or "/var/lib/docker"))).f_bavail * at.f_frsize
        have = set()
        with contextlib.suppress(engine.EngineError):
            have = {t for i in engine.call("GET", "/images/json") for t in i.get("RepoTags") or []}
        full = lambda i: i if ":" in i.rsplit("/", 1)[-1] else f"{i}:latest"  # noqa: E731
        there = {a for a, s in self.apps.items() if all(full(p["image"]).removeprefix("docker.io/").removeprefix("library/") in have or full(p["image"]) in have for p in s["services"].values())}
        packed = {a: int(float(m[1]) * (GB if m[2] == "GB" else MB)) for a, s in self.apps.items() if (m := re.search(r"([\d.]+) (GB|MB)", s.get("download", "")))}
        keeps = info.get("Driver") not in ("overlay2", "btrfs", "zfs", "fuse-overlayfs")  # newer Docker keeps the packed download too
        self.hardware = {"at": time.time(), "all": whole, "free": free, "swap": swap, "uses": uses, "mine": mine, "theirs": theirs, "own": len(self.state["apps"]), "strange": strange, "coming": coming,
            "cores": len(os.sched_getaffinity(0)), "load": float(host_file("/proc/loadavg").split()[2]), "modern": modern(), "chip": os.path.exists(f"{HOST}/dev/dri") and any(n.startswith("renderD") for n in os.listdir(f"{HOST}/dev/dri")),
            "room": room, "there": there, "packed": packed, "keeps": keeps, "names": {a: s["name"] for a, s in self.apps.items()},
            "fetching": sum(USE.get(a, {}).get("disk", 0) * MB + (packed.get(a, 0) if keeps else 0) for a in soon if a not in there)}
        return self.hardware

    def op_fits(self, ask_):
        """{apps: [...]} for these together, or for every app on its own."""
        if not self.care("fits")["on"]:
            return {"all": {"level": "ok"}} if ask_.get("apps") else {"apps": {}}
        now = self.look_at_hardware()
        name = lambda a: self.apps[a]["name"]  # noqa: E731
        if ask_.get("apps"):
            new = [a for a in dict.fromkeys(ask_["apps"]) if a in self.apps and a not in self.state["apps"]]
            return {"all": judge(new, now, [name(a) for a in new] or [""])}
        return {"apps": {a: {k: v for k, v in judge([a], now, [name(a)]).items() if k in ("level", "short")} for a in self.apps if a not in self.state["apps"]}}
