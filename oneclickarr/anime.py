"""Anime in a folder of its own, next to the TV shows.

Sonarr looks after both, but it puts a new show into the folder that was picked the last time, so sooner or later one lands in the
wrong place. Here every new show is looked at once: anime goes to the anime folder, and everything else to the TV folder. Who puts a
show back by hand is right, so the same one is never moved twice.

An app from before is only read: where its anime is, and whether something lies in the wrong folder. It is sorted when the person
switches that on.
"""
import contextlib
import datetime
import json
import logging
import os
import re
import time

from . import connect, engine, imports, others
from .drives import No
from .net import Refused

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
PLACE = "/data/media/anime"
NAME = re.compile(r"animes?([-_ ]?(shows?|series|tv))?|(tv|shows?|series)[-_ ]?animes?", re.I)
FRESH = 2 * 3600  # a download can be quicker than the next look, so for a while a show also moves when it has files


def is_folder(path):
    """Is a folder meant for anime, by its name?"""
    return bool(NAME.fullmatch(os.path.basename(path.rstrip("/"))))


def kind_of(kind, path):
    """What a folder of an app from before is for: Sonarr and Jellyfin know shows, and say nothing about anime"""
    return "anime" if kind in ("tv", "movies") and is_folder(path) else kind


def is_anime(show):
    return show.get("seriesType") == "anime" or any(str(g).lower() == "anime" for g in show.get("genres") or [])


def roots(paths):
    """(the folder for shows, the one for anime), or None for one that is not there or not clear"""
    paths = list(dict.fromkeys(p.rstrip("/") for p in paths))
    one = lambda found: found[0] if len(found) == 1 else None  # noqa: E731
    return one([p for p in paths if not is_folder(p)]), one([p for p in paths if is_folder(p)])


def wrong_place(show, tv, anime):
    """The folder a show belongs to, when it is in the other one of the two"""
    now = os.path.dirname(show["path"].rstrip("/"))
    if now == tv and is_anime(show):
        return anime
    if now == anime and show.get("genres") and not is_anime(show):  # without genres nobody can tell
        return tv
    return None


def is_new(show, now):
    """Nothing of it is there yet, or it was added a moment ago"""
    if not (show.get("statistics") or {}).get("episodeFileCount"):
        return True
    with contextlib.suppress(KeyError, TypeError, ValueError):
        return now - datetime.datetime.fromisoformat(show["added"].replace("Z", "+00:00")).timestamp() < FRESH
    return False


def seerr_says(top):
    """The anime folder Seerr gives to Sonarr, "" when it has none, None when that can't be read. Its keys are left alone"""
    with contextlib.suppress(OSError, ValueError, TypeError, AttributeError), open(f"{top}/settings.json", encoding="utf-8") as f:
        for one in json.load(f).get("sonarr") or []:
            if one.get("isDefault") and not one.get("is4k"):
                return (one.get("activeAnimeDirectory") or "").rstrip("/")
    return None


class Anime:
    anime_seen_by, anime_next = [], 0

    def look_at_anime(self):
        """For the page: what each Sonarr does now, read from its files"""
        found = engine.containers()
        sorts = {o["name"]: o["app"] for o in others.find(self.apps, found)}
        mine = {self.container(a): a for a in ("sonarr", "seerr") if a in self.state["apps"]}
        out, asks = [], None
        for c in found:
            name = min((n.lstrip("/") for n in c.get("Names") or ["?"]), key=lambda n: n.count("/"))
            app, mounts = mine.get(name) or sorts.get(name), [m for m in c.get("Mounts") or [] if m.get("Source", "").startswith("/")]
            if app == "seerr":
                asks = next((s for m in mounts if (s := seerr_says(HOST + m["Source"])) is not None), asks)
            if app != "sonarr":
                continue
            for m in mounts:
                file = f"{HOST}{m['Source']}/sonarr.db"
                if not os.path.isfile(file):
                    continue
                tv, anime = roots([p for (p,) in imports.rows(file, "select Path from RootFolders")])
                shows = []
                done = set(self.state.get("anime", {}).get("seen", [])) if name in mine else set()  # moved once already, so the person put it back
                for title, path, sort, genres, tvdb in imports.rows(file, "select Title, Path, SeriesType, Genres, TvdbId from Series"):
                    if str(tvdb) in done:
                        continue
                    with contextlib.suppress(ValueError, TypeError):
                        shows.append({"title": title, "path": path, "seriesType": "anime" if sort == 2 else "", "genres": json.loads(genres or "[]")})
                there = lambda p, mounts=mounts: p and (imports.outside(p, mounts) or p)  # noqa: E731
                wrong = [{"title": s["title"], "to": "anime" if to == anime else "tv"} for s in shows if tv and anime and (to := wrong_place(s, tv, anime))]
                own = name in mine and not self.brought("sonarr")
                out.append({"name": name, "own": own, "in": name in mine, "tv": there(tv), "anime": there(anime), "inside": anime, "count": sum(1 for s in shows if anime and os.path.dirname(s["path"].rstrip("/")) == anime),
                            "wrong": sorted(wrong, key=lambda w: w["title"].lower())[:100]})
                break
        for one in out:
            inside = one.pop("inside")
            one["asks"] = None if asks is None or not inside else asks == inside
        self.anime_seen_by = out

    def anime_used(self):
        """Is there any anime? Before that, players get no empty library for it"""
        return bool(self.state.get("anime", {}).get("used")) or (self.shelf_main.get("anime") or 0) > 0

    def anime_view(self):
        return {"before": self.anime_seen_by}

    def sorts_anime(self):
        """Does OneClickarr sort in this Sonarr?"""
        c = self.care("anime")
        return "sonarr" in self.state["apps"] and c["on"] and bool(c["theirs"] or not self.brought("sonarr"))

    def sort_anime(self, everything=False):
        """Every two minutes. With everything, also the shows that have files for a long time. Returns how many were moved"""
        if not everything and (time.time() < self.anime_next or not self.sorts_anime()) or self.health.get("sonarr", {}).get("state") != "running":
            return 0
        self.anime_next, box, n = time.time() + 120, self.box(), 0
        with contextlib.suppress(Refused, connect.Snag, KeyError, ValueError, TypeError):
            tv, anime = roots([f["path"] for f in connect.arr("sonarr", box, "rootfolder")])
            if not tv or not anime:
                return 0
            shows, seen = connect.arr("sonarr", box, "series"), set(self.state.get("anime", {}).get("seen", []))
            now = time.time()
            for show in shows:
                to = wrong_place(show, tv, anime)
                mark = f"{show.get('tvdbId') or show['id']}"
                if not to or not everything and (mark in seen or not is_new(show, now)):
                    continue
                connect.arr("sonarr", box, "series/editor", "PUT", {"seriesIds": [show["id"]], "rootFolderPath": to, "moveFiles": True, **({"seriesType": "anime"} if to == anime else {})}, timeout=60)
                self.anime_moved(mark, show["title"], to == anime)
                n += 1
            if any(is_anime(s) for s in shows):
                self.anime_begins()
        if n:
            with contextlib.suppress(engine.EngineError):
                self.look_at_anime()
        return n

    def anime_moved(self, mark, title, anime):
        with self.lock:
            mine = self.state.setdefault("anime", {})
            mine["seen"] = [*[m for m in mine.get("seen", []) if m != mark], mark][-2000:]
            self.save()
        self.note(f"{title} goes to the {'anime' if anime else 'TV'} folder")
        log.info("A show goes to the %s folder", "anime" if anime else "TV")

    def anime_begins(self):
        """The first anime: now the players get a library for it"""
        if self.state.get("anime", {}).get("used"):
            return
        with self.lock:
            self.state.setdefault("anime", {})["used"] = True
            self.save()
        players = [a for a in ("jellyfin", "emby", "plex") if a in self.state["apps"] and not self.brought(a)]
        if players:
            self.queue("Making a library for anime", lambda job: self.do_connect(job, [a for a in players if a in self.state["apps"]]), quiet=True)

    def op_anime(self, ask_):
        if ask_.get("what") != "move":
            raise No("Unknown request.")
        if "sonarr" not in self.state["apps"]:
            raise No("OneClickarr does not look after this Sonarr yet.")
        return {"moved": self.sort_anime(everything=True)}
