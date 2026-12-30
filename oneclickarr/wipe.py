"""Wiping disks, and making them work together. Everything that can erase something is in this file.

The rules, which every line in here has to keep:
1. It never happens by itself. A person picks each disk, sees what is on it, reads the warning and types the password.
2. A disk that something uses is never wiped: the system, another system, an open array or pool, an app, a program, or a line in fstab.
   What can't be told for sure counts as "in use".
3. What was picked is what is wiped. The disk has to be the very one that was looked at, with the same things on it, up to the last moment.
4. All disks pass every check before the first one is touched.
"""
import contextlib
import glob
import hashlib
import json
import logging
import os
import sys
import time

from . import boxes, engine
from .drives import No, _read, _udev

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
DESKTOP = ("/media/", "/run/media/")  # where a desktop opens a USB disk by itself
SYSTEMS = {  # parts that only a disk with a system on it has
    "21686148-6449-6e6f-744e-656564454649", "c12a7328-f81f-11d2-ba4b-00a0c93ec93b", "0xef", "4f68bce3-e8cd-4db1-96e7-fbcaf984b709", "44479540-f297-41b2-9af7-d131d5f0458a", "b921b045-1df0-41c3-af44-4c6f280d3fae", "69dad710-2ce4-4e3c-b16c-21a1d49abed3",
}
# How a file system is opened so that not even its journal is written
QUIET = {"ext2": "ro", "ext3": "ro,noload", "ext4": "ro,noload", "xfs": "ro,norecovery,nouuid", "btrfs": "ro,rescue=nologreplay", "ntfs": "ro", "exfat": "ro", "vfat": "ro"}

# $1: "wipe" or "keep" for each disk, then what it has to be. Every disk is checked before the first one is written to.
# wipefs opens a disk only when nobody else has it open, and is never told to go ahead anyway
WIPE = r"""set -eu
say() { echo "STOP $1"; exit 9; }
for x in "$@"; do
  d="/dev/${x%%=*}"; rest="${x#*=}"; size="${rest%%:*}"; id="${rest#*:}"
  [ "$(blockdev --getsize64 "$d")" = "$size" ] || say "$d is another disk than a moment ago"
  [ "$(blockdev --getro "$d")" = 0 ] || say "$d can only be read"
  now=$(blkid -p -o export "$d" 2>/dev/null | sed -n 's/^\(UUID\|PTUUID\)=//p' | head -1)
  [ "$now" = "$id" ] || say "$d has something else on it than a moment ago"
  wipefs -n "$d" >/dev/null 2>&1 || say "$d is in use"
done
for x in "$@"; do
  d="/dev/${x%%=*}"
  wipefs -a -q "$d" || say "$d is in use"
  size=$(blockdev --getsize64 "$d")
  head -c 67108864 /dev/zero | dd of="$d" bs=1M iflag=fullblock conv=notrunc,fsync status=none
  head -c 67108864 /dev/zero | dd of="$d" bs=1M iflag=fullblock oflag=seek_bytes seek=$((size - 67108864)) conv=notrunc,fsync status=none
  blockdev --rereadpt "$d" 2>/dev/null || true
done
echo WIPED
"""


def every_mount():
    """[(number, where, what)] of everything this computer has open, also when one disk is open in two places."""
    out = []
    for line in _read(f"{HOST}/proc/1/mountinfo").splitlines():
        left, _, right = line.partition(" - ")
        if right:
            out.append((left.split()[2], left.split()[4].replace("\\040", " "), right.split()[1].replace("\\040", " ")))
    return out


def in_table(disk):
    """Does the computer open one of these by itself when it starts? Without it, it might not start any more."""
    known = set()
    for n, m in disk["marks"].items():
        for link in _udev(_read(f"/sys/class/block/{n}/dev"), links=True):
            known |= {f"/dev/{link}"}
        about = _udev(_read(f"/sys/class/block/{n}/dev"))
        known |= {f"/dev/{n}", f"UUID={m['uuid']}", f"LABEL={m['label']}", f"PARTUUID={about.get('ID_PART_ENTRY_UUID', '')}", f"PARTLABEL={about.get('ID_PART_ENTRY_NAME', '')}"}
    known -= {"UUID=", "LABEL=", "PARTUUID=", "PARTLABEL="}
    lines = [x.split() for x in (_read(f"{HOST}/etc/fstab") + "\n" + _read(f"{HOST}/etc/crypttab")).splitlines() if x.strip() and not x.lstrip().startswith("#")]
    return any(word.replace('"', "") in known for x in lines for word in x[:2])


def print_of(disk):
    """What a disk is and what is on it, as one short word. It changes as soon as anything about that does."""
    return hashlib.sha256(json.dumps([disk["id"], disk["size"], sorted((n, m["type"], m["uuid"], m["label"], m["table"], m["kind"], m.get("tid", "")) for n, m in ((k[len(disk["name"]):], v) for k, v in disk["marks"].items()))]).encode()).hexdigest()[:24]


class Wipe:
    def keeps(self, d):
        """Why a disk may not be wiped. None when it may."""
        names = [d["name"], *d["parts"]]
        numbers = {_read(f"/sys/class/block/{n}/dev") for n in names}
        if self.nas_system():
            return f"{self.nas_system()} looks after the disks here."
        if not all(m["known"] for m in d["marks"].values()):
            return "This computer could not tell what is on it."
        if d["locked"]:
            return "It is locked against writing."
        if {m["uuid"] for m in d["marks"].values() if m["uuid"]} & {x.get("uuid") for x in self.state.get("drives", {}).values()}:
            return "It is connected to OneClickarr. Disconnect it first, on the page Files."
        if d["used"]:
            return "It works together with other disks right now."
        spots = [w for n, w, what in every_mount() if n in numbers or any(os.path.basename(os.path.realpath(HOST + p)) in names for p in what.split(":") if p.startswith("/dev/"))]
        if any(not (w + "/").startswith(DESKTOP) for w in spots) or d["open"] and not spots:
            return "This computer uses it" + (f" ({next(w for w in spots if not (w + '/').startswith(DESKTOP))})." if spots else ".")
        for c in engine.recent():
            if any(str(m.get("Source") or "").startswith(tuple(spots)) for m in c.get("Mounts") or []) if spots else False:
                return f"The app {(c.get('Names') or ['?'])[0].strip('/')} uses it."
        if in_table(d):
            return "This computer opens it by itself every time it starts."
        if not d["usb"] and any(m["kind"] in SYSTEMS for m in d["marks"].values()):
            return "It is inside the computer and has a system on it."
        return None

    def to_wipe(self, picked, seals=None):
        """The disks the person means, each one still what it was when they looked at it."""
        all_, out = boxes.whole_disks(), []
        if not isinstance(picked, list) or not picked or len(picked) > 24 or len({str(i) for i in picked}) != len(picked):
            raise No("Pick the disks first.")
        for i in picked:
            found = [d for d in all_ if d["id"] == i]
            if len(found) != 1:
                raise No("One of these disks is not there any more. Look again.")
            why = self.keeps(found[0])
            if why:
                raise No(f"{found[0]['model'] or 'This disk'} can't be wiped. {why}")
            if seals is not None and (not isinstance(seals, dict) or seals.get(i) != print_of(found[0])):
                raise No(f"{found[0]['model'] or 'A disk'} changed since you looked at it. Nothing was wiped. Look at it again.")
            out.append(found[0])
        return out

    def disk_inside(self, ask_):
        """What is on a disk, for the warning. It is opened so that not even its journal is written."""
        d = self.to_wipe([ask_.get("disk")])[0]
        found, system, unread = [], False, False
        for n, m in d["marks"].items():
            if m["type"] not in QUIET:
                unread = unread or bool(m["type"])
                continue
            size = int(_read(f"/sys/class/block/{n}/size") or 0) * 512
            if m["kind"] in SYSTEMS and size < 3e9:
                continue
            at = next((w for number, w, _ in every_mount() if number == _read(f"/sys/class/block/{n}/dev")), None)
            name = f"oneclickarr-peek-{n}"
            engine.command(["volume", "rm", "-f", name])
            if at:
                mount = ["-v", f"{at}:/x:ro"]
            else:
                kind = "ntfs3" if m["type"] == "ntfs" else m["type"]
                engine.command(["volume", "create", "--driver", "local", "--opt", f"type={kind}", "--opt", f"device=/dev/{n}", "--opt", f"o={QUIET[m['type']]}", name])
                mount = ["--mount", f"type=volume,src={name},dst=/x,volume-nocopy,readonly"]
            worked, text = engine.command(["run", "--rm", "--network", "none", "--read-only", *mount, "--entrypoint", "python3", os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "-m", "oneclickarr.wipe", "inside"], timeout=60)
            engine.command(["volume", "rm", "-f", name])
            try:
                said = json.loads(text.splitlines()[-1]) if worked else None
            except (ValueError, IndexError):
                said = None
            if said is None:
                unread = True
                continue
            system = system or said["system"]
            found.append({"name": m["label"] or None, **{k: said[k] for k in ("used", "names", "more")}})
        if system and not d["usb"]:
            raise No("It is inside the computer and has a system on it, so it can't be wiped here.")
        kind = boxes.kind_of(d)
        group = bool(kind) or any(m["kind"] in (boxes.WINDOWS_POOL, boxes.APPLE_RAID) or m["type"].endswith("_member") for m in d["marks"].values()) or any(x["disks"] > 1 or x["half"] for x in self.spare_disks() if x["uuid"] in {m["uuid"] for m in d["marks"].values()})
        return {"found": found, "system": system, "unread": unread, "group": group, "empty": boxes.looks_empty(d), "seal": print_of(d)}

    def disk_wipe(self, ask_):
        """Wipes what the person picked, and prepares it in the way they chose."""
        if ask_.get("sure") is not True:
            raise No("Type your password first.")
        way, name = self.wanted(ask_)
        if not isinstance(ask_.get("seals"), dict):  # what the person saw on each disk
            raise No("Look at what is on the disks first.")
        disks = self.to_wipe(ask_.get("disks"), ask_["seals"])
        self.fits_way(disks, way, ask_)
        return {"job": self.queue(f"Preparing {name}", lambda job: self.do_wipe(job, [d["id"] for d in disks], ask_["seals"], way, name))}

    def do_wipe(self, job, ids, seals, way, name):
        self.tools_for(job, way)
        self.step(job, "Making sure that nothing uses " + ("the disk" if len(ids) == 1 else "the disks"))
        disks = self.to_wipe(ids, seals)
        names = {n for d in disks for n in (d["name"], *d["parts"])}
        for number, where, _ in every_mount():
            if number in {_read(f"/sys/class/block/{n}/dev") for n in names} and (where + "/").startswith(DESKTOP):  # what the desktop opened. Not when a program has something open there
                worked, _ = engine.command(["run", "--rm", "--privileged", "--pid", "host", "--network", "none", "--entrypoint", "nsenter", os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "-t", "1", "-m", "--", "umount", where], timeout=120)
                if not worked:
                    raise No("The desktop of this computer still has something on it open. Close its windows and the files from it, then try again. Nothing was wiped.")
        holders = self.held(names)
        if holders:
            raise No(f"The program {holders[0]} uses one of these disks. Close it, then try again. Nothing was wiped.")
        disks = self.to_wipe(ids, seals)  # the very last look
        if any(d["open"] for d in disks):
            raise No("One of the disks was opened again. Nothing was wiped.")
        self.step(job, "Wiping " + ("the disk" if len(disks) == 1 else f"{len(disks)} disks"))
        what = [f"{d['name']}={d['size']}:{d['marks'][d['name']]['uuid'] or d['marks'][d['name']]['tid']}" for d in disks]
        flags = [x for d in disks for x in ("--device", f"/dev/{d['name']}:/dev/{d['name']}:rw")]
        worked, text = engine.command(["run", "--rm", "--network", "none", *flags, "--entrypoint", "bash", boxes.TOOLS, "-c", WIPE, "wipe", *what], timeout=1800)
        if "STOP" in text:
            log.warning("Not wiped: %s", text[-300:])
            raise No("One of the disks changed or is in use, so nothing was wiped.")
        if not worked or "WIPED" not in text:
            log.warning("Wiping failed: %s", text[-600:])
            raise No(f"Wiping did not work: {self.last_line(text) or 'no answer'}. Take these disks out, plug them in again and try once more.")
        self.tell_system([d["name"] for d in disks])
        end, now = time.time() + 30, []
        while time.time() < end:  # until the computer has noticed
            now = [d for d in boxes.whole_disks() if d["id"] in ids]
            if len(now) == len(ids) and all(boxes.looks_empty(d) for d in now):
                break
            time.sleep(1)
        self.make_places(job, self.these_disks(ids), way, name)

    @staticmethod
    def held(names):
        """Programs that have one of these disks open directly, such as a virtual computer."""
        worked, text = engine.command(["run", "--rm", "--privileged", "--pid", "host", "--network", "none", "--entrypoint", "python3", os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "-m", "oneclickarr.wipe", "held", *sorted(names)], timeout=60)
        try:
            return json.loads(text.splitlines()[-1]) if worked else ["that could not be checked"]
        except (ValueError, IndexError):
            return ["that could not be checked"]


def inside(top="/x"):
    """The names at the top of a disk, and how full it is."""
    names, more = [], 0
    for one in sorted(os.scandir(top), key=lambda e: e.name.lower()):
        if one.name in ("lost+found", "$RECYCLE.BIN", "System Volume Information", ".Trash-1000", ".Spotlight-V100", ".fseventsd", ".Trashes"):
            continue
        if len(names) < 8:
            names.append(one.name[:60])
        else:
            more += 1
    room = os.statvfs(top)
    system = any(os.path.lexists(f"{top}/{p}") for p in ("etc/os-release", "Windows/System32", "etc/fstab", "@/etc/fstab", "root/etc/fstab", "nix/store", "System/Library"))
    return {"names": names, "more": more, "used": (room.f_blocks - room.f_bfree) * room.f_frsize, "system": system}


def holders(names, proc="/proc"):
    """Programs of the whole computer that have a disk open."""
    want, out = {f"/dev/{n}" for n in names}, []
    for at in glob.glob(f"{proc}/[0-9]*/fd/*"):
        with contextlib.suppress(OSError):
            if os.readlink(at) in want:
                out.append(_read(f"{at.split('/fd/')[0]}/comm") or "?")
    return sorted({o for o in out if o not in ("systemd-udevd", "(udev-worker)", "udisksd", "smartd")})


def main():
    if sys.argv[1] == "inside":
        print(json.dumps(inside()))
    elif sys.argv[1] == "held":
        print(json.dumps(holders(sys.argv[2:])))


if __name__ == "__main__":
    main()
