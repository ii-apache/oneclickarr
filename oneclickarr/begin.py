"""Puts OneClickarr on a computer that only knows how to start containers, such as a NAS. See nas/docker-compose.yml.

Somebody pastes a few lines into the Docker app of the NAS. They start this once. It looks what kind of NAS it is, picks the folder on
the big volume, starts the two containers of OneClickarr, says in its log where the page is, and ends. Starting it again updates it.
What it does is the same as install.sh, without the parts that belong to the system: on a NAS its maker takes care of Docker.
"""
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request

HOST = os.environ.get("HOST_ROOT", "/host")
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
# (what gives it away, its name, where containers keep their things there)
SYSTEMS = (("/ugreen", "UGOS", "docker"), ("/etc/synoinfo.conf", "Synology DSM", "docker"), ("/etc/config/uLinux.conf", "QNAP", "/share/Container"), ("/etc/unraid-version", "Unraid", "/mnt/user/appdata"), ("/usr/bin/midclt", "TrueNAS", None))


class Stop(Exception):
    pass


def docker(*args, check=True, **more):
    done = subprocess.run(["docker", *args], capture_output=True, text=True, **more)
    if check and done.returncode:
        raise Stop(f"Docker said: {(done.stderr or done.stdout).strip()[-400:]}")
    return done.stdout.strip()


def system():
    """(name, folder for containers) of the NAS, or (None, "/opt") on an ordinary Linux"""
    for mark, name, place in SYSTEMS:
        if os.path.exists(HOST + mark):
            if place == "docker":  # on the first big volume
                volume = next((v for v in (f"/volume{n}" for n in range(1, 10)) if os.path.isdir(HOST + v)), None)
                place = volume and f"{volume}/docker"
            return name, place
    return None, "/opt"


def big(folder):
    """The part of a path that has to be there already. In /mnt, /share and /media every folder is a drive of its own."""
    parts = folder.split("/")
    return "/".join(parts[:3] if parts[1] in ("mnt", "share", "media") else parts[:2])


def owner(name):
    """Whose the media are: the first person with an account there. Unraid and TrueNAS have a user for this."""
    if name == "Unraid":
        return 99, 100
    if name == "TrueNAS":
        return 568, 568
    people = []
    try:
        with open(f"{HOST}/etc/passwd", encoding="utf-8", errors="replace") as f:
            for line in f:
                part = line.strip().split(":")
                if len(part) > 6 and part[2].isdigit() and 1000 <= int(part[2]) < 60000 and not part[6].endswith("nologin") and part[0] not in ("guest", "admin"):
                    people.append((int(part[2]), int(part[3])))
    except (OSError, ValueError):
        pass
    return min(people) if people else (1000, 1000)


def busy(port):
    for name in ("tcp", "tcp6"):
        try:
            with open(f"{HOST}/proc/1/net/{name}", encoding="ascii") as f:
                if any(x[3] == "0A" and x[1].endswith(f":{port:04X}") for x in (line.split() for line in list(f)[1:])):
                    return True
        except OSError:
            continue
    return False


def answers(port):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/healthz", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def settings(at):
    try:
        with open(at, encoding="utf-8") as f:
            return dict(line.rstrip("\n").split("=", 1) for line in f if "=" in line)
    except OSError:
        return {}


def address():
    from .outside import home_address
    if home_address():
        return home_address()
    try:
        out = subprocess.run(["ip", "-4", "route", "get", "1.1.1.1"], capture_output=True, text=True, timeout=5).stdout
        return re.search(r"src ([\d.]+)", out)[1]
    except (OSError, TypeError, subprocess.SubprocessError):
        return "the address of your NAS"


def shared():
    """Can a drive that is connected later still show up in the helper?"""
    try:
        with open(f"{HOST}/proc/1/mountinfo", encoding="utf-8", errors="replace") as f:
            return any(line.split()[4] == "/" and re.search(r" (shared|master):", line) for line in f)
    except OSError:
        return False


def image():
    """The number of the image this runs from"""
    try:
        return docker("inspect", "-f", "{{.Image}}", os.uname().nodename)
    except Stop:
        return docker("inspect", "-f", "{{.Image}}", "oneclickarr-setup")


def begin(want, check=False, remove=False):
    say = lambda text="": print(text, flush=True)  # noqa: E731
    if not os.path.exists("/var/run/docker.sock"):
        raise Stop("The line with docker.sock is missing in what you pasted. OneClickarr needs it to start your apps.")
    if not os.path.isdir(f"{HOST}/proc/1"):
        raise Stop(f"The line with {HOST} is missing in what you pasted. OneClickarr needs it to see your folders.")
    name, place = system()
    folder = (want.get("FOLDER") or (f"{place}/oneclickarr" if place else "")).rstrip("/")
    if not folder:
        raise Stop(f"This is {name}, where you choose the folder yourself. Make a dataset for OneClickarr first, and write its path in the line FOLDER, for example /mnt/tank/oneclickarr.")
    if not re.fullmatch(r"/[A-Za-z0-9._/-]+", folder) or ".." in folder.split("/"):
        raise Stop("The folder must start with a slash, and can only have letters, numbers, dots and dashes in its name.")
    above = big(folder)
    if not os.path.isdir(HOST + above):
        raise Stop(f"There is no {above} on this computer. " + ("Start the array first, then start this again. " if name == "Unraid" and above == "/mnt/user" else "Write a folder on your big volume in the line FOLDER. ") + "Nothing was changed.")
    if name and os.stat(HOST + above).st_dev == os.stat(HOST + "/").st_dev:  # that part is small, and some of them empty it at every start
        raise Stop(f"{above} is not on your big volume but on the small part where {name} itself is. Write a folder on your big volume in the line FOLDER. Nothing was changed.")
    start, before = f"{HOST}{folder}/start", settings(f"{HOST}{folder}/start/.env")
    port = str(want.get("PORT") or before.get("ONECLICKARR_PORT") or 8484)
    if not port.isdigit() or not 0 < int(port) < 65536:
        raise Stop("The number in the line PORT must be between 1 and 65535.")
    runs = docker("ps", "-aq", "--filter", "name=^oneclickarr$")
    if remove:
        if not before:
            raise Stop(f"OneClickarr is not installed in {folder}.")
        for f in ("remove.sh", "docker-compose.yml"):
            shutil.copyfile(f"{APP}/{f}", f"{start}/{f}")
        subprocess.run(["sh", "./remove.sh"], cwd=start, env={**os.environ, "IN_BOX": "1"}, check=False)
        say(f"OneClickarr is gone. Your media is untouched. The settings of your apps are still in {folder}.")
        return
    version = docker("version", "-f", "{{.Server.Version}}")
    if runs and docker("inspect", "-f", '{{index .Config.Labels "com.docker.compose.project"}}', runs.split()[0]) != "oneclickarr":
        raise Stop("Another container is called oneclickarr. Give that one another name first.")
    if runs and not before:
        raise Stop("OneClickarr is here already, and was installed in another way or in another folder. Update it the way it was installed. Nothing was changed.")
    if not runs and busy(int(port)):
        raise Stop(f"The number {port} is used by another program. Write another one in the line PORT, for example 8585. Nothing was changed.")
    room = os.statvfs(HOST + above)
    free = room.f_bavail * room.f_frsize / 1e9
    if free < 6:
        raise Stop(f"Only {free:.0f} GB is free in {above}. That is too little. Nothing was changed.")
    uid, gid = (int(want["OWNER"].split(":")[0]), int(want["OWNER"].split(":")[-1])) if re.fullmatch(r"\d+(:\d+)?", want.get("OWNER") or "") else (int(before["OWNER_UID"]), int(before["OWNER_GID"])) if before.get("OWNER_UID") else owner(name)
    say(f"This is {name or 'a computer with Linux'}, with Docker {version} and {free:.0f} GB free. OneClickarr goes into {folder}. Your files will belong to user {uid}, group {gid}.")
    if check:
        say("OneClickarr fits. Nothing was changed.")
        return
    code = before.get("ONECLICKARR_CODE") or "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(2))
    for path in (f"{HOST}{folder}", start, f"{HOST}{folder}/page"):
        os.makedirs(path, mode=0o755, exist_ok=True)
    os.chown(f"{HOST}{folder}/page", 10001, 10001)
    os.chmod(f"{HOST}{folder}/page", 0o700)
    os.chmod(start, 0o700)
    shutil.copyfile(f"{APP}/docker-compose.yml", f"{start}/docker-compose.yml")
    lines = {"ONECLICKARR_FOLDER": folder, "ONECLICKARR_PORT": port, "ONECLICKARR_LISTEN": before.get("ONECLICKARR_LISTEN") or "0.0.0.0", "ONECLICKARR_CODE": code, "OWNER_UID": uid, "OWNER_GID": gid, "HOST_MOUNT": "ro,rslave" if shared() else "ro"}
    with open(os.open(f"{start}/.env", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.writelines(f"{k}={v}\n" for k, v in lines.items())
    docker("tag", image(), "oneclickarr:local")
    done = subprocess.run(["docker", "compose", "up", "-d", "--no-build", "--force-recreate", "page", "helper"], cwd=start, capture_output=True, text=True)
    end = time.time() + 90
    while not done.returncode and not answers(port) and time.time() < end:
        time.sleep(1)
    if done.returncode or not answers(port):
        said = docker("logs", "--tail", "15", "oneclickarr", check=False)
        raise Stop(f"OneClickarr did not start. Docker said: {done.stderr.strip()[-500:]}\n{said}")
    say()
    say("OneClickarr is running.")
    say()
    say(f"  Open:        http://{address()}:{port}")
    if not os.path.exists(f"{HOST}{folder}/page/account.json"):
        say(f"  Setup code:  {code}")
    say()
    say("This helper has done its work and stops now. That is how it should be. To update OneClickarr, start this project again with the newest version.")


def main():
    want = {k: os.environ.get(k, "").strip() for k in ("FOLDER", "PORT", "OWNER", "DO")}
    if want["OWNER"] and not want["OWNER"][0].isdigit():
        want["OWNER"] = ""
    try:
        begin(want, check=want["DO"] == "check", remove=want["DO"] == "remove")
    except (Stop, json.JSONDecodeError) as e:
        print(f"\n{e}\n", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
