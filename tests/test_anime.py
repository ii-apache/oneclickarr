"""Anime goes into a folder of its own, and everything else stays with the TV shows."""
import datetime
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oneclickarr import anime, connect
from oneclickarr.drives import No

TV, ANIME = "/data/media/tv", "/data/media/anime"


def show(n, title, folder, genres=(), kind="standard", files=0, days=0):
    added = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)
    return {"id": n, "tvdbId": 1000 + n, "title": title, "path": f"{folder}/{title}", "genres": list(genres), "seriesType": kind,
            "added": added.strftime("%Y-%m-%dT%H:%M:%SZ"), "statistics": {"episodeFileCount": files}}


class Small(anime.Anime):
    """Only the parts it needs of the helper"""

    def __init__(self, there=False, on=True, theirs=False, apps=("sonarr", "jellyfin")):
        self.state = {"apps": {a: {"there": there} for a in apps}}
        self.settings, self.lock, self.did = {"on": on, "theirs": theirs}, threading.RLock(), []
        self.health, self.shelf_main = {"sonarr": {"state": "running"}}, {}

    def care(self, part):
        return self.settings

    def brought(self, a):
        return self.state["apps"][a]["there"]

    def box(self):
        return None

    def save(self):
        pass

    def note(self, text, *more):
        self.did.append(text)

    def look_at_anime(self):
        pass

    def queue(self, title, work, apps=(), quiet=False):
        self.did.append(title)


class Sonarr:
    """Answers like one, and keeps what it was told"""

    def __init__(self, *shows, folders=(TV, ANIME)):
        self.shows, self.folders, self.told = list(shows), folders, []

    def __call__(self, app, box, path, method="GET", body=None, **more):
        if path == "rootfolder":
            return [{"path": p} for p in self.folders]
        if path == "series":
            return self.shows
        self.told.append(body)
        for s in self.shows:
            if s["id"] in body["seriesIds"]:
                s["path"] = f"{body['rootFolderPath']}/{s['title']}"
        return {}


class TestWhichFolder(unittest.TestCase):
    def test_names_of_folders(self):
        for name in ("anime", "Anime", "animes", "Anime Shows", "anime-tv", "tv_anime", "AnimeSeries", "shows-anime"):
            self.assertTrue(anime.is_folder(f"/mnt/x/{name}/"), name)
        for name in ("tv", "shows", "animated", "Animation", "animemusic", "my anime backup", "films"):
            self.assertFalse(anime.is_folder(f"/mnt/anime/{name}"), name)
        self.assertEqual(["anime", "tv", "music"], [anime.kind_of("tv", "/m/anime"), anime.kind_of("tv", "/m/tv"), anime.kind_of("music", "/m/anime")])

    def test_only_when_it_is_clear(self):
        self.assertEqual((TV, ANIME), anime.roots([ANIME + "/", TV]))
        self.assertEqual((TV, None), anime.roots([TV]))
        self.assertEqual((None, ANIME), anime.roots([TV, "/data/media/kids", ANIME]))
        self.assertEqual((TV, None), anime.roots([TV, ANIME, "/other/anime"]))

    def test_wrong_place(self):
        where = lambda *a, **k: anime.wrong_place(show(1, "X", *a, **k), TV, ANIME)  # noqa: E731
        self.assertEqual(ANIME, where(TV, ["Animation", "Anime"]))
        self.assertEqual(ANIME, where(TV, [], "anime"))
        self.assertEqual(TV, where(ANIME, ["Drama"]))
        self.assertEqual(TV, where(ANIME, ["Animation", "Comedy"]))  # a cartoon is no anime
        self.assertIsNone(where(ANIME, []))  # nobody can tell
        self.assertIsNone(where(ANIME, ["Drama"], "anime"))  # the person said so
        self.assertIsNone(where(TV, ["Animation"]))
        self.assertIsNone(where("/data/media/kids", ["Anime"]))  # another folder was picked on purpose

    def test_what_seerr_says(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        self.assertIsNone(anime.seerr_says(d))
        for one, want in (({"isDefault": True, "activeAnimeDirectory": ANIME + "/"}, ANIME), ({"isDefault": True}, ""), ({"isDefault": True, "is4k": True}, None)):
            with open(os.path.join(d, "settings.json"), "w") as f:
                json.dump({"sonarr": [one]}, f)
            self.assertEqual(want, anime.seerr_says(d))


class TestSorting(unittest.TestCase):
    def sort(self, desk, sonarr, **more):
        desk.anime_next = 0
        with mock.patch.object(connect, "arr", sonarr):
            return desk.sort_anime(**more)

    def test_both_ways(self):
        s, desk = Sonarr(show(1, "Robots", TV, ["Anime"]), show(2, "Police", ANIME, ["Crime"]), show(3, "Fine", TV, ["Drama"])), Small()
        self.assertEqual(2, self.sort(desk, s))
        self.assertEqual([{"seriesIds": [1], "rootFolderPath": ANIME, "moveFiles": True, "seriesType": "anime"}, {"seriesIds": [2], "rootFolderPath": TV, "moveFiles": True}], s.told)
        self.assertIn("Robots goes to the anime folder", desk.did)
        self.assertEqual(0, self.sort(desk, s))

    def test_put_back_by_hand_it_stays(self):
        s, desk = Sonarr(show(1, "Robots", TV, ["Anime"])), Small()
        self.sort(desk, s)
        s.shows[0]["path"] = f"{TV}/Robots"
        self.assertEqual(0, self.sort(desk, s))
        self.assertEqual(1, self.sort(desk, s, everything=True))  # only the button does it again

    def test_old_ones_only_with_the_button(self):
        s, desk = Sonarr(show(1, "Robots", TV, ["Anime"], files=12, days=300)), Small()
        self.assertEqual(0, self.sort(desk, s))
        self.assertEqual(1, self.sort(desk, s, everything=True))
        s = Sonarr(show(2, "Quick", TV, ["Anime"], files=3))
        self.assertEqual(1, self.sort(desk, s))  # added a moment ago, with files already

    def test_an_own_sonarr_only_when_asked(self):
        s = Sonarr(show(1, "Robots", TV, ["Anime"]))
        self.assertEqual(0, self.sort(Small(there=True), s))
        self.assertEqual(0, self.sort(Small(on=False), s))
        self.assertEqual(0, self.sort(Small(there=True, on=False, theirs=True), s))
        self.assertEqual([], s.told)
        self.assertEqual(1, self.sort(Small(there=True, theirs=True), s))

    def test_nothing_without_two_clear_folders(self):
        s = Sonarr(show(1, "Robots", TV, ["Anime"]), folders=(TV,))
        self.assertEqual(0, self.sort(Small(), s, everything=True))
        self.assertEqual([], s.told)

    def test_not_more_often_than_every_two_minutes(self):
        s, desk = Sonarr(show(1, "Robots", TV, ["Anime"])), Small()
        desk.anime_next = time.time() + 60
        with mock.patch.object(connect, "arr", s):
            self.assertEqual(0, desk.sort_anime())

    def test_the_library_is_made_once(self):
        s, desk = Sonarr(show(1, "Robots", ANIME, ["Anime"], "anime")), Small()
        self.assertFalse(desk.anime_used())
        self.sort(desk, s)
        self.sort(desk, s)
        self.assertEqual(["Making a library for anime"], desk.did)
        self.assertTrue(desk.anime_used())
        theirs = Small(there=True, theirs=True)
        self.sort(theirs, s)
        self.assertEqual([], theirs.did)  # a player from before keeps its libraries as they are

    def test_what_the_page_may_ask(self):
        with self.assertRaises(No):
            Small().op_anime({"what": "delete"})
        with self.assertRaises(No):
            Small(apps=("jellyfin",)).op_anime({"what": "move"})


if __name__ == "__main__":
    unittest.main()
