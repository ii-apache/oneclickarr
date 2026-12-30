"""Before a container that was here before gets a new version: will it find the same folders again?

Its compose file can read the name of a folder from a setting that is gone now, or its drive is not connected. Then it would start with an
empty folder, and everything in it would look lost. That is found here before anything is stopped.
"""
import contextlib
import json
import os
import re

from . import engine

HOST = os.environ.get("HOST_ROOT", "/host")
KEEP_OUT = "This belongs to an Immich that was here before OneClickarr. Its photos and its database have to stay together, and OneClickarr can't save both first, so it never updates it. Update it the way you set it up."


def immichs(image):
    return bool(re.search(r"immich-(server|machine-learning|proxy)|immich-app/|imagegenius/immich", image.lower()))


def of_immich(image, labels, found):
    """Does a container belong to an Immich, such as its database? found: all containers."""
    project = (labels or {}).get("com.docker.compose.project")
    return immichs(image) or bool(project) and any((c.get("Labels") or {}).get("com.docker.compose.project") == project and immichs(c.get("Image", "")) for c in found)


def moved(before, planned, made_by_image=()):
    """What would be another folder after the update: a sentence, or None. before: the Mounts of the container now, planned: {inside: outside} from the compose file"""
    for m in before:
        inside, now = m["Destination"].rstrip("/") or "/", m.get("Name") if m["Type"] == "volume" else m.get("Source")
        if m["Type"] not in ("bind", "volume") or m["Type"] == "volume" and (re.fullmatch(r"[0-9a-f]{64}", now or "") or inside in made_by_image and inside not in planned):
            continue  # one without a name of its own is taken along by Docker
        if inside in planned and planned[inside] is None or inside.startswith("/run/secrets/"):
            continue
        then = planned.get(inside)
        if then is None and planned.get("more"):
            continue
        if then is None:
            return f"Its compose file does not have the folder {inside} any more, which it uses now ({now})."
        if then != now and os.path.realpath(HOST + then) != os.path.realpath(HOST + now):
            return f"Its compose file would give it another folder for {inside}: {then} and not {now} as now. Often a line in its .env file is missing."
    return None


def planned_places(text, service):
    """{inside: outside} of a service, from what "docker compose config --format json" says."""
    plan = json.loads(text[re.search(r"(?m)^\{", text).start():])  # warnings can stand in front
    one = plan["services"][service]
    names = {k: (v or {}).get("name") or k for k, v in (plan.get("volumes") or {}).items()}
    out = {(x.get("target") or f"/{x.get('source')}"): None for x in (one.get("configs") or []) + (one.get("secrets") or [])}  # small files, not folders
    if one.get("volumes_from"):
        out["more"] = True
    return out | {v["target"].rstrip("/") or "/": names.get(v.get("source"), v.get("source")) if v["type"] == "volume" else v.get("source") for v in one.get("volumes") or [] if v.get("type") in ("bind", "volume") and v.get("source")}


def away(about):
    """A folder of a running container that is not there any more on the computer, or is empty now, for example because its drive is not connected. A sentence, or None"""
    for m in about.get("Mounts") or []:
        source = m.get("Source") or ""
        if m["Type"] != "bind" or source.startswith(("/proc", "/sys", "/dev", "/run", "/var/run")):
            continue
        outside = HOST + source
        with contextlib.suppress(PermissionError):
            try:
                here = os.stat(outside)
            except FileNotFoundError:
                return f"Its folder {source} is not there right now. Is its drive connected?"
            except OSError:
                return f"Its folder {source} does not answer right now. Is its drive connected?"
            if os.path.isdir(outside) and not os.listdir(outside) and here and about["State"].get("Running"):
                worked, text = engine.command(["exec", about["Id"], "ls", "-A", m["Destination"]], timeout=20)
                if worked and text.strip():
                    return f"Its folder {source} is empty on this computer, while the app still sees files in it. Its drive was probably disconnected."
    return None
