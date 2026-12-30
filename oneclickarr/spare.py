"""Small safety copies, so that Fix it has something to put back when a file of an app is damaged: the settings files of each app whenever
they changed, and its databases once a week. They take little room, and are no backup: they lie on the same disk.
"""
import contextlib
import hashlib
import logging
import os
import re
import sqlite3
import tarfile
import tempfile
import time

from . import heal, outside
from .care import GB

log = logging.getLogger("helper")
HOME = os.environ.get("ONECLICKARR_FOLDER", "/opt/oneclickarr")
SPOT = f"{HOME}/backups/spare"
WEEK = 7 * 86400
SMALL, BIG = 5_000_000, 300_000_000  # bytes of all settings files, and of all databases, of one app


class Spare:
    def spares(self, a):
        return [p for p in (f"{SPOT}/{a}/{n}" for n in ("settings.tgz", "settings-old.tgz", "bases.tgz", "bases-old.tgz")) if os.path.isfile(p)]

    def may_spare(self, a):
        own = self.state["apps"].get(a)
        return bool(own) and self.care("spare")["on"] and not self.brought(a) and not own.get("snags") and self.health.get(a, {}).get("state") == "running"

    @staticmethod
    def pack(a, name, files):
        """files: [(place inside, path)]. The one before stays too."""
        folder = f"{SPOT}/{a}"
        os.makedirs(folder, mode=0o700, exist_ok=True)
        os.chmod(SPOT, 0o700)
        new, now = f"{folder}/{name}.new", f"{folder}/{name}.tgz"
        with tarfile.open(new, "w:gz", compresslevel=3) as tar:
            for inside, path in files:
                tar.add(path, arcname=inside, recursive=False)
        os.chmod(new, 0o600)
        if os.path.exists(now):
            os.replace(now, f"{folder}/{name}-old.tgz")
        os.replace(new, now)

    def spare_settings(self, a):
        """Its settings files, when they are whole and something in them changed."""
        if not self.may_spare(a):
            return
        top, size, mark, files = f"{HOME}/config/{a}", 0, hashlib.sha256(), []
        for path in heal.files(top):
            if heal.SETTINGS.search(path) and not path.endswith(".sample.php"):
                with contextlib.suppress(OSError):
                    much = os.path.getsize(path)
                    if not 0 < much < 1_000_000 or size + much > SMALL:
                        continue
                    if not heal.fine(path):
                        return
                    size += much
                    with open(path, "rb") as f:
                        mark.update(path.encode() + f.read())
                    files.append((f"{a}/{os.path.relpath(path, top)}", path))
        own, now = self.state["apps"][a], mark.hexdigest()[:16]
        if files and (own.get("spared") != now or not self.spares(a)):
            with contextlib.suppress(OSError, tarfile.TarError):
                self.pack(a, "settings", files)
                own["spared"] = now

    def spare_bases(self, a):
        """Its small databases, copied the way SQLite does it while an app goes on writing."""
        if not self.may_spare(a):
            return
        top, last = f"{HOME}/config/{a}", f"{SPOT}/{a}/bases.tgz"
        if os.path.exists(last) and time.time() - os.path.getmtime(last) < WEEK - 7200:
            return
        paths = [p for p in heal.files(top) if heal.BASE.search(p) and os.path.getsize(p) and not re.search(r"(^|/)(logs?|cache)\b", os.path.relpath(p, top))]
        at = outside.statvfs(HOME)
        if not paths or sum(map(os.path.getsize, paths)) > BIG or at.f_bavail * at.f_frsize < 5 * GB:
            return
        with tempfile.TemporaryDirectory(dir=f"{HOME}/backups") as spot:
            files = []
            for n, path in enumerate(paths):
                copy = f"{spot}/{n}"
                try:
                    with contextlib.closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)) as db, contextlib.closing(sqlite3.connect(copy)) as new:
                        db.backup(new, pages=2000, sleep=0.02)
                except sqlite3.Error as e:
                    log.info("No spare copy of %s: %s", path, e)
                    return
                if heal.well(copy) is False:
                    log.warning("The database %s is damaged, so its spare copy stays the old one", path)
                    return
                files.append((f"{a}/{os.path.relpath(path, top)}", copy))
            self.pack(a, "bases", files)

    def spare_all(self):
        for a in list(self.state["apps"]):
            for work in (self.spare_settings, self.spare_bases):
                try:
                    work(a)
                except (OSError, tarfile.TarError, KeyError) as e:
                    log.info("No spare copy of %s: %s", a, e)
        with self.lock:
            self.save()
