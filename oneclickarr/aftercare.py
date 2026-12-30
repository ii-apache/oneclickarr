"""The first hour in which OneClickarr may change something on a computer that was in use before.

It remembers which containers of the person ran when "Only look" was switched off. When one of them stops running, OneClickarr goes back to
only looking, so that nothing can get worse, and says which one it is. Containers that the person stops with OneClickarr do not count."""
import logging
import time

from . import engine

log = logging.getLogger("helper")
LONG = 3600
LOOKS = 3  # so many looks in a row, a minute apart, before it says that something is wrong. An app may start again for an update


def name_of(c):
    return min((n.lstrip("/") for n in c.get("Names") or ["?"]), key=lambda n: n.count("/"))


def theirs(found):
    """The containers that are not OneClickarr's: name, and whether each one runs as it should."""
    out = {}
    for c in found:
        labels = c.get("Labels") or {}
        if engine.LABEL in labels or "oneclickarr.brief" in labels or labels.get("com.docker.compose.project") == "oneclickarr" or labels.get("com.docker.compose.oneoff") == "True":
            continue
        out[name_of(c)] = c.get("State") == "running" and "(unhealthy)" not in c.get("Status", "")
    return out


class Aftercare:
    """The part of the helper that watches over them."""

    def aftercare_begins(self):
        were = sorted(n for n, well in theirs(engine.containers()).items() if well)
        with self.lock:
            self.state.pop("harmed", None)
            self.state["aftercare"] = {"since": int(time.time()), "were": were, "ill": {}}
            self.save()

    def stopped_on_purpose(self):
        """The containers of apps that somebody stopped with OneClickarr"""
        return {self.container(a) for a, own in self.state["apps"].items() if own.get("off") and own.get("there")}

    def aftercare(self):
        """Once a minute"""
        now = self.state.get("aftercare")
        if not now or self.state.get("look_only") or self.active():
            return
        there, fine = theirs(engine.containers()), self.stopped_on_purpose()
        ill = {n: now["ill"].get(n, 0) + 1 for n in now["were"] if not there.get(n) and n not in fine}
        bad = sorted(n for n, looks in ill.items() if looks >= LOOKS)
        with self.lock:
            now["ill"] = ill
            if bad:
                self.state.pop("aftercare", None)
                self.state["look_only"] = True
                self.state["harmed"] = {"names": bad, "when": int(time.time())}
            elif not ill and time.time() - now["since"] > LONG:
                self.state.pop("aftercare", None)
            self.save()
        if bad:
            log.warning("Stopped running after Only look was switched off: %s. Only looking again", ", ".join(bad))
            self.note(f"Look only: on, because {', '.join(bad)} stopped running")
            self.tell_owner(f"{bad[0]} stopped running" if len(bad) == 1 else f"{len(bad)} containers stopped running", f"{', '.join(bad)} ran before OneClickarr was allowed to change anything. To be safe, OneClickarr only looks again.", "app")
        elif "aftercare" not in self.state:
            self.note(f"All {len(now['were'])} containers from before ran well in the first hour")
