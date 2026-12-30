"""Network drives and extra disks. Docker connects them itself, as volumes, each time an app starts.

So an app never starts without its drive, and can't fill up this computer's own disk while the NAS is switched off.
A folder on such a drive is written as "@id/folder" everywhere.
"""
import glob
import hashlib
import os
import contextlib
import re

HOST = os.environ.get("HOST_ROOT", "/host")
PLACE = re.compile(r"@([a-z0-9]{6})(?:/(.*))?")
LOCAL = ("ext4", "xfs", "btrfs", "ext3", "f2fs", "ntfs", "exfat", "vfat")
WHOLE = re.compile(r"[^,\r\n]{0,120}")


class No(Exception):
    """A request that is refused. The text is shown to the person."""


def split(path):
    """'@abc123/media' -> ('abc123', 'media'). (None, path) for a folder of this computer."""
    got = PLACE.fullmatch(path)
    return (got[1], got[2] or "") if got else (None, path)


def bind(source, target, volumes, read_only=False, web=False):
    """One line under "volumes" in the compose file."""
    d, sub = split(source)
    if not d:
        return f"{source}:{target}" + (":ro" if read_only else "")
    return {"type": "volume", "source": volumes[f"{d}/web" if web else d], "target": target, **({"read_only": True} if read_only else {}), "volume": {"nocopy": True, **({"subpath": sub} if sub else {})}}


def follows():
    """Does this computer tell containers about drives that come and go?"""
    with contextlib.suppress(OSError), open(f"{HOST}/proc/1/mountinfo", encoding="utf-8", errors="replace") as f:
        return any(line.split()[4] == "/" and re.search(r" (shared|master):", line.partition(" - ")[0]) for line in f)
    return False


def options(drive, uid, gid, web=False):
    """How Docker has to connect a drive. web: for Nextcloud, whose own user (33) has to own its files."""
    who, folder = (33, "0770") if web else (uid, "0775")
    group = 33 if web else gid
    if drive["kind"] == "smb":
        o = [f"addr={drive['host']}", f"uid={who}", f"gid={group}", "file_mode=0664", f"dir_mode={folder}", "iocharset=utf8", "nounix", "noserverino", "soft"]
        o += [f"username={drive['user']}", f"password={drive['password']}"] if drive.get("user") else ["guest", "username=guest", "password="]
        if drive.get("version"):
            o.append(f"vers={drive['version']}")
        return {"type": "cifs", "device": f"//{drive['host']}/{drive['share']}", "o": ",".join(o)}
    if drive["kind"] == "nfs":
        return {"type": "nfs", "device": f":{drive['share']}", "o": f"addr={drive['host']},rw,hard,noatime,nfsvers={drive.get('version') or 4}{',nolock' if drive.get('version') == '3' else ''}"}
    kind = {"ntfs": "ntfs3"}.get(drive["system"], drive["system"])
    o = f"uid={who},gid={group},umask=0002" if kind in ("ntfs3", "exfat", "vfat") else "noatime" + (",degraded" if drive.get("degraded") else "")
    return {"type": kind, "device": f"/dev/disk/by-uuid/{drive['uuid']}", "o": o}


def volume_name(drive_id, wanted):
    """A volume can't change, so other settings mean another volume."""
    return f"oneclickarr-drive-{drive_id}-{hashlib.sha256(repr(sorted(wanted.items())).encode()).hexdigest()[:8]}"


def explain(text, drive):
    """Docker's complaint about a drive, in words that help."""
    low = text.lower()
    name = drive.get("host") or drive.get("name", "This drive")
    if "permission denied" in low or "logon failure" in low:
        return f"{name} did not accept the name and password, or this user may not open the folder." if drive["kind"] == "smb" else f"{name} does not let this computer in. Allow this computer's address in the NFS settings of that folder on the NAS."
    if "no such file" in low or "not found" in low or "does not exist" in low:
        return f"{name} has no folder with this name, or the drive is not connected."
    if any(w in low for w in ("no route", "timed out", "refused", "host is down", "unreachable")):
        return f"{name} does not answer. Is it switched on, and on the same network?"
    if "needed shared library" in low:  # Ubuntu for rented and virtual computers leaves out the letters that SMB needs
        return "This Linux is a small one that lacks a part for this kind of folder. Open a terminal on the server, type  sudo apt install linux-modules-extra-$(uname -r)  and try again. Or pick NFS, if your NAS has it."
    if "already mounted" in low or "resource busy" in low:
        return f"The desktop of this computer has {name} open. Close it there (Unmount, without unplugging it) and try again."
    if any(w in low for w in ("no such device", "unknown filesystem", "not supported", "protocol")):
        return "This computer or the NAS does not speak this kind of connection. Try the other kind (SMB or NFS)."
    return f"The drive could not be connected. Docker said: {text[-240:]}"


# ---- What is inside this computer ----

def _udev(number, links=False):
    """What the system knows about a disk. links: only the other names it has below /dev."""
    try:
        with open(f"{HOST}/run/udev/data/b{number}", encoding="utf-8", errors="replace") as f:
            if links:
                return {line[2:].strip() for line in f if line.startswith("S:")}
            return dict(line[2:].rstrip("\n").split("=", 1) for line in f if line.startswith("E:") and "=" in line)
    except OSError:
        return {}


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def present():
    """The ids of all disks that are plugged in."""
    return {_udev(_read(f"{at}/dev")).get("ID_FS_UUID") for at in glob.glob("/sys/class/block/*") if rooted(os.path.basename(at))} - {None}


def rooted(name, top="/sys/class/block"):
    """A group of disks (LVM) stays in the list after its disks were pulled out. Is there still enough below it?"""
    at = f"{top}/{name}"
    if not name.startswith("dm-"):
        return os.path.exists(at)
    try:
        below = os.listdir(f"{at}/slaves")
    except OSError:
        return False
    alive = {b: rooted(b, top) for b in below}
    images = {b: ok for b, ok in alive.items() if re.search(r"_[rm]image_\d+$", _read(f"{top}/{b}/dm/name"))}
    if not images:
        return all(alive.values())
    level = next((text.split()[0] for n, text in mapped if n == _read(f"{at}/dm/name")), "")
    may = 1 if re.match(r"raid(4|5|10)", level) else 2 if level.startswith("raid6") else 0 if level.startswith("raid0") else len(images) - 1  # else a mirror
    return sum(not ok for ok in images.values()) <= may


def spare(mounted, least=8e9):
    """Disks and arrays with files on them that this computer has not opened. mounted: the numbers (8:1) of those it has. least: a smaller one is not worth offering."""
    out = []
    for at in sorted(glob.glob("/sys/class/block/*")):
        name, number = os.path.basename(at), _read(f"{at}/dev")
        group = _read(f"{at}/dm/name")
        used = os.listdir(f"{at}/holders") if os.path.isdir(f"{at}/holders") else []  # part of an array, or locked
        if number in mounted or used or name.startswith(("loop", "ram", "zram", "sr")):
            continue
        about = _udev(number)
        size = int(_read(f"{at}/size") or 0) * 512
        if about.get("ID_FS_TYPE") not in LOCAL or not re.fullmatch(r"[A-Za-z0-9-]{4,64}", about.get("ID_FS_UUID", "")) or size < least or about.get("ID_PART_ENTRY_TYPE", "").startswith(("c12a7328", "0xef")) or about.get("ID_FS_LABEL", "").lower() in ("recovery", "system reserved"):
            continue
        twin = next((d for d in out if d["uuid"] == about["ID_FS_UUID"]), None)
        if twin:  # several disks that work together have one name
            twin["disks"], twin["size"] = twin["disks"] + 1, twin["size"] + size
            continue
        out.append({"disks": 1, "half": about.get("ID_BTRFS_READY") == "0", "each": size, "uuid": about["ID_FS_UUID"], "system": about["ID_FS_TYPE"], "size": size, "name": re.sub(r"[^\w .-]", " ", about.get("ID_FS_LABEL") or about.get("ID_MODEL", "").replace("_", " ")).strip()[:40] or "Disk", "usb": about.get("ID_BUS") == "usb", "raid": name.startswith("md"), "lvm": group if _read(f"{at}/dm/uuid").startswith("LVM-") and re.fullmatch(r"[A-Za-z0-9_.+-]{3,120}", group) else None})
    return out


def arrays(mdstat, pools):
    """RAID arrays and their health. mdstat: the text of /proc/mdstat. pools: {name: state} of ZFS."""
    if re.search(r"^mdState=", mdstat, re.M):  # Unraid writes its own
        return unraid(mdstat) + arrays("", pools)
    out = []
    for name, state, level, rest in re.findall(r"^(md\w+) : (\w+)(?: \([\w-]+\))?(?: (raid\d+|linear))?((?:.*\n)(?:[ \t]+.*\n?)*)", mdstat, re.M):
        disks = re.search(r"\[(\d+)/(\d+)\] \[([U_]+)\]", rest)
        busy = re.search(r"(recovery|resync|reshape|check)\s*=\s*([\d.]+)%", rest)
        want, there = (int(disks[1]), int(disks[2])) if disks else (0, 0)
        failed = len(re.findall(r"\(F\)", rest))
        members = len(re.findall(r"\b\w+\[\d+\](?!\([FS]\))", rest.split("\n")[0]))
        filling = bool(busy) and busy[1] == "recovery" and members >= want > 0  # a new array, or a new disk that is being filled. Nothing is broken
        bad = state != "active" or failed > 0 or there < want and not filling
        out.append({"name": name, "kind": level.upper().replace("RAID", "RAID ") if level else "Array", "disks": want, "working": there, "bad": bad, "safe": level not in ("raid0", "linear"), "busy": {"recovery": "Rebuilding", "resync": "Syncing", "reshape": "Changing", "check": "Checking"}[busy[1]] if busy else None, "percent": float(busy[2]) if busy else None})
    return out + [{"name": n, "kind": "ZFS pool", "disks": 0, "working": 0, "bad": s != "ONLINE", "busy": None, "percent": None} for n, s in sorted(pools.items())]


def unraid(text):
    """Unraid's array. Its driver tells names and numbers: mdState=STARTED, mdNumDisabled=1 …"""
    said = dict(re.findall(r"^(\w+(?:\.\d+)?)=(.*)$", text, re.M))
    count = lambda key: int(said.get(key) or 0) if re.fullmatch(r"\d+", said.get(key) or "0") else 0  # noqa: E731
    if said.get("mdState") != "STARTED":  # stopped by the person, on Unraid's own page
        return []
    disks = [k for k, v in said.items() if re.fullmatch(r"rdevStatus\.\d+", k) and v not in ("DISK_NP", "DISK_NP_DSBL", "")]
    lost = count("mdNumDisabled") + count("mdNumInvalid") * (not count("mdNumDisabled")) + count("mdNumMissing")
    whole, at = count("mdResync"), count("mdResyncPos")
    return [{"name": "Unraid array", "kind": "Unraid", "disks": len(disks), "working": max(0, len(disks) - lost), "bad": lost > 0, "busy": "Checking" if whole and at else None, "percent": 100 * at / whole if whole and at else None}]


LEVELS = {"raid0": "RAID 0", "raid1": "mirror", "raid1c3": "mirror of 3", "raid1c4": "mirror of 4", "raid10": "RAID 10", "raid5": "RAID 5", "raid6": "RAID 6", "single": "one big place", "dup": "one big place"}


def btrfs(top="/sys/fs/btrfs"):
    """Drives made of several disks with btrfs. The kernel tells for each disk whether it is there."""
    out = []
    for at in sorted(glob.glob(f"{top}/*-*-*-*-*")):
        lost = [_read(f) for f in glob.glob(f"{at}/devinfo/*/missing")]
        if len(lost) < 2:
            continue
        level = next((os.path.basename(p) for p in sorted(glob.glob(f"{at}/allocation/data/*/")) for p in [p.rstrip("/")] if os.path.basename(p) in LEVELS), "single")
        there = [p for p in glob.glob(f"{at}/devices/*") if os.path.exists(f"/sys/class/block/{os.path.basename(p)}")]  # one that was unplugged a moment ago does not count as missing yet
        gone = max(sum(x == "1" for x in lost), len(lost) - len(there) if top.startswith("/sys") else 0)
        busy = _read(f"{at}/exclusive_operation")
        out.append({"name": _read(f"{at}/label") or f"Disks {os.path.basename(at)[:4]}", "uuid": os.path.basename(at), "kind": f"btrfs, {LEVELS[level]}", "disks": len(lost), "working": len(lost) - gone, "bad": gone > 0, "safe": level not in ("raid0", "single", "dup"),
                    "busy": {"device replace": "Rebuilding", "balance": "Sorting", "device add": "Changing", "device remove": "Changing"}.get(busy), "percent": None})
    return out


def bcachefs(top="/sys/fs/bcachefs"):
    out = []
    for at in sorted(glob.glob(f"{top}/*-*-*-*-*")):
        states = [_read(f) for f in glob.glob(f"{at}/dev-*/state")]
        if len(states) > 1:
            gone = sum(bool(re.search(r"\[?failed\]?", s)) and "[" not in s or "[failed]" in s for s in states)
            out.append({"name": _read(f"{at}/label") or f"Disks {os.path.basename(at)[:4]}", "kind": "bcachefs", "disks": len(states), "working": len(states) - gone, "bad": gone > 0, "busy": None, "percent": None})
    return out


def mergerfs(mounts, table):
    """Folders of several disks shown as one. mounts: /proc/1/mountinfo, table: /etc/fstab, which says which disks belong there."""
    here, out = {}, []
    plain = lambda t: re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), t)  # noqa: E731
    for line in mounts.splitlines():
        left, _, right = line.partition(" - ")
        if right:
            here[plain(left.split()[4])] = right.split()[:2]
    wanted = {plain(x.split()[1]): plain(x.split()[0]) for x in table.splitlines() if len(x.split()) > 2 and not x.lstrip().startswith("#")}
    for at, (kind, source) in here.items():
        if kind not in ("fuse.mergerfs", "mergerfs"):
            continue
        parts = [p.lstrip("+-").split("=")[0] for p in plain(wanted[at] if at in wanted and "/" in wanted[at] else source).split(":")]
        tops, gone = set(), set()
        for p in parts:
            star = re.sub(r"/?[^/]*[*?\[].*$", "", p)  # /mnt/disk* means every disk there
            for w in wanted:
                if w not in ("/", at) and (p == w or p.startswith(w + "/") or star != p and w.startswith(star + "/")):
                    (tops if w in here else gone).add(w)
        out.append({"name": at, "kind": "mergerfs", "disks": len(tops | gone), "working": len(tops), "bad": bool(gone), "safe": False, "busy": None, "percent": None})
    return out


def lvm(rows):
    """RAID made with LVM. rows: [[name, status]] of the device mapper, see boxes.py. "raid1 2 AA 4096/4096 idle 0": a letter for each disk, D is a dead one."""
    out = []
    for name, text in rows:
        got = re.match(r"(raid\w+) (\d+) ([AaD-]+) (\d+)/(\d+) (\w+)", text)
        if got:
            dead = got[3].count("D")
            busy = {"resync": "Syncing", "recover": "Rebuilding", "check": "Checking", "repair": "Repairing", "reshape": "Changing"}.get(got[6])
            out.append({"name": name.replace("--", "\0").replace("-", "/").replace("\0", "-"), "kind": f"LVM {got[1].split('_')[0].upper().replace('RAID', 'RAID ')}", "disks": int(got[2]), "working": int(got[2]) - dead, "bad": dead > 0, "busy": busy, "percent": 100 * int(got[4]) / max(1, int(got[5])) if busy else None})
    return out


mapped = []  # what the device mapper said last, see boxes.py


def raid():
    from . import outside
    pools = {p.split("/")[-2]: _read(p) for p in glob.glob(f"{HOST}/proc/spl/kstat/zfs/*/state")}
    mounts = _read(f"{HOST}/proc/1/mountinfo")
    rows = arrays(_read(f"{HOST}/proc/mdstat") + "\n", pools)
    for r in rows:  # by the name the person gave it, such as Media, and not md127
        label = _udev(_read(f"/sys/class/block/{r['name']}/dev")).get("ID_FS_LABEL") if r["name"].startswith("md") else None
        if label and not any(x["name"] == label for x in rows):
            r["name"] = label
    return rows + btrfs() + bcachefs() + (mergerfs(mounts, _read(f"{HOST}/etc/fstab")) if "mergerfs" in mounts else []) + lvm(mapped) + outside.disks()
