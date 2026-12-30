"""OneClickarr on Windows and on a Mac: what the script on the other side writes down, and what is made of it."""
import os
import tempfile
import unittest
from unittest import mock

from oneclickarr import outside


class Outside(unittest.TestCase):
    def room(self, of, **files):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        top = place.name
        rooms = {"windows": f"{top}/run/oneclickarr-windows", "mac": f"{top}/opt/oneclickarr-mac"}
        os.makedirs(rooms[of])
        os.makedirs(f"{top}/proc/sys/kernel")
        with open(f"{top}/proc/sys/kernel/osrelease", "w") as f:
            f.write("6.6.87.2-microsoft-standard-WSL2" if of == "windows" else "6.8.0-generic")
        for name, text in files.items():
            with open(f"{rooms[of]}/{name.replace('health', 'health.json')}", "w") as f:
                f.write(text)
        for p in (mock.patch.object(outside, "HOST", top), mock.patch.object(outside, "ROOMS", rooms)):
            p.start()
            self.addCleanup(p.stop)
        return top

    def test_windows(self):
        self.room("windows", address="192.0.2.50\r\n", drives="C 3 \r\nD 2 My Movies\r\n")
        self.assertEqual(outside.kind(), "windows")
        self.assertEqual(outside.home_address(), "192.0.2.50")
        self.assertEqual(outside.places(), {"c": {"path": "/mnt/c", "name": "Drive C"}, "d": {"path": "/mnt/d", "name": "Drive D, My Movies"}})

    def test_mac(self):
        top = self.room("mac", address="nothing yet", drives="3806250000 3906250000 My Movies\n10 20 A/B\n")
        self.assertEqual(outside.kind(), "mac")
        self.assertIsNone(outside.home_address())
        self.assertEqual(list(outside.places()), ["My Movies"])
        self.assertEqual(outside.there(), set())
        os.makedirs(f"{top}/Volumes/My Movies")
        self.assertEqual(outside.there(), {"My Movies"})

    def test_an_ordinary_linux_is_neither(self):
        with mock.patch.object(outside, "ROOMS", {"windows": "/nowhere", "mac": "/nowhere"}), mock.patch.object(outside, "HOST", "/nowhere"):
            self.assertIsNone(outside.kind())
            self.assertEqual(outside.disks(), [])
            self.assertIsNone(outside.home_address())

    def test_health(self):
        rows = outside.health('[{"name":"Media","kind":"Mirror","health":"Healthy","how":"OK"},{"name":"WD","kind":"disk","health":"Healthy","how":"OK"},{"name":"C","kind":"volume","health":"Healthy","how":"OK"}]')
        self.assertEqual([(r["name"], r["bad"], r["safe"]) for r in rows], [("Media", False, True)])
        rows = outside.health('[{"name":"Media","kind":"Simple","health":"Unhealthy","how":"Detached"},{"name":"WD","kind":"disk","health":"Warning","how":"Predictive Failure"}]')
        self.assertEqual([(r["name"], r["bad"]) for r in rows], [("Media", True), ("WD", True)])
        self.assertTrue(outside.health('[{"name":"M","kind":"Mirror","health":"Warning","how":"InService"}]')[0]["busy"])
        self.assertEqual(outside.health("not json"), [])
        self.assertEqual(outside.health('[{"name":"Tank","kind":"Mirror","words":"Mirror from Disk Utility","health":"Unhealthy","how":"Degraded"}]')[0]["kind"], "Mirror from Disk Utility")

    def test_room_is_that_of_the_computer_around_it(self):
        self.room("mac", own="1000 500000000")
        os.makedirs(outside.HOST + "/etc")
        at = outside.statvfs(outside.HOST)
        self.assertEqual(at.f_bavail * at.f_frsize, 1000 * 1024)


if __name__ == "__main__":
    unittest.main()
