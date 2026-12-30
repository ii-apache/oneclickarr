"""Folders from before on the Files page, and downloads on a fast drive first."""
import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

from oneclickarr import catalog, connect, fast, folders, imports, shelves, storage
from oneclickarr.drives import No


class Small(shelves.Shelves, fast.Fast):
    """Only the parts these two need of the helper"""

    def __init__(self, **state):
        self.state = {"settings": {"data": "/srv/media", "places": {}, "uid": 1000, "gid": 1000}, "apps": {}, **state}
        self.lock, self.outer, self.votes, self.did, self.taken, self._mounts = threading.RLock(), {}, {}, [], [], {}
        self.apps = {"radarr": {"name": "Radarr", "services": {"radarr": {"volumes": ["{data}:/data"]}}}, "seerr": {"name": "Seerr", "services": {"seerr": {"volumes": ["{config}:/x"]}}}}

    def folder_votes(self):
        return self.votes, {}, 0, self.taken

    def real(self, path):
        return path

    def usable(self, path):
        if not path.startswith("/") or path.startswith("/etc"):
            raise No("not this one")
        return path.rstrip("/")

    def brought(self, a):
        return self.state["apps"][a].get("there")

    def save(self):
        self.did.append("save")

    def start_files(self):
        self.did.append("files")

    def queue(self, title, work, apps=()):
        self.did.append((title, list(apps)))
        return "job"


class Case(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        for m in (shelves, fast, imports, storage):
            patch = mock.patch.object(m, "HOST", self.d)
            patch.start()
            self.addCleanup(patch.stop)

    def make(self, *paths):
        for p in paths:
            os.makedirs(os.path.dirname(self.d + p) if p.endswith(".mkv") else self.d + p, exist_ok=True)
            if p.endswith(".mkv"):
                with open(self.d + p, "w") as f:
                    f.write("x")


class Shown(Case):
    def test_folders_of_the_apps_show_up_by_themselves(self):
        self.make("/big/films/A/a.mkv", "/srv/media/media/movies", "/big/shows")
        d = Small()
        d.votes = {"movies": {"/big/films": {"Radarr"}, "/big/films/A": {"Jellyfin"}, "/gone": {"Plex"}}, "tv": {"/big/shows": {"Sonarr"}}}
        d.look_at_shelves()
        view = d.shelves_view()
        self.assertEqual([(x["path"], x["by"], x["count"]) for x in view["more"]["movies"]], [("/big/films", ["Radarr"], 1)])  # not the one inside it, and not the one that is gone
        self.assertEqual(view["more"]["tv"][0]["count"], 0)
        self.assertEqual(view["main"]["movies"], 0)
        self.assertIsNone(view["main"]["music"])
        self.assertIn("files", d.did)
        d.did.clear()
        d.look_at_shelves()
        self.assertEqual(d.did, [])  # nothing new, so the file explorer goes on

    def test_the_main_folder_is_not_shown_twice(self):
        self.make("/big/films/A/a.mkv")
        d = Small()
        d.state["settings"]["places"] = {"movies": "/big/films"}
        d.votes = {"movies": {"/big/films": {"Radarr"}}}
        d.look_at_shelves()
        self.assertEqual((d.shelves, d.shelf_main["movies"]), ({}, 1))

    def test_add_and_leave_out(self):
        self.make("/big/films", "/more/films")
        d = Small()
        d.votes = {"movies": {"/big/films": {"Radarr"}}}
        d.look_at_shelves()
        d.op_shelf({"what": "add", "kind": "movies", "path": "/more/films"})
        self.assertEqual([x["path"] for x in d.shelves["movies"]], ["/big/films", "/more/films"])
        for path, kind in (("/more/films", "movies"), ("/nothing", "movies"), ("/etc/x", "movies"), ("/more/films", "recipes")):
            with self.assertRaises(No):
                d.op_shelf({"what": "add", "kind": kind, "path": path})
        d.op_shelf({"what": "remove", "kind": "movies", "path": "/big/films"})
        self.assertEqual([x["path"] for x in d.shelves["movies"]], ["/more/films"])
        d.op_shelf({"what": "add", "kind": "movies", "path": "/big/films"})
        self.assertEqual(len(d.shelves["movies"]), 2)

    def test_only_looking_makes_nothing_and_reads_only(self):
        self.make("/big/films", "/srv/media/media/tv")
        d = Small(look_only=True)
        d.votes = {"movies": {"/big/films": {"Radarr"}}}
        d.look_at_shelves()
        before = sorted(os.listdir(self.d + "/srv/media/media"))
        out = d.shelf_volumes({}, lambda p, t: (p, t))
        self.assertEqual(out[0]["type"], "tmpfs")
        self.assertTrue(all(v["read_only"] for v in out[1:]))
        self.assertEqual([v["source"] for v in out[1:]], ["/srv/media/media/tv", "/big/films"])  # none that is not there, because Docker would make it
        self.assertEqual(sorted(os.listdir(self.d + "/srv/media/media")), before)

    def test_a_group_with_power_is_never_lent(self):
        self.make("/big/films", "/etc")
        with open(self.d + "/etc/group", "w") as f:
            f.write(f"docker:x:{os.getgid() or 999}:\nmedia:x:3001:\n")
        d = Small()
        d.votes = {"movies": {"/big/films": {"Radarr"}}}
        with mock.patch.object(shelves.os, "stat", side_effect=lambda p, real=os.stat: mock.Mock(st_dev=1, st_gid=999 if "films" in str(p) else 3001, st_mode=real(p).st_mode)):
            d.closed_ids = {999}
            d.look_at_shelves()
        self.assertNotIn(999, d.shelf_groups)


class Faster(Case):
    def test_what_download_apps_say(self):
        self.make("/cfg/sab", "/cfg/qb/qBittorrent", "/ssd/dl/done")
        with open(self.d + "/cfg/sab/sabnzbd.ini", "w") as f:
            f.write("[misc]\ndownload_dir = /downloads/half\ncomplete_dir = /downloads/done\n[servers]\ncomplete_dir = wrong\n")
        with open(self.d + "/cfg/qb/qBittorrent/qBittorrent.conf", "w") as f:
            f.write("[BitTorrent]\nSession\\DefaultSavePath=/t/done\nSession\\TempPath=/t/half\nSession\\TempPathEnabled=false\n")
        bind = lambda a, b: {"Type": "bind", "Source": a, "Destination": b}  # noqa: E731
        self.assertEqual(imports.loads_of("sabnzbd", [bind("/cfg/sab", "/config"), bind("/ssd/dl", "/downloads")]), [("/ssd/dl/done", "/ssd/dl/half")])
        self.assertEqual(imports.loads_of("qbittorrent", [bind("/cfg/qb", "/config"), bind("/ssd/t", "/t")]), [("/ssd/t/done", None)])
        self.assertEqual(imports.loads_of("sabnzbd", [bind("/other", "/config")]), [])

    def test_a_setup_that_has_it_already_is_seen(self):
        self.make("/ssd/done", "/nas/films")
        d = Small()
        d.votes, d.taken = {"movies": {"/nas/films": {"Radarr"}}}, [{"app": "sabnzbd", "name": "SABnzbd", "path": "/ssd/done", "part": None}]
        with mock.patch.object(fast.os, "stat", side_effect=lambda p, **_: mock.Mock(st_dev=1 if "/ssd" in str(p) else 2)), mock.patch.object(fast, "sort_of", lambda p, lines=None: "ssd" if "/ssd" in p else "network"):
            d.look_at_loads()
        self.assertEqual([(x["path"], x["to"], x["large"]) for x in d.fast_view()["before"]], [("/ssd/done", ["/nas/films"], "network")])
        d.look_at_loads()  # here all are on one drive
        self.assertEqual(d.fast_view(), {"on": None, "before": []})

    def test_only_the_unfinished_ones_on_the_ssd(self):
        """Finished downloads next to the films, and what is still loading on the SSD: that is a fast drive first, too"""
        self.make("/ssd/half", "/nas/done", "/nas/films")
        d = Small(apps={"radarr": {}})
        one = {"app": "sabnzbd", "name": "SABnzbd", "path": "/nas/done", "part": "/ssd/half"}
        d.votes, d.taken = {"movies": {"/nas/films": {"Radarr"}}}, [one]
        where = mock.patch.object(fast.os, "stat", side_effect=lambda p, **_: mock.Mock(st_dev=1 if "/ssd" in str(p) else 2))
        with where, mock.patch.object(fast, "sort_of", lambda p, lines=None: "ssd" if "/ssd" in p else "network"):
            d.look_at_loads()
            self.assertEqual([(x["path"], x["to"], x["sort"], x["large"], x["half"]) for x in d.fast_view()["before"]], [("/ssd/half", ["/nas/done"], "ssd", "network", True)])
            for path in ("/ssd/half/x", "/nas/done/x"):
                with self.assertRaises(No):
                    d.op_fast({"what": "on", "path": path})
            d.taken = [{**one, "part": "/nas/half"}]  # all on the NAS
            d.look_at_loads()
            self.assertEqual(d.fast_view()["before"], [])
        with where, mock.patch.object(fast, "sort_of", lambda p, lines=None: "network"):  # half ones on another NAS are no fast drive
            d.taken = [one]
            d.look_at_loads()
            self.assertEqual(d.fast_view()["before"], [])

    def test_what_kind_of_drive(self):
        self.make("/sys/class/block/sda/queue", "/sys/class/block/sda/sda1", "/sys/class/block/nvme0n1/queue")
        for name, says in (("sda", "1"), ("nvme0n1", "0")):
            with open(f"{self.d}/sys/class/block/{name}/queue/rotational", "w") as f:
                f.write(says)
        os.symlink("sda/sda1", self.d + "/sys/class/block/sda1")
        lines = ["/dev/nvme0n1 / ext4", "/dev/sda1 /big ext4", "nas:/m /nas nfs4", "tmpfs /ram tmpfs"]
        self.assertEqual([fast.sort_of(p, lines) for p in ("/srv", "/big/x", "/nas/films", "/ram/x", "/bigger")], ["ssd", "disk", "network", "", "ssd"])

    def test_only_a_folder_of_its_own(self):
        d = Small(apps={"radarr": {}, "seerr": {}})
        d.state["settings"]["places"] = {"movies": "/nas/films"}
        d.loads = [{"path": "/ssd/theirs", "to": ["/nas/films"], "sort": "ssd"}]
        d.disk_below = lambda p: p.split("/")[1]
        for path in ("/srv/media/x", "/srv", "/nas/films/x", "/ssd/theirs/x", "/ssd", "/etc/x"):
            with self.assertRaises(No, msg=path):
                d.op_fast({"what": "on", "path": path})
        self.assertEqual(d.op_fast({"what": "on", "path": "/ssd/mine"}), {"job": "job"})
        self.assertEqual(d.did[-1][1], ["radarr"])  # Seerr does not see the downloads, so it goes on
        self.assertEqual(d.op_fast({"what": "off"}), {})

    def test_where_the_apps_see_it(self):
        self.assertEqual(catalog.fast_places(None), {})
        self.assertEqual(catalog.fast_places({"path": "/ssd/x"}), {"usenet": "/ssd/x/usenet"})
        self.assertEqual(set(catalog.fast_places({"path": "/ssd/x", "torrents": True})), {"usenet", "torrents"})

    def test_a_new_app_gets_the_folder_of_the_old_one(self):
        self.make("/ssd/dl/done")
        d = Small(apps={"radarr": {}})
        d.folders_in = lambda a: [("/ssd/dl", "/downloads")]
        with mock.patch.object(connect, "outside", lambda pairs, path: "/ssd/dl/done"):
            self.assertTrue(d.share_downloads("radarr", "sabnzbd", "/downloads/done"))
            self.assertEqual(d.state["apps"]["radarr"]["mounts"], ["/ssd/dl/done:/downloads/done"])
            self.assertFalse(d.share_downloads("radarr", "sabnzbd", "/downloads/done"))
            for path in ("/", "/config", "/data/media/x", "/data/downloads", "/etc/x", "/app"):
                self.assertFalse(d.share_downloads("radarr", "sabnzbd", path), path)

    def test_nothing_is_written_over_on_the_way(self):
        self.make("/a/tv/S/s.mkv", "/a/half", "/b/tv/S")
        with open(self.d + "/b/tv/S/s.mkv", "w") as f:
            f.write("something else")
        self.assertEqual(folders.carry(True, self.d + "/a", self.d + "/b"), 0)
        self.assertEqual(sorted(os.listdir(self.d + "/b/tv/S")), ["s (2).mkv", "s.mkv"])
        with open(self.d + "/b/tv/S/s.mkv") as f:
            self.assertEqual(f.read(), "something else")

    def test_a_missing_category_is_added_once(self):
        said = []
        def sab(box, **query):
            said.append(query)
            return {"categories": ["*", "tv", "Movies"]}
        with mock.patch.object(connect, "sab", sab):
            connect.own_category(None, "movies")
            self.assertEqual(len(said), 1)
            connect.own_category(None, "music")
            self.assertEqual(said[-1]["keyword"], "music")


class Owner(unittest.TestCase):
    """OneClickarr works as the user and group of the apps from before, when only those may write in the folders"""

    def desk(self, can, apps=None, places=None):
        class Desk(imports.Imports):
            pass
        d = Desk()
        d.state = {"settings": {"data": "/srv/media", "places": {"movies": "/nas/films"} if places is None else places, "uid": 1000, "gid": 1000}, "apps": apps or {}}
        d.lock, d.saved = threading.RLock(), []
        d.brought = lambda a: d.state["apps"][a].get("there")
        d.check_place = lambda path, kind, uid, gid: None if (uid, gid) in can else "no"
        d.their_ids = lambda: [(1001, 1001), (1000, 3001)]
        d.make_folders = lambda *a: None
        d.save = d.show_files = lambda: d.saved.append(1)
        d.fit_owner()
        return d.state["settings"]["uid"], d.state["settings"]["gid"]

    def test_who(self):
        self.assertEqual(self.desk({(1000, 3001)}), (1000, 3001))
        self.assertEqual(self.desk({(1000, 1000), (1000, 3001)}), (1000, 1000))  # it works as it is
        self.assertEqual(self.desk(set()), (1000, 1000))
        self.assertEqual(self.desk({(1000, 3001)}, places={}), (1000, 1000))
        self.assertEqual(self.desk({(1000, 3001)}, apps={"radarr": {}}), (1000, 1000))  # files of its own are there already
        self.assertEqual(self.desk({(1000, 3001)}, apps={"radarr": {"there": {"name": "x"}}}), (1000, 3001))
