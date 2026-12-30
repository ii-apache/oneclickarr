"""Disks: only a proven empty one may be prepared, and every kind of RAID says how it is doing."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from oneclickarr import boxes, drives, engine, wipe  # noqa: E402

MB = 1 << 20
SIZE = 400 * MB
CLEAN = {"type": "", "uuid": "", "label": "", "table": "", "kind": "", "known": True}


class Proof(unittest.TestCase):
    def prove(self, *writes, size=SIZE, says=None):
        with tempfile.NamedTemporaryFile() as f:
            os.truncate(f.name, size)
            for at, what in writes:
                f.seek(at)
                f.write(what)
            f.flush()
            return boxes.prove(f.name, says or size)

    def test_only_zeros_are_empty(self):
        self.assertIsNone(self.prove())
        for at in (0, 510, 1024, 64 * 1024, 40 * MB, SIZE - 1, SIZE - 512, SIZE - 60 * MB):
            self.assertIsNotNone(self.prove((at, b"\x01")), at)
        self.assertIsNotNone(self.prove((200 * MB + 17, b"x" * MB)))  # old files in the middle, and no mark of a file system anywhere

    def test_what_is_not_sure_is_not_empty(self):
        self.assertIsNotNone(self.prove(says=SIZE - 512))
        self.assertIsNotNone(boxes.prove("/does/not/exist", SIZE))

    def test_the_first_look(self):
        disk = {"name": "sdb", "parts": [], "used": False, "open": False, "locked": False, "marks": {"sdb": CLEAN}}
        self.assertTrue(boxes.looks_empty(disk))
        for change in ({"parts": ["sdb1"]}, {"used": True}, {"open": True}, {"locked": True}, {"marks": {"sdb": {**CLEAN, "type": "ext4"}}}, {"marks": {"sdb": {**CLEAN, "table": "gpt"}}}, {"marks": {"sdb": {**CLEAN, "known": False}}}):
            self.assertFalse(boxes.looks_empty({**disk, **change}), change)

    def test_mkfs_is_never_forced(self):
        for line in boxes.PREPARE.splitlines():
            if "mkfs" in line:
                self.assertNotRegex(line, r"\s(-f|-F|--force)\b")
        for _, how in boxes.OPENS.values():
            self.assertNotRegex(how, r"(--force|--run|\s-f\b|\s-F\b)")

    def test_a_job_without_the_password_is_refused(self):
        desk = boxes.Boxes()
        for what in ("prepare",):
            with self.assertRaises(drives.No):
                desk.op_disks({"what": what, "disks": ["x"], "way": "each", "name": "A"})

    def test_what_other_systems_made_is_told(self):
        for mark, word in (({"type": "apfs"}, "Mac"), ({"type": "BitLocker"}, "BitLocker"), ({"kind": boxes.WINDOWS_POOL}, "Windows"), ({"kind": boxes.APPLE_RAID}, "Mac"), ({"type": "zfs_member"}, "ZFS"), ({"type": "linux_raid_member"}, "mdadm"), ({"type": "nvidia_raid_member"}, "board")):
            self.assertIn(word, boxes.says({"marks": {"sdb": CLEAN, "sdb1": {**CLEAN, **mark}}}))
        self.assertEqual(boxes.kind_of({"marks": {"sdb1": {**CLEAN, "kind": boxes.DYNAMIC[0]}}}), "ldm")


class Raids(unittest.TestCase):
    def test_unraid(self):
        text = "sbName=/boot/config/super.dat\nmdState=STARTED\nmdNumDisks=3\nmdNumDisabled={}\nmdNumInvalid={}\nmdNumMissing=0\nmdResync={}\nmdResyncPos={}\nrdevStatus.0=DISK_OK\nrdevStatus.1=DISK_OK\nrdevStatus.2={}\nrdevStatus.3=DISK_NP\n"
        good, = drives.arrays(text.format(0, 0, 0, 0, "DISK_OK"), {})
        self.assertEqual((good["disks"], good["working"], good["bad"], good["busy"]), (3, 3, False, None))
        bad, = drives.arrays(text.format(1, 1, 0, 0, "DISK_DSBL"), {})
        self.assertEqual((bad["disks"], bad["working"], bad["bad"]), (3, 2, True))
        busy, = drives.arrays(text.format(0, 0, 1000, 250, "DISK_OK"), {})
        self.assertEqual((busy["busy"], busy["percent"]), ("Checking", 25))
        self.assertEqual(drives.arrays("mdState=STOPPED\n", {}), [])

    def test_a_new_array_is_not_a_broken_one(self):
        text = "Personalities : [raid5]\nmd127 : active raid5 sde[3] sdc[1] sda[0]{}\n      20951040 blocks super 1.2 level 5, 512k chunk, algorithm 2 [3/2] [UU_]\n{}\nunused devices: <none>\n"
        filling = "      [>....]  recovery =  3.1% (328412/10475520) finish=2.5min speed=65682K/sec\n"
        self.assertEqual([(r["bad"], r["busy"]) for r in drives.arrays(text.format("", filling), {})], [(False, "Rebuilding")])
        self.assertTrue(drives.arrays(text.format("", ""), {})[0]["bad"])
        self.assertTrue(drives.arrays(text.format(" sdf[4](F)", filling), {})[0]["bad"])
        self.assertTrue(drives.arrays(text.replace(" sde[3]", "").format("", ""), {})[0]["bad"])

    def test_filling_leaves_some_speed(self):
        self.assertEqual(boxes.next_pace(100000, None, True), 65000)
        self.assertIsNone(boxes.next_pace(64900, 65000, False))
        self.assertEqual(boxes.next_pace(64900, 65000, True), 81250)
        self.assertEqual(boxes.next_pace(60000, 81250, True), 39000)
        self.assertEqual(boxes.next_pace(2000, 81250, False), 5000)

    def test_mergerfs(self):
        mounts = "1 0 8:1 / / rw - ext4 /dev/sda1 rw\n2 1 8:17 / /mnt/disk1 rw - ext4 /dev/sdb1 rw\n{}4 1 0:50 / /mnt/pool rw - fuse.mergerfs {} rw\n"
        two = "3 1 8:33 / /mnt/disk2 rw - ext4 /dev/sdc1 rw\n"
        table = "UUID=1 / ext4 defaults 0 1\nUUID=2 /mnt/disk1 ext4 defaults 0 2\nUUID=3 /mnt/disk2 ext4 defaults 0 2\n# UUID=4 /mnt/disk3 ext4 defaults 0 2\n/mnt/disk* /mnt/pool fuse.mergerfs defaults 0 0\n"
        for source in ("/mnt/disk1:/mnt/disk2", "mergerfs"):
            whole, = drives.mergerfs(mounts.format(two, source), table)
            self.assertEqual((whole["disks"], whole["working"], whole["bad"]), (2, 2, False), source)
            half, = drives.mergerfs(mounts.format("", source), table)
            self.assertEqual((half["disks"], half["working"], half["bad"], half["safe"]), (2, 1, True, False), source)

    def test_btrfs_and_bcachefs(self):
        with tempfile.TemporaryDirectory() as top:
            at = f"{top}/11111111-2222-3333-4444-555555555555"
            for n, lost in (("1", "0"), ("2", "0")):
                os.makedirs(f"{at}/devinfo/{n}")
                with open(f"{at}/devinfo/{n}/missing", "w", encoding="ascii") as f:
                    f.write(lost)
            os.makedirs(f"{at}/allocation/data/raid1")
            self.assertEqual([(r["kind"], r["working"], r["bad"], r["safe"]) for r in drives.btrfs(top)], [("btrfs, mirror", 2, False, True)])
            with open(f"{at}/devinfo/2/missing", "w", encoding="ascii") as f:
                f.write("1")
            self.assertEqual([(r["working"], r["bad"]) for r in drives.btrfs(top)], [(1, True)])
        with tempfile.TemporaryDirectory() as top:
            for n, state in (("0", "[rw] ro evacuating spare"), ("1", "rw ro [failed] spare")):
                os.makedirs(f"{top}/11111111-2222-3333-4444-555555555555/dev-{n}")
                with open(f"{top}/11111111-2222-3333-4444-555555555555/dev-{n}/state", "w", encoding="ascii") as f:
                    f.write(state)
            self.assertEqual([(r["disks"], r["working"], r["bad"]) for r in drives.bcachefs(top)], [(2, 1, True)])

    def test_lvm(self):
        good, bad, plain = drives.lvm([["vg-films", "raid1 2 AA 4096/4096 idle 0 0 -"]]), drives.lvm([["my--vg-films", "raid5_ls 3 AAD 100/400 recover 0 0 -"]]), drives.lvm([["x", "0 10 linear"]])
        self.assertEqual((good[0]["name"], good[0]["kind"], good[0]["bad"], good[0]["busy"]), ("vg/films", "LVM RAID 1", False, None))
        self.assertEqual((bad[0]["name"], bad[0]["kind"], bad[0]["working"], bad[0]["bad"], bad[0]["percent"]), ("my-vg/films", "LVM RAID 5", 2, True, 25))
        self.assertEqual(plain, [])


class Pulled(unittest.TestCase):
    """An array that was open while somebody pulled the cable, and one that was taken out while the cable is still in."""
    MD = "9f81b97bd8df8705049cfaa5f208c0bb"

    def dead(self, there, number):
        with mock.patch.object(boxes.glob, "glob", lambda p: ["/sys/block/md127"] if p.endswith("md*") else ["/sys/block/md127/md/dev-sda", "/sys/block/md127/md/dev-sdb"]), \
                mock.patch.object(boxes.os.path, "exists", lambda p: p in there), mock.patch.object(boxes, "_read", lambda p: "9:127"), \
                mock.patch.object(boxes, "_udev", lambda n: {"MD_UUID": number}):
            return boxes.Boxes.dead_arrays(None, self.MD)

    def test_only_an_array_without_any_disk_is_closed(self):
        self.assertEqual(self.dead((), "7bb9819f:0587dfd8:a5fa9c04:bbc008f2"), ["md127"], "mdadm says it the other way round once the disks are gone")
        self.assertEqual(self.dead((), "9f81b97b:d8df8705:049cfaa5:f208c0bb"), ["md127"])
        self.assertEqual(self.dead((), "00000000:0587dfd8:a5fa9c04:bbc008f2"), [], "somebody else's")
        self.assertEqual(self.dead(("/sys/block/md127/md/dev-sdb/block/dev",), "9f81b97b:d8df8705:049cfaa5:f208c0bb"), [], "one disk is there")

    def test_the_other_way_round(self):
        self.assertEqual(boxes.turned(boxes.turned(self.MD)), self.MD)
        self.assertEqual([boxes.turned(x) for x in ("", None, "ab")], ["", "", ""])

    def test_the_cable_is_still_in(self):
        with mock.patch.object(boxes.glob, "glob", lambda p: ["sda", "sdb"]), mock.patch.object(boxes, "_read", lambda p: p.split("/")[0]), \
                mock.patch.object(boxes, "_udev", lambda n: {}), mock.patch.object(boxes, "mark_of", lambda x: "mark"):
            self.assertTrue(boxes.Boxes.still_plugged(["mark"]))
            self.assertFalse(boxes.Boxes.still_plugged(["mark", "another"]), "one of its disks is gone")


class Desk(boxes.Boxes, wipe.Wipe):
    """Only as much of the helper as wiping needs."""
    def __init__(self, drives_=()):
        self.state, self.jobs = {"drives": {str(n): {"uuid": u} for n, u in enumerate(drives_)}, "settings": {}, "apps": {}}, []

    def nas_system(self):
        return None

    def queue(self, name, work):
        self.jobs.append(name)
        return 1


class Wiping(unittest.TestCase):
    DISK = {"id": "S1:1000204886016:0", "name": "sdz", "size": 1000204886016, "model": "Films", "usb": "/sys/x", "parts": ["sdz1"], "used": False, "open": False, "locked": False, "mounted": [],
            "marks": {"sdz": {**CLEAN, "table": "gpt", "tid": "t-1"}, "sdz1": {**CLEAN, "type": "ext4", "uuid": "u-1", "tid": ""}}}

    def setUp(self):
        self.files = {"/sys/class/block/sdz/dev": "8:400", "/sys/class/block/sdz1/dev": "8:401"}
        self.disks = [dict(self.DISK)]
        for one in (mock.patch.object(wipe, "_read", lambda p: self.files.get(p, "")), mock.patch.object(boxes, "_read", lambda p: self.files.get(p, "")), mock.patch.object(boxes, "whole_disks", lambda: self.disks), mock.patch.object(engine, "recent", lambda: self.containers)):
            one.start()
            self.addCleanup(one.stop)
        self.containers = []

    def mounts(self, *lines):
        self.files[f"{wipe.HOST}/proc/1/mountinfo"] = "\n".join(f"1 0 {n} / {where} rw - ext4 {what} rw" for n, where, what in lines)

    def why(self, desk=None, **change):
        return (desk or Desk()).keeps({**self.DISK, **change})

    def test_a_disk_that_nothing_uses(self):
        self.assertIsNone(self.why())

    def test_in_use_is_never_wiped(self):
        self.assertIn("other disks", self.why(used=True))
        self.assertIn("locked", self.why(locked=True))
        self.assertIn("uses it", self.why(open=True))
        self.assertIn("connected", self.why(Desk(["u-1"])))
        self.assertIn("could not tell", self.why(marks={"sdz": {**CLEAN, "known": False}}))
        self.mounts(("8:401", "/srv/films", "/dev/sdz1"))
        self.assertIn("/srv/films", self.why(open=True))
        self.mounts(("0:77", "/srv/pool", "/dev/sdy:/dev/sdz"))
        self.assertIn("/srv/pool", self.why(open=True))

    def test_open_in_two_places(self):
        self.mounts(("8:401", "/media/me/Films", "/dev/sdz1"))
        self.assertIsNone(self.why(open=True))  # only the desktop, which lets go of it
        self.mounts(("8:401", "/media/me/Films", "/dev/sdz1"), ("8:401", "/srv/films", "/dev/sdz1"))
        self.assertIn("/srv/films", self.why(open=True))

    def test_an_app_that_was_there_before(self):
        self.mounts(("8:401", "/media/me/Films", "/dev/sdz1"))
        self.containers = [{"Names": ["/plex"], "Mounts": [{"Source": "/media/me/Films/Movies"}]}]
        self.assertIn("plex", self.why(open=True))

    def test_what_the_computer_opens_when_it_starts(self):
        for line in ("UUID=u-1 /films ext4 defaults 0 2", 'UUID="u-1" /films ext4 defaults 0 2', "/dev/sdz1 /films ext4 defaults 0 2"):
            self.files[f"{wipe.HOST}/etc/fstab"] = line
            self.assertIn("every time it starts", self.why(), line)
        self.files[f"{wipe.HOST}/etc/fstab"] = "# UUID=u-1 /films ext4 defaults 0 2"
        self.assertIsNone(self.why())

    def test_another_system_inside_the_computer(self):
        marks = {**self.DISK["marks"], "sdz2": {**CLEAN, "type": "vfat", "kind": "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"}}
        self.assertIn("system", self.why(usb=None, marks=marks))
        self.assertIsNone(self.why(marks=marks))

    def test_only_what_the_person_saw(self):
        desk, i = Desk(), self.DISK["id"]
        seal = wipe.print_of(self.DISK)
        ask = {"disks": [i], "way": "each", "name": "Media", "sure": True, "seals": {i: seal}}
        for change in ({"sure": False}, {"sure": "yes"}, {"seals": {}}, {"seals": None}, {"seals": {i: "x"}}, {"disks": []}, {"disks": [i, i]}, {"disks": ["other"]}, {"way": "raid0"}, {"name": "$(x)"}, {"way": "mirror"}):
            with self.assertRaises(drives.No, msg=change):
                desk.disk_wipe({**ask, **change})
        self.disks[0]["marks"] = {**self.DISK["marks"], "sdz1": {**self.DISK["marks"]["sdz1"], "uuid": "u-2"}}
        with self.assertRaises(drives.No):
            desk.disk_wipe(ask)
        self.disks[0] = dict(self.DISK)
        self.disks.append(dict(self.DISK))  # two that can't be told apart
        with self.assertRaises(drives.No):
            desk.disk_wipe(ask)
        self.assertEqual(desk.jobs, [])
        self.disks.pop()
        desk.disk_wipe(ask)
        self.assertEqual(len(desk.jobs), 1)

    def test_every_disk_is_checked_before_one_is_written(self):
        check, write = wipe.WIPE.split("done\n", 1)
        self.assertNotRegex(check, r"wipefs -a|dd |rereadpt")
        self.assertNotRegex(wipe.WIPE, r"wipefs[^\n]*(-f|--force)")
        self.assertIn("wipefs -a", write)

    def test_a_program_that_has_it_open(self):
        with tempfile.TemporaryDirectory() as top:
            os.makedirs(f"{top}/77/fd")
            os.symlink("/dev/sdz1", f"{top}/77/fd/3")
            with mock.patch.object(wipe, "_read", lambda p: "qemu" if p.endswith("/77/comm") else ""):
                self.assertEqual(wipe.holders(["sdz", "sdz1"], top), ["qemu"])
                self.assertEqual(wipe.holders(["sdy"], top), [])


class Coming(unittest.TestCase):
    def test_the_same_box(self):
        disks = [{"name": f"sd{x}", "usb": f"/sys/usb/1-2/1-2.{n}", "hub": "/sys/usb/1-2"} for n, x in enumerate("bc", 1)]
        same = {f"/sys/usb/1-2/1-2.{n}/id{w}": "abcd" for n in (1, 2) for w in ("Vendor", "Product")}
        with mock.patch.object(boxes, "_read", lambda p: same.get(p, "")):
            self.assertEqual({boxes.Boxes.box_key(d, disks) for d in disks}, {"/sys/usb/1-2"})
        same["/sys/usb/1-2/1-2.2/idProduct"] = "ffff"  # two different disks on an ordinary hub
        with mock.patch.object(boxes, "_read", lambda p: same.get(p, "")):
            self.assertEqual(len({boxes.Boxes.box_key(d, disks) for d in disks}), 2)


if __name__ == "__main__":
    unittest.main()
