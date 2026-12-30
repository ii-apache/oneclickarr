"""Watches over the helper itself. When it is stuck, it writes down where, ends, and Docker starts it again.

Nobody could repair anything while the helper hangs: the page would show nothing, and only somebody at a terminal could help. The clock
that ends it is the one of Python's faulthandler. It runs outside of everything else, so it also works when no other line of the program does.
"""
import faulthandler
import json
import logging
import socket
import sys
import threading
import time

log = logging.getLogger("oneclickarr")
EVERY, LIMIT = 30, 240  # seconds. A slow computer gets a lot of time, because starting again in the middle of work is no small thing


def answers(door, wait):
    """Asks what the page asks for, and with that everything that can be stuck: the door, the lock and the view."""
    link = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    link.settimeout(wait)
    try:
        link.connect(door)
        link.sendall(json.dumps({"op": "beat"}).encode() + b"\n")
        with link.makefile("rb") as f:
            return bool(json.loads(f.readline()))  # an answer with an error is one too: only silence counts
    except (OSError, ValueError):
        return False
    finally:
        link.close()


def watch(door, every=EVERY, limit=LIMIT, end=True, file=None):
    """Winds up the clock each time the helper answered. When it does not for too long, the clock runs out."""
    def go():
        while True:
            faulthandler.dump_traceback_later(limit, exit=end, file=file or sys.stderr)
            began = time.monotonic()
            while not answers(door, limit):
                time.sleep(min(every, 5))  # the clock goes on
            if time.monotonic() - began > every:
                log.warning("OneClickarr took %.0f seconds to answer", time.monotonic() - began)
            time.sleep(every)
    threading.Thread(target=go, daemon=True).start()
