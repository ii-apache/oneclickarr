"""Files that must survive a power cut: written next to the old one, pushed all the way to the disk, and only then put in its place."""
import contextlib
import json
import os
import signal
import threading


def write(path, content):
    """The file is always either the old one or the new one, never half of one. The one before stays as .old."""
    with open(path + ".new", "wb", opener=lambda p, f: os.open(p, f, 0o600)) as f:
        f.write(content.encode() if isinstance(content, str) else content)
        f.flush()
        os.fsync(f.fileno())  # without this the disk may still hold nothing when the power goes
    if os.path.getsize(path) if os.path.exists(path) else 0:
        with contextlib.suppress(OSError):  # a disk without links has no .old, which is fine
            with contextlib.suppress(FileNotFoundError):
                os.unlink(path + ".was")
            os.link(path, path + ".was")
            os.replace(path + ".was", path + ".old")
    os.replace(path + ".new", path)
    with contextlib.suppress(OSError):
        folder = os.open(os.path.dirname(path) or ".", os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)


def read(path):
    """What is in it. When a failing disk broke the file, the one before counts. FileNotFoundError when there never was one."""
    wrong = None
    for name in (path, path + ".old"):
        try:
            with open(name, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            continue
        except ValueError as e:  # empty or cut off. It goes aside, so that it never takes the place of the good one before
            wrong = wrong or e
            with contextlib.suppress(OSError):
                os.replace(name, path + ".broken")
    if wrong:
        raise wrong
    raise FileNotFoundError(path)


def stop_when_told(lock=None):
    """The first program of a container does not hear that it should stop, so Docker waited ten seconds and then broke it off.

    lock: what is being written is finished first.
    """
    def end(*_):
        if lock:
            threading.Thread(target=lambda: (lock.acquire(timeout=3), os._exit(0)), daemon=True).start()
        else:
            os._exit(0)
    signal.signal(signal.SIGTERM, end)
