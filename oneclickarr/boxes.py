"""Disks that are plugged in, above all boxes with several of them on one USB cable (DAS).

The rules, which every line in here has to keep (wiping, which a person has to ask for, is in wipe.py and has rules of its own):
1. A disk with anything on it is never written to by this file, and never combined with another. It is opened the way it is, or not at all.
2. Only a disk that is proven to be empty can be prepared: no partitions, no mark of any file system or array, and zeros in every place that is
   looked at. The proof is made while the disk is handed over so that it can't be written to, and is repeated right before preparing it.
3. What can't be told for sure counts as "has something on it".
4. Nothing is repaired here. mkfs is never told to go ahead anyway (-f, -F).
"""
import contextlib
import fcntl
import glob
import json
import logging
import os
import re
import struct
import sys
import time

from . import drives, engine
from .drives import No, _read, _udev

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
TOOLS = "oneclickarr-disks:1"  # Ubuntu with the program that makes btrfs, made when somebody prepares disks for the first time
EDGE, PIECE, LOOK, SPOTS = 64 << 20, 1 << 20, 1 << 18, 3000
# What a disk can have on it that Linux does not simply open, in the words of udev, and what to say about it
SPECIAL = {
    "linux_raid_member": "It is part of a RAID that Linux made (mdadm), which is not open on this computer.",
    "zfs_member": "It is part of a ZFS pool, which is not open on this computer.",
    "LVM2_member": "It belongs to a group of disks made with LVM, which is not open on this computer.",
    "ldm": "It is part of a RAID that Windows made (dynamic disks), which is not open on this computer.",
    "crypto_LUKS": "It is locked with a password (LUKS). Open it with your system first, then pick its folder.",
    "BitLocker": "It is locked with BitLocker from Windows. Open it on Windows and switch BitLocker off, or keep it for Windows.",
    "apfs": "It was made by a Mac (APFS), which Linux can't write to. Copy what is on it with the Mac.",
    "hfsplus": "It was made by a Mac (HFS+), which Linux can't write to safely. Copy what is on it with the Mac.",
    "ReFS": "It was made by Windows Server (ReFS), which Linux can't read.",
    "ddf_raid_member": "It is part of a RAID that a RAID card made, which is not open on this computer.", "isw_raid_member": "It is part of a RAID that the board of a computer made (Intel), which is not open on this computer.",
    "bcache": "It works together with another disk (bcache). Your system has to open it.", "drbd": "It works together with another computer (DRBD).", "ceph_bluestore": "It is part of a Ceph storage.",
}
WINDOWS_POOL = "e75caf8f-f680-4cee-afa3-b001e56efc2d"  # Storage Spaces
DYNAMIC = ("af9b60a0-1431-4f62-bc68-3311714a69ad", "5808c8aa-7e8f-42e0-85d2-e1e90434cfb3", "0x42")
BOARDS = ("nvidia", "promise", "silicon", "via", "adaptec", "highpoint", "jmicron", "lsi", "hpt")  # …_raid_member, made by the boards of older computers
# The program that opens a kind of RAID: {kind: (program, how to open what is there)}. Never with a word that would force something: half an array stays closed
OPENS = {
    "linux_raid_member": ("mdadm", "mdadm --assemble --scan --no-degraded"), "ddf_raid_member": ("mdadm", "mdadm --assemble --scan --no-degraded"), "isw_raid_member": ("mdadm", "mdadm --assemble --scan --no-degraded"),
    "LVM2_member": ("lvm2", "vgchange -ay --activationmode complete"), "zfs_member": ("zfs", "modprobe zfs && zpool import -a"), "ldm": ("ldmtool", "ldmtool create all && { systemctl enable ldmtool.service 2>/dev/null || true; }"), "board": ("dmraid", "dmraid -ay"),
}
# How each family of Linux calls it. Missing: it is not in its own store, so nothing is offered
PACKAGES = {"apt-get": {"mdadm": "mdadm", "lvm2": "lvm2", "zfs": "zfsutils-linux", "ldmtool": "ldmtool", "dmraid": "dmraid"}, "dnf": {"mdadm": "mdadm", "lvm2": "lvm2", "ldmtool": "libldm", "dmraid": "dmraid"}, "pacman": {"mdadm": "mdadm", "lvm2": "lvm2"}, "zypper": {"mdadm": "mdadm", "lvm2": "lvm2", "dmraid": "dmraid"}}
GETS = {"apt-get": "export DEBIAN_FRONTEND=noninteractive; apt-get -q -o DPkg::Lock::Timeout=240 update; apt-get -q -o DPkg::Lock::Timeout=240 install -y --no-install-recommends", "dnf": "dnf install -y", "pacman": "pacman -S --noconfirm --needed", "zypper": "zypper --non-interactive install --no-recommends"}
APPLE_RAID = "52414944-0000-11aa-aa11-00306543ecac"
APPLE = ("7c3457ef-0000-11aa-aa11-00306543ecac", "48465300-0000-11aa-aa11-00306543ecac")


def usb_of(at):
    """(the folder of the USB device, that of the hub it is plugged into) for a disk, from where the kernel keeps it."""
    parts = os.path.realpath(at).split("/")
    spots = [n for n, p in enumerate(parts) if re.fullmatch(r"\d+-\d+(\.\d+)*", p)]
    if not spots:
        return None, None
    own = "/".join(parts[:spots[-1] + 1])
    return own, "/".join(parts[:spots[-2] + 1]) if len(spots) > 1 else None


def marks(name):
    """What udev and the kernel say is on a disk or a part of it."""
    about = _udev(_read(f"/sys/class/block/{name}/dev"))
    return {"type": about.get("ID_FS_TYPE", ""), "uuid": about.get("ID_FS_UUID", ""), "label": about.get("ID_FS_LABEL", ""), "table": about.get("ID_PART_TABLE_TYPE", ""), "tid": about.get("ID_PART_TABLE_UUID", ""), "kind": about.get("ID_PART_ENTRY_TYPE", "").lower(), "known": bool(about)}


def busy():
    """What this computer uses right now: ({number: where it is mounted}, names of disks in arrays, locks and swap)."""
    mounted, used = {}, set()
    for line in _read(f"{HOST}/proc/1/mountinfo").splitlines():
        left, _, right = line.partition(" - ")
        if right:
            mounted.setdefault(left.split()[2], left.split()[4].replace("\\040", " "))
            for source in (s for s in right.split()[1].split(":") if s.startswith("/dev/")):  # btrfs has a number of its own, so its disks are known by their name
                mounted.setdefault(_read(f"/sys/class/block/{os.path.basename(os.path.realpath(HOST + source))}/dev") or source, left.split()[4].replace("\\040", " "))
    for line in _read(f"{HOST}/proc/swaps").splitlines()[1:]:
        used.add(os.path.basename(line.split()[0]))
    used |= set(re.findall(r"\b((?:sd|nvme|vd|hd|xvd|mmcblk)\w+)\[\d+\]", _read(f"{HOST}/proc/mdstat")))
    for at in glob.glob("/sys/class/block/*/slaves/*"):
        used.add(os.path.basename(at))
    for at in glob.glob("/sys/fs/btrfs/*/devices/*"):  # also those that are not in the list of mounts
        name = os.path.basename(at)
        mounted.setdefault(_read(f"/sys/class/block/{name}/dev"), "")
    return mounted, used


def whole_disks():
    """Every disk of this computer with what can be told without touching it. Those that the system itself runs from are left out."""
    mounted, used = busy()
    out = []
    for at in sorted(glob.glob("/sys/class/block/*")):
        name = os.path.basename(at)
        if os.path.exists(f"{at}/partition") or re.match(r"(loop|ram|zram|sr|fd|md|dm-|nbd|zd|mtd)", name) or not os.path.isdir(f"{at}/device"):
            continue
        size, number = int(_read(f"{at}/size") or 0) * 512, _read(f"{at}/dev")
        if size < 1e9:  # a card reader without a card
            continue
        parts = [os.path.basename(p) for p in sorted(glob.glob(f"{at}/{name}*")) if os.path.exists(f"{p}/partition")]
        everything = [name, *parts]
        if any(m["type"] == "zfs_member" and os.path.isdir(f"/proc/spl/kstat/zfs/{m['label'] or '?'}") for m in map(marks, everything)):  # ZFS tells nobody which disks it has open
            used.add(name)
        spots = [mounted[_read(f"/sys/class/block/{n}/dev")] for n in everything if _read(f"/sys/class/block/{n}/dev") in mounted]
        if any(s in ("/", "/usr", "/boot", "/boot/efi", "/var", "/home", "/nix/store", "/etc") for s in spots):
            continue
        usb, hub = usb_of(at)
        about = _udev(number)
        model = " ".join((about.get("ID_MODEL", "") or _read(f"{at}/device/model")).replace("_", " ").split())
        serial = about.get("ID_SERIAL_SHORT", "")
        out.append({"id": f"{serial or 'none'}:{size}:{name if not serial else about.get('ID_SCSI_LUN', '') or os.path.basename(os.path.realpath(at + '/device'))[-1:]}", "name": name, "number": number, "size": size, "model": model[:40], "serial": serial, "usb": usb, "hub": hub, "parts": parts, "ssd": _read(f"{at}/queue/rotational") == "0",
                    "used": any(n in used for n in everything), "mounted": [s for s in spots if s and "/docker/volumes/" not in s], "open": bool(spots), "marks": {n: marks(n) for n in everything}, "locked": _read(f"{at}/ro") == "1"})
    return out


def looks_empty(disk):
    """Only a first look. The proof is made by prove()."""
    own = disk["marks"][disk["name"]]
    return not (disk["parts"] or disk["used"] or disk["open"] or disk["locked"] or own["type"] or own["table"] or own["uuid"]) and own["known"]


def kind_of(disk):
    """The kind of RAID or group that a disk is a part of, when a program can open it."""
    for m in disk["marks"].values():
        if m["type"] in OPENS:
            return m["type"]
        if m["kind"] in DYNAMIC or m["type"] == "LDM":
            return "ldm"
        if m["type"].endswith("_raid_member") and m["type"].startswith(BOARDS):
            return "board"
    return None


def says(disk):
    """Why a disk is not simply opened, for the person. None when there is nothing to say."""
    for m in disk["marks"].values():
        if m["kind"] == WINDOWS_POOL:
            return "It is part of a Storage Space, which only Windows can open. Connect all of its disks to a Windows computer."
        if m["kind"] == APPLE_RAID:
            return "It is part of a RAID made by a Mac, which Linux can't open. Connect all of its disks to the Mac."
        if m["type"] in SPECIAL:
            return SPECIAL[m["type"]]
        if kind_of(disk) in ("ldm", "board"):
            return SPECIAL["ldm"] if kind_of(disk) == "ldm" else "It is part of a RAID that the board of another computer made, which is not open on this computer."
        if m["kind"] in APPLE:
            return SPECIAL["apfs"]
    return None


# ---- The proof. This part runs in a container that has the disks only for reading ----

def prove(path, size, spots=SPOTS):
    """None when every place that was looked at holds only zeros. Otherwise why not."""
    zero, found = bytes(PIECE), None
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError as e:
        return f"It can't be read ({e.strerror})."
    try:
        real = os.lseek(fd, 0, os.SEEK_END)
        if real != size:
            return "It has another size than a moment ago."
        edge = min(EDGE, real // 4)
        places = {**{real * n // spots // LOOK * LOOK: LOOK for n in range(spots)}, **{at: PIECE for at in (*range(0, edge, PIECE), *range(max(0, real - edge) // PIECE * PIECE, real, PIECE))}}
        with contextlib.suppress(OSError):
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        for at in sorted(places):
            want = min(places[at], real - at)
            got = os.pread(fd, want, at)
            if len(got) != want:
                return "A part of it can't be read."
            if got != zero[:want]:
                found = "There is something on it."
                break
    except OSError as e:
        return f"A part of it can't be read ({e.strerror})."
    finally:
        os.close(fd)
    return found


def dm_rows():
    """What the device mapper says of its RAID arrays: [[name, status]]. Only asks."""
    def call(code, name=b""):
        data = bytearray(struct.pack("=3I7IQ128s129s7x", 4, 0, 0, 65536, 312, 0, 0, 0, 0, 0, 0, name, b"").ljust(65536, b"\0"))
        fcntl.ioctl(fd, 0xC1380000 | 0xFD00 | code, data)
        return data
    out = []
    with open("/dev/mapper/control", "rb") as f:
        fd = f.fileno()
        listed, at = call(2), 312
        names = []
        while struct.unpack_from("=Q", listed, at)[0]:
            step = struct.unpack_from("=I", listed, at + 8)[0]
            names.append(bytes(listed[at + 12:at + 140]).split(b"\0")[0])
            if not step:
                break
            at += step
        for name in names:
            got = call(12, name)
            start, count = struct.unpack_from("=2I", got, 16)
            if count and bytes(got[start + 24:start + 40]).split(b"\0")[0] == b"raid":
                out.append([name.decode(errors="replace"), bytes(got[start + 40:]).split(b"\0")[0].decode(errors="replace")])
    return out


# mkfs runs in the same container as the last look, right after it. $1: the way, $2: the name, then the disks
PREPARE = r"""set -eu
way="$1"; label="$2"; shift 2
for d in "$@"; do
  size=$(blockdev --getsize64 "$d")
  [ "$(blockdev --getro "$d")" = 0 ] || { echo "NOT-EMPTY $d can only be read"; exit 9; }
  [ -z "$(wipefs -n "$d" 2>&1)" ] || { echo "NOT-EMPTY $d has a mark on it"; exit 9; }
  if blkid -p "$d" >/dev/null 2>&1; then echo "NOT-EMPTY $d has something on it"; exit 9; fi
  head -c 67108864 "$d" | cmp -s -n 67108864 - /dev/zero || { echo "NOT-EMPTY $d is not empty at its start"; exit 9; }
  tail -c 67108864 "$d" | cmp -s -n 67108864 - /dev/zero || { echo "NOT-EMPTY $d is not empty at its end"; exit 9; }
done
case "$way" in
  check) exit 0 ;;
  each) n=0; for d in "$@"; do n=$((n+1)); l="$label"; [ "$#" = 1 ] || l="$label $n"; mkfs.ext4 -q -m 0 -L "$l" "$d" </dev/null; done ;;
  mirror) mkfs.btrfs -q -d raid1 -m raid1 -L "$label" "$@" ;;
  one) mkfs.btrfs -q -d single -m raid1 -L "$label" "$@" ;;
esac
sync
for d in "$@"; do blkid -p -s UUID -s TYPE -o export "$d" | tr '\n' ' '; echo; done
"""


WAYS = {"each": 1, "mirror": 2, "one": 2, "parity": 3}  # with how many disks at least


def plain(uuid):
    """mdadm and udev write the same number in two ways."""
    return re.sub(r"[^0-9a-f]", "", (uuid or "").lower())


def turned(md):
    """For an array without its disks, mdadm tells the number with the bytes of each part the other way round."""
    return "".join(bytes.fromhex(md[x:x + 8])[::-1].hex() for x in range(0, 32, 8)) if len(md or "") == 32 else ""


def mark_of(about):
    """What tells one disk from the others. All disks of an array have the same ID_FS_UUID, and one more of their own."""
    return about.get("ID_FS_UUID_SUB") or about.get("ID_FS_UUID") or ""


def next_pace(speed, limit, waited):
    """The new limit for filling a disk, in KB a second, or None to leave it. When it can't reach its limit, there is nothing left for others."""
    if limit is None or speed < 0.9 * limit:
        return max(5000, int(0.65 * speed))
    return int(1.25 * limit) if waited else None  # it may go a bit faster now and then, to find out how fast the disks are


class Boxes:
    proven = {}  # {id: (when, why it is not empty or None)}
    gone_since = {}
    paces, paced, opened = {}, 0, {}
    here_now = frozenset()

    def disk_list(self):
        """For the page: the disks that are not in use by the system, in the boxes they are in."""
        all_ = whole_disks()
        members, groups, taken = {}, [], {d.get("uuid"): i for i, d in self.state.get("drives", {}).items() if d.get("uuid")}
        openable = {d["uuid"]: d for d in self.spare_disks()}
        running = {}  # {the mark on every disk of an array: the name of the array}
        for at in glob.glob("/sys/block/md*"):
            mark = next((u for m in glob.glob(f"{at}/md/dev-*") if (u := _udev(_read(f"{m}/block/dev")).get("ID_FS_UUID"))), None)
            if mark:
                running[mark] = _udev(_read(f"{at}/dev")).get("ID_FS_LABEL") or os.path.basename(at)
        for d in all_:
            uuids = {m["uuid"] for m in d["marks"].values() if m["uuid"]}
            mine = next((taken[u] for u in uuids if u in taken), None)
            fits = [openable[u] for u in uuids if u in openable]
            state = "mine" if mine else "files" if fits else "part" if d["used"] else "open" if d["mounted"] else "empty" if looks_empty(d) else "other"
            why = None if state != "other" else says(d) or ("It is locked against writing." if d["locked"] else "Something is on it that this computer does not know. OneClickarr leaves it alone.")
            if state == "empty" and self.proven.get(d["id"], (0, None))[1]:
                state, why = "other", f"{self.proven[d['id']][1]} This computer does not know what it is, so OneClickarr leaves it alone."
            replaced = state == "other" and next((n for u, n in running.items() if u in uuids), None)
            if replaced:
                why = f"It was a disk of {replaced}, which works without it now. Keep it as it is, or wipe it and use it for something else."
            keep = self.keeps(d)
            row = {"id": d["id"], "wipe": not keep, "keep": keep, "name": d["model"] or "Disk", "size": d["size"], "ssd": d["ssd"], "state": state, "why": why, "tool": self.opener(d) if state == "other" and not replaced else None, "drive": mine, "open": [{k: f[k] for k in ("uuid", "system", "size", "name", "raid", "disks") if k in f} for f in fits], "at": d["mounted"][:1]}
            members.setdefault(self.box_key(d, all_), []).append((d, row))
        for key, rows in members.items():
            first = rows[0][0]
            at = key if key and os.path.isdir(key) else first["usb"]
            speed = int(float(_read(f"{first['usb']}/speed") or 0)) if first["usb"] else 0
            maker, product = (_read(f"{at}/manufacturer"), _read(f"{at}/product")) if at else ("", "")
            name = " ".join((product if product.lower().startswith(maker.lower()) else f"{maker} {product}").split())
            groups.append({"usb": bool(first["usb"]), "box": len(rows) > 1 and bool(first["usb"]), "name": (name or first["model"] or "Disk")[:48], "slow": 0 < speed <= 480, "disks": [r for _, r in rows]})
        return sorted(groups, key=lambda g: (not g["box"], not g["usb"], g["name"]))

    @staticmethod
    def box_key(d, all_):
        """Disks on one USB plug are one box, also when the box has a hub inside with one bridge for each disk. Inside the computer every disk stands alone."""
        if not d["usb"]:
            return d["name"]
        same = lambda x: (_read(f"{x}/idVendor"), _read(f"{x}/idProduct"))  # noqa: E731
        near = {x["usb"] for x in all_ if x["hub"] and x["hub"] == d["hub"]}
        if d["hub"] and len(near) > 1 and len({same(x) for x in near}) == 1:
            return d["hub"]
        return d["usb"]

    # ---- Preparing empty disks ----

    def these_disks(self, ids):
        """The disks the person means, as they are plugged in right now. Two that can't be told apart are refused."""
        all_, out = whole_disks(), []
        if not isinstance(ids, list) or not ids or len(ids) > 24 or len(set(ids)) != len(ids):
            raise No("Pick the disks first.")
        for i in ids:
            found = [d for d in all_ if d["id"] == i]
            if len(found) != 1:
                raise No("One of these disks is not there any more. Look again.")
            if not looks_empty(found[0]):
                raise No(f"{found[0]['model'] or 'This disk'} is not empty. OneClickarr only prepares empty disks.")
            out.append(found[0])
        return out

    def prove_empty(self, disks, tell=False):
        """Looks at the disks themselves, in a container that may not write to them. {id: why it isn't empty} with tell, otherwise it refuses."""
        flags = [x for d in disks for x in ("--device", f"/dev/{d['name']}:/dev/check-{d['name']}:r")]
        worked, text = engine.command(["run", "--rm", "-i", "--network", "none", "--read-only", *flags, "--entrypoint", "python3", os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "-m", "oneclickarr.boxes", "prove", *(f"{d['name']}={d['size']}" for d in disks)], timeout=900)
        try:
            said = json.loads(text.splitlines()[-1]) if worked else {}
        except (ValueError, IndexError):
            said = {}
        for d in disks:
            why = said.get(d["name"], "It could not be checked.")
            self.proven[d["id"]] = (time.time(), why)
            if why and not tell:
                raise No(f"{d['model'] or 'A disk'} is not empty, so it stays as it is. {why}")
        return {d["id"]: self.proven[d["id"]][1] for d in disks if self.proven[d["id"]][1]}

    def can_combine(self):
        """Does this computer know btrfs?"""
        if "btrfs" in _read(f"{HOST}/proc/filesystems").split():
            return True
        release = os.uname().release
        return any(glob.glob(f"{HOST}{top}/lib/modules/{release}/kernel/fs/btrfs/btrfs.ko*") for top in ("", "/usr")) or "/btrfs.ko" in _read(f"{HOST}/lib/modules/{release}/modules.builtin")

    def op_disks(self, ask_):
        what = ask_.get("what")
        if what == "look":
            return {"boxes": self.disk_list(), "combine": self.can_combine(), "parity": self.can_parity(), "nas": self.nas_system()}
        if what == "check":  # is it really empty?
            return {"left": self.prove_empty(self.these_disks(ask_.get("disks")), tell=True)}
        if what == "prepare":
            if ask_.get("sure") is not True:
                raise No("Type your password first.")
            return self.prepare_disks(ask_)
        if what in ("open", "eject", "again", "alone", "swap", "check_pair", "inside", "wipe"):
            what = {"check_pair": "check"}.get(what, what)
            return getattr(self, f"disk_{what}")(ask_)
        raise No("Unknown request.")

    def opener(self, disk):
        """What would open this disk: {"program", "have"}. None when this system has no such program, or a NAS looks after it."""
        kind = kind_of(disk)
        if not kind or self.nas_system() or os.path.exists(f"{HOST}/run/ostree-booted"):
            return None
        program = OPENS[kind][0]
        have = any(os.path.exists(f"{HOST}{top}/{ {'lvm2': 'vgchange', 'zfs': 'zpool'}.get(program, program) }") for top in ("/usr/sbin", "/usr/bin", "/sbin", "/bin"))
        store = next((s for s in PACKAGES if any(os.path.exists(f"{HOST}/{top}/{s}") for top in ("usr/bin", "bin"))), None)
        if not have and program not in PACKAGES.get(store, {}) or program == "zfs" and not have and "ubuntu" not in _read(f"{HOST}/etc/os-release").lower():
            return None
        return {"program": program, "have": have, "store": store}

    def disk_open(self, ask_):
        """Installs the program for a kind of RAID when it is missing, and lets it open what is there. It never starts half an array."""
        disk = next((d for d in whole_disks() if d["id"] == ask_.get("disk")), None)
        tool = disk and self.opener(disk)
        if not tool:
            raise No("This disk is not there any more, or your system has no program for it.")
        kind = kind_of(disk)

        def work(job):
            if not tool["have"]:
                self.step(job, f"Your Linux gets {tool['program']}, the program for this kind of RAID")
                worked, text = self.on_host(f"{GETS[tool['store']]} {PACKAGES[tool['store']][tool['program']]}", 900)
                if not worked:
                    raise No(f"Your Linux said: {self.last_line(text)}")
            self.step(job, "Opening the RAID the way it is")
            worked, text = self.on_host(f"{OPENS[kind][1]}; s=$?; udevadm settle -t 20 2>/dev/null; exit $s", 300)
            time.sleep(2)
            now = next((d for d in whole_disks() if d["id"] == disk["id"]), None)
            if now and not now["used"] and kind != "zfs_member" or not worked and kind == "zfs_member":
                if re.search(r"last accessed by another system|in use from other system|import -f", text):
                    raise No("This pool still belongs to the computer it was in before. If that computer is not using these disks any more, type this in a terminal: sudo zpool import -f, and the name of the pool.")
                raise No(f"It did not open, and nothing on it was changed. Are all of its disks connected? Your Linux said: {self.last_line(text) or 'nothing'}")
            self.look_mapped()
            drives_now = drives.raid()
            with self.lock:
                self.raid = drives_now
            self.changed()
        return {"job": self.queue("Opening a RAID", work)}

    def nas_system(self):
        """On a NAS its own maker looks after the disks, and two that do that get in each other's way."""
        from .patches import belongs
        return belongs() or {"windows": "Windows", "mac": "The Mac"}.get(self.outside)

    def can_parity(self):
        """Can this computer have a RAID 5? It needs mdadm of its own, so that the array opens at every start."""
        if self.nas_system() or os.path.exists(f"{HOST}/run/ostree-booted"):
            return False
        release = os.uname().release
        known = "raid5" in _read(f"{HOST}/proc/mdstat") or any(glob.glob(f"{HOST}{top}/lib/modules/{release}/kernel/drivers/md/raid456.ko*") for top in ("", "/usr"))
        return known and (self.has_mdadm() or any("mdadm" in PACKAGES[s] for s in PACKAGES if self.has_store(s)))

    @staticmethod
    def has_store(s):
        return any(os.path.exists(f"{HOST}/{top}/{s}") for top in ("usr/bin", "bin"))

    @staticmethod
    def has_mdadm():
        return any(os.path.exists(f"{HOST}{top}/mdadm") for top in ("/usr/sbin", "/usr/bin", "/sbin", "/bin"))

    def wanted(self, ask_):
        """What the disks should become, checked."""
        way, name = ask_.get("way"), " ".join(str(ask_.get("name") or "").split())
        if self.state.get("look_only"):
            raise No("“Only look for now” is on, so nothing is changed.")
        maker = self.nas_system()
        if maker:
            raise No(f"{maker} looks after the disks of this computer. Prepare them there, then their folders are here to pick.")
        if way not in WAYS:
            raise No("Pick what the disks should become.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,11}", name):
            raise No("The name has at most 12 letters, numbers, spaces and dashes.")
        return way, name

    def fits_way(self, disks, way, ask_):
        if len(disks) < WAYS[way]:
            raise No(f"For this you need at least {'two' if WAYS[way] == 2 else 'three'} disks.")
        if any(d["size"] < 1 << 30 for d in disks):
            raise No("One of these disks is too small.")
        if way in ("mirror", "one") and not self.can_combine() or way == "parity" and not self.can_parity():
            raise No("This computer can't put disks together in this way. Pick another one.")
        small, big = min(d["size"] for d in disks), max(d["size"] for d in disks)
        if (way == "parity" or way == "mirror" and len(disks) == 2) and small < 0.5 * big and not ask_.get("uneven"):
            raise No("These disks have very different sizes, and most of the bigger one would stay unused. Take similar ones, or use each on its own.")

    def prepare_disks(self, ask_):
        way, name = self.wanted(ask_)
        disks = self.these_disks(ask_.get("disks"))
        self.fits_way(disks, way, ask_)
        return {"job": self.queue(f"Preparing {name}", lambda job: self.do_prepare(job, [d["id"] for d in disks], way, name))}

    def tools_for(self, job, way):
        """Everything that is needed is here before a disk is touched."""
        if not engine.image_id(TOOLS):
            self.step(job, "Getting the program that prepares disks")
            self.make_image(TOOLS, ["btrfs-progs"])
        if way == "parity" and not self.has_mdadm():
            self.step(job, "Your Linux gets mdadm, the program for this kind of RAID")
            store = next(s for s in PACKAGES if self.has_store(s))
            worked, text = self.on_host(f"{GETS[store]} mdadm", 900)
            if not worked or not self.has_mdadm():
                raise No(f"Your Linux said: {self.last_line(text)}. Nothing was changed on the disks.")

    def do_prepare(self, job, ids, way, name):
        self.tools_for(job, way)
        self.step(job, "Making sure that the disks are empty. This takes a minute")
        self.prove_empty(self.these_disks(ids))
        self.make_places(job, self.these_disks(ids), way, name)  # looks again: a cable can be moved in a minute

    def in_tools(self, disks, script, *more, timeout=1800):
        """A program that sees only these disks."""
        flags = [x for d in disks for x in ("--device", f"/dev/{d}:/dev/{d}:rw")]
        worked, text = engine.command(["run", "--rm", "--network", "none", *flags, "--entrypoint", "bash", TOOLS, "-c", script, "prepare", *more, *(f"/dev/{d}" for d in disks)], timeout=timeout)
        if "NOT-EMPTY" in text:
            raise No("One of the disks is not empty after all, so nothing was done to any of them.")
        if not worked:
            log.warning("Preparing failed: %s", text[-600:])
            raise No(f"The disks could not be prepared: {text.strip().splitlines()[-1][:200] if text.strip() else 'no answer'}")
        return text

    def tell_system(self, names):
        """What a container writes to a disk, the computer around it does not notice by itself. It looks again when it is asked to."""
        at = " ".join(f"/sys/class/block/{n}" for n in names if re.fullmatch(r"[a-z]\w+", n))
        self.on_host(f"udevadm trigger --action=change {at}; udevadm settle -t 20", 60)

    def make_places(self, job, disks, way, name):
        """disks: proven empty, or wiped a moment ago. Makes them what the person chose, and opens the result."""
        names = [d["name"] for d in disks]
        self.step(job, "Preparing " + ("the disk" if len(disks) == 1 else f"{len(disks)} disks"))
        if way == "parity":
            self.in_tools(names, PREPARE, "check", name)
            array = self.make_array(names)
            text = self.in_tools([array], PREPARE, "each", name)
        else:
            text = self.in_tools(names, PREPARE, way, name)
        self.tell_system([array] if way == "parity" else names)
        uuids = list(dict.fromkeys(re.findall(r"\bUUID=([0-9a-fA-F-]{8,40})", text)))
        self.step(job, "Opening " + ("it" if len(uuids) == 1 else "them"))
        end = time.time() + 40
        while time.time() < end and not all(u in drives.present() for u in uuids):
            time.sleep(1)
        if way == "parity":
            self.on_host(f"echo 4096 > /sys/block/{array}/md/stripe_cache_size; echo 40000 > /sys/block/{array}/md/sync_speed_max; echo idle > /sys/block/{array}/md/sync_action", 60)
        done = []
        for n, uuid in enumerate(uuids):
            got = self.add_drive({"kind": "disk", "uuid": uuid})
            with self.lock:
                self.state["drives"][got["id"]].update(name=name if len(uuids) == 1 else f"{name} {n + 1}", made=True)
                self.save()
            done.append(got["id"])
        job["made"] = done
        self.raid = drives.raid()
        self.changed()

    def make_array(self, names):
        """A RAID 5. Filling its last disk waits until the array is prepared and open, because it would keep everything else waiting."""
        if not all(re.fullmatch(r"(sd|nvme|vd|hd|xvd|mmcblk)\w+", n) for n in names):
            raise No("These disks can't be used for this.")
        taken = set(os.listdir("/sys/block"))
        array = next(f"md{n}" for n in range(127, 60, -1) if f"md{n}" not in taken)
        worked, text = self.on_host(f"mdadm --create /dev/{array} --run --level=5 --raid-devices={len(names)} --metadata=1.2 --homehost=any --bitmap=internal " + " ".join(f"/dev/{n}" for n in names) + f" </dev/null; s=$?; echo frozen > /sys/block/{array}/md/sync_action; udevadm settle -t 20 2>/dev/null; exit $s", 300)
        if not worked:
            raise No(f"The disks could not be put together: {self.last_line(text)}")
        return array

    # ---- Coming and going ----

    def disks_mine(self):
        return {i: d for i, d in self.state.get("drives", {}).items() if d["kind"] == "disk"}

    def users_of(self, i):
        """The apps that work with a drive."""
        out = []
        for a in self.state["apps"]:
            if not self.brought(a) and any(f"oneclickarr-drive-{i}-" in str(v) or f"@{i}" in str(v) for v in self.paths_of(a)):
                out.append(a)
        return out

    def paths_of(self, a):
        """What Docker connects to an app."""
        for (app, _), c in engine.mine(engine.recent()).items():
            if app == a:
                yield from (m.get("Name") or m.get("Source") or "" for m in c.get("Mounts") or [])

    def stale(self):
        """Drives whose disk was unplugged while they were in use: the way in is still there, and leads nowhere. Also after a quick plug out and in."""
        out, mine = set(), self.disks_mine()
        several = {i for i, d in mine.items() if d.get("disks", 1) > 1}
        for i in several:  # a mirror goes on with one disk. One big place does not
            at = f"/sys/fs/btrfs/{mine[i]['uuid']}"
            if os.path.isdir(at):
                left = sum(os.path.exists(f"/sys/class/block/{os.path.basename(p)}") for p in glob.glob(f"{at}/devices/*"))
                if not left or left < mine[i]["disks"] and not glob.glob(f"{at}/allocation/data/raid1*"):
                    out.add(i)
        arrays = {i for i, d in mine.items() if d.get("array")}
        out |= {i for i in arrays if self.array_of(mine[i]["uuid"])[2]}
        for line in _read(f"{HOST}/proc/1/mountinfo").splitlines():
            m = re.search(r"/oneclickarr-drive-(\w{6})-\w+/_data ", line)
            source = line.partition(" - ")[2].split()
            if m and m[1] in mine and m[1] not in several | arrays and len(source) > 1 and source[1].startswith("/dev/"):
                real = os.path.basename(os.path.realpath(HOST + source[1]))  # dm-4 for /dev/mapper/media-films
                if not os.path.exists(f"/sys/class/block/{real}") or _udev(_read(f"/sys/class/block/{real}/dev")).get("ID_FS_UUID") not in (mine[m[1]]["uuid"], None):
                    out.add(m[1])
        return out

    @staticmethod
    def array_of(uuid):
        """(the name of the array that a drive is on, how many of its disks are missing, whether it is lost without them)."""
        for at in glob.glob("/sys/block/md*"):
            if _udev(_read(f"{at}/dev")).get("ID_FS_UUID") != uuid:
                continue
            want, level = int(_read(f"{at}/md/raid_disks") or 0), _read(f"{at}/md/level")
            there = sum("in_sync" in _read(f"{m}/state") and os.path.exists(f"{m}/block/dev") for m in glob.glob(f"{at}/md/dev-*"))
            filling = sum("spare" in _read(f"{m}/state") for m in glob.glob(f"{at}/md/dev-*")) if _read(f"{at}/md/sync_action") == "recover" else 0
            may = {"raid1": want - 1, "raid4": 1, "raid5": 1, "raid6": 2, "raid10": 1}.get(level, 0)
            return os.path.basename(at), max(0, want - there - filling), want - there > may or _read(f"{at}/md/array_state") in ("inactive", "broken", "clear")
        return None, 0, False

    def pace_arrays(self):
        """Filling a disk takes all the speed an array has, and films stop then. So it gets most of it, and leaves some. Only for arrays made here."""
        for i, d in self.disks_mine().items():
            array = d.get("array") and d.get("made") and not d.get("away") and self.array_of(d["uuid"])[0]
            if not array or not re.fullmatch(r"md\w+", array):
                continue
            at = f"/sys/block/{array}/md"
            if _read(f"{at}/sync_action") not in ("recover", "resync", "check"):
                self.paces.pop(i, None)
                continue
            speed, limit, now = _read(f"{at}/sync_speed"), _read(f"{at}/sync_speed_max"), time.time()
            if not speed.isdigit() or int(speed) < 1000:
                continue
            new = next_pace(int(speed), int(limit.split()[0]) if limit.endswith("(local)") else None, now - self.paces.get(i, 0) > 900)
            if new:
                self.paces[i] = now
                self.on_host(f"echo {new} > {at}/sync_speed_max; echo 4096 > {at}/stripe_cache_size", 60)

    @staticmethod
    def members_of(md):
        """The disks that say they belong to this array, also while it is not open."""
        found = {os.path.basename(at): _udev(_read(f"{at}/dev")) for at in glob.glob("/sys/class/block/*")}
        return sorted(n for n, u in found.items() if u.get("ID_FS_TYPE") == "linux_raid_member" and plain(u.get("ID_FS_UUID")) == md)

    def know_arrays(self, mine):
        """What an array is called inside, written down while it is open. Without it nobody could find its disks again."""
        for d in mine.values():
            name = d.get("array") and not d.get("md") and not d.get("away") and self.array_of(d["uuid"])[0]
            said = name and _udev(_read(f"/sys/block/{name}/dev"))
            if said and len(plain(said.get("MD_UUID"))) == 32:
                with self.lock:
                    d.update(md=plain(said["MD_UUID"]), of=int(_read(f"/sys/block/{name}/md/raid_disks") or 0))
                    self.save()

    def dead_arrays(self, md):
        """An array that was open while its cable was pulled stays in the list, without a single disk, and is in the way when they come back."""
        out = []
        for at in glob.glob("/sys/block/md*"):
            parts = glob.glob(f"{at}/md/dev-*")
            if parts and not any(os.path.exists(f"{p}/block/dev") for p in parts) and plain(_udev(_read(f"{at}/dev")).get("MD_UUID")) in ("", md, turned(md)):
                out.append(os.path.basename(at))
        return [n for n in out if re.fullmatch(r"md[A-Za-z0-9_]+", n)]

    @staticmethod
    def disks_below(name):
        """The marks of the disks that an array or a group of LVM is made of."""
        out, todo = set(), [name]
        while todo:
            at = f"/sys/class/block/{todo.pop()}"
            below = os.listdir(f"{at}/slaves") if os.path.isdir(f"{at}/slaves") else []
            todo += below
            if not below:
                out.add(mark_of(_udev(_read(f"{at}/dev"))))
        return sorted(out - {""})

    @staticmethod
    def still_plugged(marks):
        """Are the disks of something that was taken out still connected? Then nobody has pulled the cable yet."""
        return set(marks) <= {mark_of(_udev(_read(f"{at}/dev"))) for at in glob.glob("/sys/class/block/*")}

    def open_array(self, i):
        """Opens an array whose disks are all plugged in again. Without all of them it stays closed.

        Disks that were pulled out one after the other don't agree on when that was, and mdadm refuses. An array takes nothing any more from
        the moment too few disks are left, so nothing is lost by opening it with force, which takes the ones that left last. That is done only for
        an array that OneClickarr made, only with every disk there, and the files are looked at before anybody writes."""
        d = self.state["drives"][i]
        names = self.members_of(d.get("md")) if d.get("md") else []
        if not names or len(names) != d.get("of") or not all(re.fullmatch(r"[a-z0-9]+", n) for n in names) or self.array_of(d["uuid"])[0]:
            return False
        disks = " ".join(f"/dev/{n}" for n in names)
        # First goes what udev began with some of the disks, and could not finish
        script = "".join(f"mdadm --stop /dev/{n}; " for n in self.dead_arrays(d["md"])) + f"""udevadm settle -t 20 2>/dev/null; on() {{ case "$(cat /sys/block/md$n/md/array_state 2>/dev/null)" in ""|clear|inactive|broken) return 1 ;; esac; }}
for d in {disks}; do for h in /sys/class/block/${{d#/dev/}}/holders/md*; do [ -e "$h" ] || continue; n=${{h##*/md}}; on || mdadm --stop /dev/md$n; done; done
n=127; while [ -e /sys/block/md$n ]; do n=$((n - 1)); done
c=$(mktemp); trap 'rm -f $c' EXIT; echo 'DEVICE {disks}' > $c; echo "ARRAY /dev/md$n UUID={':'.join(d['md'][x:x + 8] for x in range(0, 32, 8))}" >> $c
mdadm --assemble --scan --no-degraded --config=$c /dev/md$n; on && exit 0; mdadm --stop /dev/md$n 2>/dev/null
"""
        if d.get("made"):
            script += f"mdadm --assemble --force --run /dev/md$n {disks}; on || {{ mdadm --stop /dev/md$n 2>/dev/null; exit 9; }}; udevadm settle -t 20 2>/dev/null; e2fsck -p /dev/md$n; [ $? -lt 4 ] || {{ mdadm --stop /dev/md$n; exit 8; }}; "
            # One that left long before the others is behind. It gets what it missed
            script += f"for d in {disks}; do ls /sys/class/block/${{d#/dev/}}/holders | grep -q . || mdadm --manage /dev/md$n --re-add $d || mdadm --manage /dev/md$n --add $d; done; true"
        else:
            script += "exit 9"
        worked, text = self.on_host(script, 600)
        log.info("%s: all of its disks are here. Opening it: %s", d["name"], "done" if worked else text[-400:])
        self.on_host("udevadm settle -t 20 2>/dev/null; true", 60)
        return worked

    def open_lvm(self, d):
        """Never with a part of its disks."""
        self.on_host(f"vgchange -ay --activationmode complete '{re.split(r'(?<!-)-(?!-)', d['lvm'])[0].replace('--', '-')}'; udevadm settle -t 20 2>/dev/null; true", 120)

    @staticmethod
    def waiting_lvm():
        """Is a disk of an LVM group plugged in that nobody has opened?"""
        return any(_udev(_read(f"{at}/dev")).get("ID_FS_TYPE") == "LVM2_member" and not os.listdir(f"{at}/holders") for at in glob.glob("/sys/class/block/*") if os.path.isdir(f"{at}/holders"))

    def close_array(self, uuid):
        """Lets go of an array whose disks are gone or are about to be taken out. It refuses by itself while somebody uses it."""
        group = next((d["lvm"] for d in self.disks_mine().values() if d["uuid"] == uuid and d.get("lvm")), None)
        if group:  # what LVM made of the disks stays behind when they are gone, and would be in the way when they come back
            return self.on_host(f"dmsetup remove --retry '{group}' && for x in $(dmsetup ls 2>/dev/null | cut -f1 | grep -E '^{re.escape(group)}_[rm](image|meta)_[0-9]+$'); do dmsetup remove --retry $x; done", 60)[0]
        name = self.array_of(uuid)[0]
        if not name or not re.fullmatch(r"md\w+", name):
            return True
        return self.on_host(f"mdadm --stop /dev/{name}", 60)[0]

    def watch_disks(self):
        """Every few seconds, and only when a disk is connected here. An app must not write into a folder whose disk is gone."""
        if time.time() - self.paced > 60:
            self.paced = time.time()
            self.pace_arrays()
        mine = self.disks_mine()
        if not mine or self.state.get("look_only") or not self.state["settings"]:
            return
        self.know_arrays(mine)
        here, stale = drives.present(), self.stale()
        self.here_now = frozenset(here)
        for i, d in mine.items():
            there, now = d["uuid"] in here, time.time()
            if there and i not in stale:
                if self.gone_since.pop(i, None) and not d.get("away"):
                    continue
                if d.get("away") and (d["away"] != "out" or d.get("left")):  # it was taken out, and is plugged in again
                    self.disk_back(i)
                continue
            if not there and d.get("away") == "out" and not d.get("left") and not (d.get("below") and self.still_plugged(d["below"])):
                with self.lock:
                    d["left"] = True
                    self.save()
            if d.get("away"):
                if d.get("lvm") and not there and (d["away"] != "out" or d.get("left")) and now - self.opened.get(i, 0) > 20 and self.waiting_lvm():
                    self.opened[i] = now
                    self.open_lvm(d)
                if d.get("array") and not there and (d["away"] != "out" or d.get("left")) and now - self.opened.get(i, 0) > 20 and self.members_of(d.get("md")):
                    self.opened[i] = now
                    self.open_array(i)
                continue
            first = self.gone_since.setdefault(i, now)
            if now - first >= 4:  # a cable that is touched can lose it for a moment
                self.disk_lost(i, there)

    def disk_lost(self, i, there):
        d = self.state["drives"][i]
        apps = [a for a in self.users_of(i) if not self.state["apps"][a].get("off")]
        log.warning("%s was unplugged. Waiting: %s", d["name"], ", ".join(apps) or "no app uses it")
        self.hold_for(i, apps, "lost")
        if d.get("array") or d.get("lvm"):
            self.close_array(d["uuid"])
        self.changed()

    def hold_for(self, i, apps, why):
        """Stops the apps, so that they let go of the disk and nobody writes past it. They count as switched off until it is back."""
        with self.lock:
            self.state["drives"][i].update(away=why, waits=apps)
            for a in apps:
                self.state["apps"][a]["off"] = True
            self.save()
        cids = [c["Id"] for (a, _), c in engine.mine().items() if a in apps and c["State"] in ("running", "restarting")]
        if cids:
            engine.command(["stop", *cids], timeout=240)
        self.missing = frozenset({*self.missing, i})
        if drives.split((self.state["settings"] or {}).get("data", ""))[0] == i:
            engine.command(["stop", "oneclickarr-files"], timeout=60)
        else:
            self.files_up()
        for a in apps:
            self.set_health(a, "stopped")

    def disk_back(self, i):
        d = self.state["drives"][i]
        waits = [a for a in d.get("waits") or [] if a in self.state["apps"]]
        if not self.is_there(i):
            if time.time() - d.get("tried", 0) > 120:
                d["tried"] = time.time()
                log.warning("%s is plugged in again, but does not open", d["name"])
            return
        with self.lock:
            for k in ("away", "waits", "left", "tried", "below"):
                d.pop(k, None)
            for a in waits:
                self.state["apps"][a].pop("off", None)
            self.save()
        self.gone_since.pop(i, None)
        log.info("%s is back", d["name"])
        self.start_files()
        self.queue(f"{d['name']} is back", lambda job: (self.step(job, "Starting the apps that waited for it"), self.up(waits) if waits else None), waits, quiet=not waits)
        self.changed()

    def disk_of(self, ask_):
        i = str(ask_.get("id"))
        if i not in self.disks_mine():
            raise No("This disk is not connected any more.")
        return i, self.state["drives"][i]

    def disk_eject(self, ask_):
        i, d = self.disk_of(ask_)
        if d.get("away"):
            raise No(f"{d['name']} is not in use. You can unplug it.")
        apps = [a for a in self.users_of(i) if not self.state["apps"][a].get("off")]
        if ask_.get("look"):
            return {"apps": apps}

        def work(job):
            self.step(job, "Stopping the apps that use it" if apps else "Letting go of it")
            self.hold_for(i, apps, "out")
            self.step(job, "Writing everything to the disk")
            engine.command(["run", "--rm", "--network", "none", "--entrypoint", "sync", os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")], timeout=600)
            end = time.time() + 30
            while time.time() < end and self.still_open(d["uuid"]):
                time.sleep(1)
            where = self.still_open(d["uuid"])
            if where:
                raise No("Your apps have let go of it, but " + ("the desktop of this computer still has it open. Press the eject sign next to it in your file manager, then unplug it." if where.startswith(("/media", "/run/media")) else f"something else still uses it ({where}). Wait with unplugging it."))
            below = self.disks_below(next((os.path.basename(at) for at in glob.glob("/sys/class/block/*") if _udev(_read(f"{at}/dev")).get("ID_FS_UUID") == d["uuid"]), "")) if d.get("array") or d.get("lvm") else []
            with self.lock:
                if below:
                    d["below"] = below
                self.save()
            if (d.get("array") or d.get("lvm")) and not self.close_array(d["uuid"]):
                raise No("Your apps have let go of it, but something else still uses it. Wait with unplugging it.")
        return {"job": self.queue(f"Taking out {d['name']}", work, apps)}

    @staticmethod
    def still_open(uuid):
        """Where a disk is still mounted. Empty when nobody uses it."""
        names = {os.path.basename(at) for at in glob.glob("/sys/class/block/*") if _udev(_read(f"{at}/dev")).get("ID_FS_UUID") == uuid}
        numbers = {_read(f"/sys/class/block/{n}/dev") for n in names}
        for line in _read(f"{HOST}/proc/1/mountinfo").splitlines():
            left, _, right = line.partition(" - ")
            if right and (left.split()[2] in numbers or os.path.basename(os.path.realpath(HOST + right.split()[1])) in names and right.split()[1].startswith("/dev/")):
                return left.split()[4]
        return ""

    def disk_again(self, ask_):
        i, d = self.disk_of(ask_)
        if not d.get("away"):
            return {}
        if d.get("array") and d["uuid"] not in drives.present():
            self.open_array(i) or self.on_host("mdadm --assemble --scan --no-degraded; udevadm settle -t 20 2>/dev/null", 120)
        elif d.get("lvm") and d["uuid"] not in drives.present():
            self.open_lvm(d)
        if d["uuid"] not in drives.present():
            raise No(f"{d['name']} is not plugged in, or not all of its disks are there." if d.get("array") else f"{d['name']} is not plugged in.")
        self.disk_back(i)
        if d.get("away"):
            raise No(f"{d['name']} is plugged in, but it does not open. Unplug it, wait ten seconds, and plug it in again.")
        return {}

    # ---- Disks that work together ----

    def pair_of(self, ask_):
        i, d = self.disk_of(ask_)
        if d.get("system") != "btrfs" or d.get("disks", 1) < 2:
            raise No("This is one disk on its own.")
        return i, d

    def btrfs_do(self, i, script, *more, flags=(), timeout=600):
        """One command for a drive of several disks, in a container that has only that drive."""
        if not engine.image_id(TOOLS):
            self.make_image(TOOLS, ["btrfs-progs"])
        return engine.command(["run", "--rm", "--network", "none", "--cap-add", "SYS_ADMIN", *self.mount(f"@{i}"), *flags, "--entrypoint", "bash", TOOLS, "-c", script, "btrfs", *more], timeout=timeout)

    def disk_alone(self, ask_):
        """Half of a mirror is gone for good, and the person wants to go on with the other half until a new disk is there."""
        i, d = self.pair_of(ask_)
        if d.get("degraded"):
            return {}
        with self.lock:
            d["degraded"] = True
            self.save()
        if not self.is_there(i):
            with self.lock:
                d.pop("degraded")
                self.save()
            raise No("It does not open with the disks that are left. Look at the cables first. Nothing was changed.")
        self.drop_volumes()
        self.disk_back(i) if d.get("away") else self.start_files()
        return {}

    def disk_swap(self, ask_):
        """Puts a new, empty disk in the place of the broken one."""
        if ask_.get("sure") is not True:
            raise No("Type your password first.")
        i, d = self.disk_of(ask_)
        if d.get("array"):
            return self.array_swap(ask_, i, d)
        i, d = self.pair_of(ask_)
        lost = [os.path.basename(os.path.dirname(f)) for f in glob.glob(f"/sys/fs/btrfs/{d['uuid']}/devinfo/*/missing") if _read(f) == "1"]
        if len(lost) != 1:
            raise No("No disk is missing here." if not lost else "More than one disk is missing.")
        new = self.these_disks([ask_.get("disk")])[0]
        need = int(_read(f"/sys/fs/btrfs/{d['uuid']}/devinfo/{lost[0]}/total_bytes") or 0) or d.get("each", 0)
        if new["size"] < need:
            raise No(f"The new disk is too small. It has to have at least {need / 1e12:.1f} TB.")

        def work(job):
            self.step(job, "Making sure that the new disk is empty")
            self.prove_empty(self.these_disks([new["id"]]))
            disk = self.these_disks([new["id"]])[0]
            self.step(job, "Copying everything to the new disk. This can take hours, and your apps go on meanwhile")
            worked, text = self.btrfs_do(i, 'btrfs replace start -B "$1" "$2" /x && btrfs balance start -dconvert=raid1,soft -mconvert=raid1,soft /x', lost[0], f"/dev/{disk['name']}", flags=["--device", f"/dev/{disk['name']}"], timeout=7 * 86400)
            if not worked:
                raise No(f"The new disk could not take its place: {text.strip()[-200:]}. The disk that is left still has everything.")
            with self.lock:
                self.state["drives"][i].pop("degraded", None)
                self.save()
        return {"job": self.queue(f"A new disk for {d['name']}", work)}

    def array_swap(self, ask_, i, d):
        array, short, lost = self.array_of(d["uuid"])
        if not array or lost or not short:
            raise No("No disk is missing here.")
        new = self.these_disks([ask_.get("disk")])[0]
        need = int(_read(f"/sys/block/{array}/md/component_size") or 0) * 1024
        if new["size"] < need + (8 << 20):
            raise No(f"The new disk is too small. It has to have at least {need / 1e12:.1f} TB.")

        def work(job):
            self.step(job, "Making sure that the new disk is empty")
            self.prove_empty(self.these_disks([new["id"]]))
            disk = self.these_disks([new["id"]])[0]
            if not re.fullmatch(r"(sd|nvme|vd|hd|xvd|mmcblk)\w+", disk["name"]) or not re.fullmatch(r"md\w+", array):
                raise No("This disk can't be used for this.")
            worked, text = self.on_host(f"mdadm /dev/{array} --add /dev/{disk['name']} </dev/null", 120)
            if not worked:
                raise No(f"The new disk could not take its place: {self.last_line(text)}. The other disks still have everything.")
            self.raid = drives.raid()  # from here on the computer copies by itself, also after a restart, and the card shows how far it is
        return {"job": self.queue(f"A new disk for {d['name']}", work)}

    def disk_check(self, ask_):
        """After one disk of a mirror was away for a while: reads both and brings them to the same state."""
        i, d = self.pair_of(ask_)

        def work(job):
            self.step(job, "Comparing the disks. This can take hours, and your apps go on meanwhile")
            worked, text = self.btrfs_do(i, "btrfs scrub start -B /x", timeout=7 * 86400)
            bad = re.search(r"uncorrectable[^\d]*(\d+)", text, re.I)
            if not worked or bad and int(bad[1]):
                raise No("Some places could not be read from any of the disks. Restore those files from your backup, and replace the older disk soon.")
        return {"job": self.queue(f"Comparing the disks of {d['name']}", work)}

    def look_mapped(self):
        """Arrays made with LVM tell their health only to the device mapper. Asked only when there is such an array."""
        if not any("_rimage_" in _read(p) for p in glob.glob("/sys/class/block/dm-*/dm/name")):
            drives.mapped = []
            return
        worked, text = engine.command(["run", "--rm", "--network", "none", "--cap-drop", "ALL", "--cap-add", "SYS_ADMIN", "--device", "/dev/mapper/control", "--read-only", "--entrypoint", "python3", os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local"), "-m", "oneclickarr.boxes", "mapped"], timeout=60)
        if worked:
            with contextlib.suppress(ValueError, IndexError):
                drives.mapped = json.loads(text.splitlines()[-1])


def main():
    if sys.argv[1] == "prove":
        out = {}
        for one in sys.argv[2:]:
            name, _, size = one.partition("=")
            out[name] = prove(f"/dev/check-{name}", int(size))
        print(json.dumps(out))
    elif sys.argv[1] == "mapped":
        print(json.dumps(dm_rows()))


if __name__ == "__main__":
    main()
