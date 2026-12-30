"""The easy addresses in this computer's own list of names, /etc/hosts.

Other devices ask AdGuard Home for them. This computer can't rely on that alone: when AdGuard Home is slow or restarts, Linux goes on with
its spare name server, which has never heard of oneclickarr.home, and stays with it. From its own list the names always open.
OneClickarr only ever touches the lines between its two marks.
"""
import base64
import hashlib
import logging
import os
import re
import time

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
FILE = "/etc/hosts"
FIRST, LAST = "# OneClickarr: easy addresses. These lines are kept by OneClickarr", "# OneClickarr: end of the easy addresses"
LINE = re.compile(r"\d{1,3}(\.\d{1,3}){3} ([a-z0-9-]+\.)+[a-z0-9-]+")
# The new list is made beside the old one and takes its place in one step, so a power cut leaves either of them whole.
# Somebody else can have changed it in the meantime. Then nothing is done, and the next look comes soon
PUT = """set -e
f={file}; n=$f.oneclickarr-new
[ -f $f ] && [ ! -L $f ] || exit 3
[ "$(sha256sum < $f | cut -d' ' -f1)" = {mark} ] || exit 4
cp -a $f $n
echo {text} | base64 -d > $n
[ "$(sha256sum < $n | cut -d' ' -f1)" = {after} ] || {{ rm -f $n; exit 5; }}
sync
mv $n $f 2>/dev/null || {{ cat $n > $f; rm -f $n; }}
"""


def without(lines):
    """The list as the person has it."""
    out, inside = [], False
    for n, line in enumerate(lines):
        if line == FIRST:
            inside = True
        elif inside and line == LAST:
            inside = False
        elif inside and not LINE.fullmatch(line):  # the end mark is gone. What does not look like ours belongs to the person
            inside = False
            out.append(line)
        elif not inside and line != LAST:
            out.append(line)
    return out


def filled(text, names):
    """The whole list with these names: {"sonarr.home": "192.0.2.5"}. A name that the person wrote down already stays theirs."""
    own = without(text.splitlines())
    theirs = {word.lower() for line in own for word in line.split("#")[0].split()[1:]}
    ours = [f"{at} {name}" for name, at in sorted(names.items()) if name not in theirs and LINE.fullmatch(f"{at} {name}")]
    return "\n".join([*own, *([FIRST, *ours, LAST] if ours else [])]) + "\n" if own or ours else ""


class OwnList:
    list_missed, list_due = 0, 0  # where it does not work, such as in some containers, it is tried less and less often

    def keep_own_list(self):
        """Every minute, but it only reads a small file as long as everything is right."""
        at = HOST + FILE
        if self.nas_system() or os.path.islink(at) or not os.path.isfile(at):
            return
        with open(at, encoding="utf-8", errors="surrogateescape", newline="") as f:
            text = f.read()
        if "\r" in text:  # not made by Linux, so better left alone
            return
        names = self.state.get("names", {}).get("told", {}) if self.care("names")["on"] else {}
        new = filled(text, names)
        if not names and FIRST not in text or new == text or time.time() < self.list_due:
            return
        old, new = (t.encode("utf-8", "surrogateescape") for t in (text, new))
        worked, said = self.on_host(PUT.format(file=FILE, mark=hashlib.sha256(old).hexdigest(), after=hashlib.sha256(new).hexdigest(), text=base64.b64encode(new).decode()), 60)
        self.list_missed = 0 if worked else self.list_missed + 1
        self.list_due = 0 if worked else time.time() + min(120 * 3 ** self.list_missed, 86400)
        if worked:
            log.info("This computer knows %s easy addresses by itself now", len(names)) if names else log.info("The easy addresses are out of this computer's own list")
        else:
            log.warning("The easy addresses could not be written into this computer's own list: %s", said[-200:])
