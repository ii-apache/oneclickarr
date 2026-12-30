"""An update never costs a photo, and no container comes back with another folder."""
import json
import os
import tempfile
import threading
import types
import unittest
from unittest import mock

from oneclickarr import connect, helper, others, photos, places
from oneclickarr.drives import No
from oneclickarr.net import Refused


def mount(inside, outside, name=None):
    return {"Type": "volume" if name else "bind", "Destination": inside, "Source": outside, **({"Name": name} if name else {})}


class SameFolders(unittest.TestCase):
    NOW = [mount("/data", "/mnt/nas/photos"), mount("/config", "/opt/app"), mount("/db", "/var/lib/docker/volumes/x_db/_data", "x_db"), mount("/tmp/x", "/var/lib/docker/volumes/a", "a" * 64), {"Type": "tmpfs", "Destination": "/run"}]
    FINE = {"/data": "/mnt/nas/photos", "/config": "/opt/app", "/db": "x_db"}

    def test_the_plan_has_to_be_the_same(self):
        self.assertIsNone(places.moved(self.NOW, self.FINE))
        self.assertIsNone(places.moved(self.NOW, {**self.FINE, "/new": "/opt/new"}))
        self.assertIn("another folder for /data", places.moved(self.NOW, {**self.FINE, "/data": "/library"}))
        self.assertIn("another folder for /db", places.moved(self.NOW, {**self.FINE, "/db": "y_db"}))
        self.assertIn("does not have the folder /config", places.moved(self.NOW, {k: v for k, v in self.FINE.items() if k != "/config"}))
        self.assertIsNone(places.moved([mount("/run/secrets/key", "/opt/key"), mount("/etc/app.conf", "/opt/app.conf")], {"/etc/app.conf": None}))
        self.assertIsNone(places.moved(self.NOW, {"/data": "/mnt/nas/photos", "more": True}))  # it takes folders over from another container
        self.assertIsNone(places.moved([mount("/cache", "/v", "x_cache")], {}, {"/cache": {}}))

    def test_the_same_folder_by_another_name(self):
        with tempfile.TemporaryDirectory() as top, mock.patch.object(places, "HOST", ""):
            os.mkdir(f"{top}/real")
            os.symlink(f"{top}/real", f"{top}/link")
            self.assertIsNone(places.moved([mount("/data", f"{top}/real")], {"/data": f"{top}/link"}))

    def test_reading_what_compose_says(self):
        text = 'time="now" level=warning msg="The \\"UPLOAD\\" variable is not set {}"\n' + json.dumps({"volumes": {"db": {"name": "x_db"}}, "services": {"app": {"volumes": [{"type": "bind", "source": "/a", "target": "/data/"}, {"type": "volume", "source": "db", "target": "/db"}, {"type": "volume", "target": "/none"}, {"type": "tmpfs", "target": "/t"}], "configs": [{"source": "c", "target": "/etc/c"}], "volumes_from": ["other"]}}}, indent=2)
        self.assertEqual(places.planned_places(text, "app"), {"/data": "/a", "/db": "x_db", "/etc/c": None, "more": True})

    def test_a_folder_that_is_away(self):
        with tempfile.TemporaryDirectory() as top, mock.patch.object(places, "HOST", top):
            os.makedirs(f"{top}/films")
            about = lambda source: {"Id": "1", "State": {"Running": True}, "Mounts": [mount("/films", source), mount("/var/run/docker.sock", "/var/run/docker.sock")]}  # noqa: E731
            self.assertIn("is not there right now", places.away(about("/gone")))
            with mock.patch.object(places.engine, "command", return_value=(True, "one.mkv\n")):
                self.assertIn("empty on this computer", places.away(about("/films")))
            with mock.patch.object(places.engine, "command", return_value=(True, "")):
                self.assertIsNone(places.away(about("/films")))
            open(f"{top}/films/a", "w").close()
            with mock.patch.object(places.engine, "command", side_effect=AssertionError):
                self.assertIsNone(places.away(about("/films")))

    def test_an_immich_from_before_is_never_updated(self):
        labels = {"com.docker.compose.project": "photos"}
        found = [{"Image": "ghcr.io/immich-app/immich-server:release", "Labels": labels}, {"Image": "postgres:18", "Labels": labels}, {"Image": "postgres:18", "Labels": {"com.docker.compose.project": "wiki"}}]
        self.assertEqual([places.of_immich(c["Image"], c["Labels"], found) for c in found], [True, True, False])
        self.assertTrue(places.of_immich("ghcr.io/immich-app/postgres:19-vectorchord1.5.0", {}, []))
        about = {"Image": "sha256:1", "Config": {"Image": "postgres:18", "Labels": labels}}
        with mock.patch.object(others.engine, "inspect", return_value=about), mock.patch.object(others.engine, "call", return_value={"RepoDigests": ["x"]}), mock.patch.object(others.engine, "containers", return_value=found), mock.patch.object(others.engine, "pull", side_effect=AssertionError):
            with self.assertRaisesRegex(others.Stuck, "Immich"):
                others.newest({"id": "1", "name": "db"}, print, print)


class Immich(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.TemporaryDirectory()
        self.addCleanup(self.top.cleanup)
        self.desk = desk = helper.Desk.__new__(helper.Desk)
        desk.lock = threading.RLock()
        desk.state = {"settings": {"data": "/srv", "places": {}}, "apps": {"immich": {"welcomed": True, "secrets": {"api_key": "k"}}}, "drives": {}}
        desk.apps = {"immich": {"name": "Immich"}}
        desk.save = lambda: None
        desk.real = lambda p: p
        desk.step = lambda job, text: job["steps"].append({"text": text, "state": "now"})
        desk.box = lambda: types.SimpleNamespace(url=lambda a: "http://127.0.0.1:1")
        for p in (mock.patch.object(photos, "HOST", self.top.name), mock.patch.object(photos.time, "sleep"), mock.patch.object(connect, "key_of", lambda *a: "k")):
            p.start()
            self.addCleanup(p.stop)
        os.makedirs(f"{self.top.name}/srv/photos/upload")
        self.mark = f"{self.top.name}/srv/photos/upload/.immich"
        open(self.mark, "w").close()

    def test_an_empty_folder_keeps_it_off(self):
        self.assertIsNone(self.desk.photos_away())
        os.unlink(self.mark)
        for said, away in (((True, "no"), True), ((True, "yes"), False), ((False, "bind source path does not exist: /srv/photos"), True), ((False, "Docker took too long."), False)):
            with mock.patch.object(photos.engine, "command", return_value=said):
                self.assertEqual(bool(self.desk.photos_away()), away, said)
        with mock.patch.object(photos.engine, "command", return_value=(True, "no")):
            self.assertRaisesRegex(No, "empty or not there", self.desk.photos_before, {"steps": []})
            self.assertRaisesRegex(No, "empty or not there", self.desk.up, ["immich"])
            self.desk.state["apps"]["immich"].pop("welcomed")  # it never ran, so it makes the folder itself
            self.assertIsNone(self.desk.photos_away())

    def test_every_photo_has_to_be_there_afterwards(self):
        before = {"count": 7, "some": ["a", "b"]}
        look = lambda n, opens: (mock.patch.object(connect, "immich", return_value={"photos": n, "videos": 1}), mock.patch.object(photos, "readable", opens))  # noqa: E731
        for n, opens, fine in ((6, lambda b, i: True, True), (8, lambda b, i: True, True), (5, lambda b, i: True, False), (6, lambda b, i: i == "a", False)):
            one, two = look(n, opens)
            with one, two, mock.patch.object(photos.time, "time", side_effect=range(0, 9999, 40)):
                if fine:
                    self.desk.photos_after({"steps": []}, before)
                else:
                    self.assertRaises(photos.Missing, self.desk.photos_after, {"steps": []}, before)

    def test_photos_that_do_not_open_stop_the_update(self):
        def says(box, path, *a, **more):
            return [{"id": "a"}] if path.startswith("search") else {"photos": 3, "videos": 0}
        with mock.patch.object(connect, "immich", says), mock.patch.object(photos, "readable", return_value=False):
            self.assertRaisesRegex(No, "can't open your photos", self.desk.photos_before, {"steps": []})

    def test_no_way_back_over_new_photos(self):
        copy = f"{self.top.name}/copy.tgz"
        open(copy, "w").close()
        os.utime(copy, (os.path.getmtime(copy) + 5,) * 2)
        with mock.patch.object(connect, "immich", return_value={"photos": 3, "videos": 0}):
            self.assertEqual((self.desk.photos_since(copy, 3), self.desk.photos_since(copy, 2)), (False, True))
        with mock.patch.object(connect, "immich", side_effect=Refused(0, "off")):
            self.assertFalse(self.desk.photos_since(copy, 3))
            os.utime(copy, (1, 1))
            open(f"{self.top.name}/srv/photos/upload/new.jpg", "w").close()
            self.assertTrue(self.desk.photos_since(copy, 3))

    def test_its_folders_stay_the_same_in_every_version(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "catalog", "immich", "app.json"), encoding="utf-8") as f:
            app = json.load(f)["services"]
        self.assertEqual(app["immich"]["volumes"], ["{data}/photos:/data"])
        self.assertEqual(app["database"]["volumes"], ["{config}/database:/var/lib/postgresql/data"])
        self.assertRegex(app["database"]["image"], r":19-")  # a newer one can't read this database. It needs a way of its own first


if __name__ == "__main__":
    unittest.main()
