"""Security updates for the computer itself, every day and by themselves.

Linux can do this on its own: with unattended-upgrades on Debian, Ubuntu and Mint, and with dnf-automatic on Fedora and its
relatives. OneClickarr switches that on, with one small file of its own, and then only looks at how it goes. So the updates
go on when OneClickarr is off, and nothing here has to know how to update a computer.

Looking happens through /host, which can only be read. What changes something runs as if it was typed on the computer itself.
"""
import contextlib
import datetime
import glob
import logging
import os
import re
import time
import zoneinfo

from . import engine, outside
from .drives import No
from .sysd import Systemd

log = logging.getLogger("helper")
HOST = os.environ.get("HOST_ROOT", "/host")
IMAGE = os.environ.get("ONECLICKARR_IMAGE", "oneclickarr:local")
FILE = "/etc/apt/apt.conf.d/zz-oneclickarr-security"
LOG = "/var/log/unattended-upgrades/unattended-upgrades.log"
DNF = "/etc/dnf/automatic.conf"
TIMERS = ("dnf5-automatic.timer", "dnf-automatic.timer", "dnf-automatic-install.timer")
LATE = 4 * 86400  # a computer that is on should have looked within this time
WAITS = 3 * 86400  # that long a restart may be open before there is a message

GET = """set -e
export DEBIAN_FRONTEND=noninteractive
[ -x /usr/bin/unattended-upgrade ] || {{ apt-get -q -o DPkg::Lock::Timeout=240 update || true; apt-get -q -y -o DPkg::Lock::Timeout=240 install --no-install-recommends unattended-upgrades; }}
cat > {file}.new <<'END'
{text}END
mv {file}.new {file}
n=0
until said=$(unattended-upgrade --dry-run --debug 2>&1) && echo "$said" | grep -i "allowed origins"; do
  n=$((n+1)); [ $n -lt 12 ] || {{ echo "$said" | tail -n 5; exit 1; }}
  sleep 10
done
systemctl enable --now apt-daily.timer apt-daily-upgrade.timer >/dev/null 2>&1 || true
"""
GET_DNF = f"""set -e
[ -e /usr/lib/systemd/system/dnf5-automatic.timer ] || [ -e /usr/lib/systemd/system/dnf-automatic.timer ] || dnf -y install dnf5-plugin-automatic || dnf -y install dnf-automatic
[ -e {DNF} ] || cp /usr/share/dnf5/dnf5-plugins/automatic.conf {DNF}
[ -e {DNF}.before-oneclickarr ] || cp {DNF} {DNF}.before-oneclickarr
grep -q '^upgrade_type' {DNF} && sed -i 's/^upgrade_type.*/upgrade_type = security/' {DNF} || sed -i 's/^\\[commands\\]/[commands]\\nupgrade_type = security/' {DNF}
grep -q '^apply_updates' {DNF} && sed -i 's/^apply_updates.*/apply_updates = yes/' {DNF} || sed -i 's/^\\[commands\\]/[commands]\\napply_updates = yes/' {DNF}
systemctl enable --now dnf5-automatic.timer 2>/dev/null || systemctl enable --now dnf-automatic.timer
"""


def sources(text):
    """([the sources of programs that did not work], is the one with the security updates among them)"""
    bad = re.findall(r"^(?:Err:\d+ |E: The repository '|[EW]: Failed to fetch )\w+://([^/\s]+)(\S*)(?: (\S+))?", text, re.M)
    return list(dict.fromkeys(host for host, *_ in bad)), any("-security" in f"{path} {suite}" for _, path, suite in bad)


def read(path):
    try:
        with open(HOST + path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def about():
    """Which Linux this is: {"id", "like", "name", "base", "code"}. base and code: whose security updates it takes, and of which release."""
    now = {k: v.strip().strip("\"'") for k, v in re.findall(r"^([A-Z_]+)=(.*)$", read("/etc/os-release") or read("/usr/lib/os-release"), re.M)}
    own, like = now.get("ID", ""), now.get("ID_LIKE", "").split()
    ubuntu, debian = now.get("UBUNTU_CODENAME"), now.get("DEBIAN_CODENAME")
    base, code = ("ubuntu", ubuntu) if ubuntu else ("debian", debian or now.get("VERSION_CODENAME")) if own in ("debian", "raspbian") or "debian" in like else ("", "")
    return {"id": own, "like": like, "name": now.get("PRETTY_NAME") or now.get("NAME") or "This computer", "base": base, "code": code if re.fullmatch(r"[a-z]{2,20}", code or "") else ""}


def belongs():
    """The system of a NAS, when its maker looks after the computer as a whole. UGOS calls itself Debian, so its name says nothing."""
    there = lambda *paths: any(os.path.exists(HOST + p) for p in paths)  # noqa: E731
    if there("/ugreen") or re.search(r"^OS_VERSION=", read("/etc/os-release"), re.M) and "UGREEN" in read("/sys/class/dmi/id/sys_vendor").upper():
        return "UGOS"
    return next((name for name, paths in (("TrueNAS", ("/usr/bin/midclt",)), ("Unraid", ("/etc/unraid-version",)), ("Synology DSM", ("/etc/synoinfo.conf",)), ("QNAP", ("/etc/config/uLinux.conf",)), ("OpenMediaVault", ("/etc/openmediavault",))) if there(*paths)), None)


def way(linux):
    """(how this computer can do it, why not)"""
    there = lambda *paths: any(os.path.exists(HOST + p) for p in paths)  # noqa: E731
    if belongs():
        return None, f"This is a NAS with {belongs()}, which takes care of its own updates. Look for automatic updates on the page of the NAS."
    if there("/run/ostree-booted"):
        return None, f"{linux['name']} updates itself as a whole, together with everything in it. Look for automatic updates in its own settings."
    if there("/usr/bin/apt-get", "/bin/apt-get") and linux["base"] and linux["code"]:
        return "apt", None
    if there("/usr/bin/dnf", "/usr/bin/dnf5") and linux["id"] in ("fedora", "rhel", "rocky", "almalinux"):
        return "dnf", None
    return None, f"{linux['name']} has no updates that are only for security, so OneClickarr can't switch them on. Update it by hand once a month."


def config(linux, on=True):
    """The one file OneClickarr adds. On Mint the usual settings match nothing, because they ask for security updates by Mint, which come from Ubuntu."""
    head = "// Written by OneClickarr: security updates for this computer. Change it on its page, under Settings, Updates.\n"
    if not on:
        return head + 'APT::Periodic::Unattended-Upgrade "0";\n'
    code = linux["code"]
    who = [f"origin=Ubuntu,archive={code}-security,label=Ubuntu", f"origin=UbuntuESMApps,archive={code}-apps-security", f"origin=UbuntuESM,archive={code}-infra-security"] if linux["base"] == "ubuntu" else [f"origin=Debian,codename={code}-security,label=Debian-Security", f"origin=Debian,codename={code},label=Debian-Security"]
    if linux["id"] == "raspbian":
        who = [f"origin=Raspbian,codename={code},label=Raspbian"]
    return head + 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\nUnattended-Upgrade::Origins-Pattern {\n' + "".join(f'  "{w}";\n' for w in who) + "};\n"


def settings():
    """Everything in the settings of apt, in the order apt reads it, without remarks."""
    names = sorted(n for n in glob.glob(f"{HOST}/etc/apt/apt.conf.d/*") if re.fullmatch(r"[\w-]+(\.conf)?|[\w.-]+\.conf", os.path.basename(n)))
    text = "\n".join(read(n[len(HOST):]) for n in [*names, f"{HOST}/etc/apt/apt.conf"])
    return re.sub(r'("[^"\n]*")|//[^\n]*|/\*.*?\*/|^\s*#[^\n]*', lambda m: m[1] or "", text, flags=re.M | re.S)


def value(text, name):
    """The last value of APT::Periodic::<name>, as apt would take it."""
    found = [(m.start(), m[1]) for m in re.finditer(rf'APT::Periodic::{name}\s+"([^"]*)"', text, re.I)]
    for block in re.finditer(r"APT::Periodic\s*\{(.*?)\}", text, re.I | re.S):
        found += [(block.start() + m.start(), m[1]) for m in re.finditer(rf'(?<![\w-]){name}\s+"([^"]*)"', block[1], re.I)]
    return max(found)[1] if found else "0"


def covers(text, linux):
    """Do these settings really let the security updates of this computer in?"""
    code, own = linux["code"], {"ubuntu": "Ubuntu", "debian": "Debian"}.get(linux["id"], linux["id"].capitalize())
    entries = [e for block in re.findall(r"Unattended-Upgrade::(?:Allowed-Origins|Origins-Pattern)(?:::)?\s*(\{(?:\"[^\"]*\"|[^}\"])*\}|\"[^\"]*\")", text) for e in re.findall(r'"([^"]*)"', block)]
    for e in entries:
        e = e.replace("${distro_id}", own).replace("${distro_codename}", code if linux["id"] in ("ubuntu", "debian", "raspbian") else "-").lower()
        if linux["base"] in e and code in e and ("security" in e) or linux["id"] == "raspbian" and "raspbian" in e:
            return True
    return False


def last_run(text, zone):
    """What the log says about the last real round: {"when", "ok", "what", "error"}, or None."""
    rounds = [r for r in re.split(r"(?m)^(?=\S+ \S+ INFO Starting unattended upgrades script)", text) if "Starting unattended upgrades" in r and "--dry-run" not in r]
    for r in reversed(rounds):
        when = datetime.datetime.strptime(r[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=zone).timestamp()
        names = re.search(r"INFO Packages that will be upgraded: (.*)", r)
        wrong = re.findall(r"^\S+ \S+ ERROR (.*)", r, re.M)
        done = re.search(r"INFO (All upgrades installed|No packages found)", r)
        if not done and not wrong and time.time() - when < 3 * 3600:
            continue  # still at it, so the one before counts
        return {"when": int(when), "ok": not wrong if done or wrong else None, "what": names[1].split() if names else [], "error": wrong[-1][:200] if wrong else ""}
    return None


def newer_kernel():
    """A kernel that was installed after the one that runs. Only for a Linux that doesn't say itself that it wants a restart."""
    number = lambda v: [int(x) for x in re.findall(r"\d+", v)]  # noqa: E731
    here = [os.path.basename(p)[8:] for p in glob.glob(f"{HOST}/boot/vmlinuz-*") if "rescue" not in p]
    return bool(here) and max(map(number, here)) > number(os.uname().release)


class Patches:
    def begin_patches(self):
        self.patches, self.patched_at = {}, 0

    def on_host(self, script, timeout):
        """Runs something as if it was typed on the computer itself. Only ever with a fixed text."""
        return engine.command(["run", "--rm", "--privileged", "--pid", "host", "--network", "host", "--label", "com.centurylinklabs.watchtower.enable=false", "--entrypoint", "nsenter", IMAGE, "-t", "1", "-m", "-u", "-n", "-i", "--", "sh", "-c", script], timeout=timeout)

    def look_at_patches(self):
        """How the security updates of this computer are doing. It only reads."""
        linux = about()
        how, why = way(linux)
        out = {"system": linux["name"], "can": bool(how), "why": why, "on": False, "mine": False, "last": None, "restart": False, "for": []}
        if how == "apt":
            text, mine = settings(), read(FILE)
            timer = True
            with contextlib.suppress(OSError), Systemd() as ask:
                timer = ask("apt-daily-upgrade.timer", "Unit", "ActiveState") in ("active", None)
            out["mine"] = bool(mine)
            out["on"] = os.path.exists(f"{HOST}/usr/bin/unattended-upgrade") and value(text, "Unattended-Upgrade") not in ("", "0") and value(text, "Update-Package-Lists") not in ("", "0") and timer and covers(text, linux)
            zone = datetime.UTC
            with contextlib.suppress(OSError, ValueError), open(os.path.join(HOST, "etc/localtime"), "rb") as f:
                zone = zoneinfo.ZoneInfo.from_file(f)
            with contextlib.suppress(ValueError):
                out["last"] = last_run(read(LOG + ".1")[-60000:] + read(LOG)[-200000:], zone)
            flag = None if outside.kind() else next((f for f in ("/run/reboot-required", "/var/run/reboot-required") if os.path.exists(HOST + f)), None)  # its Linux starts anew together with the computer
            if flag:
                out["restart"], out["for"] = int(os.stat(HOST + flag).st_mtime), sorted(set(read(flag + ".pkgs").split()))[:20]
        elif how == "dnf":
            text = read(DNF)
            out["mine"] = os.path.exists(f"{HOST}{DNF}.before-oneclickarr")
            with contextlib.suppress(OSError), Systemd() as ask:
                for timer in TIMERS:
                    if ask(timer, "Unit", "ActiveState") == "active":
                        out["on"] = bool(re.search(r"^apply_updates\s*=\s*(yes|true|1)", text, re.M | re.I)) or timer == "dnf-automatic-install.timer"
                        when, end = ask(timer, "Timer", "LastTriggerUSec"), ask(timer.replace(".timer", ".service"), "Service", "Result")
                        if when:
                            out["last"] = {"when": int(when / 1e6), "ok": end == "success", "what": [], "error": "" if end == "success" else str(end)}
                        break
            if newer_kernel():
                out["restart"] = max(int(os.path.getmtime(p)) for p in glob.glob(f"{HOST}/boot/vmlinuz-*"))
        self.patched_at = time.time()
        if out != self.patches:
            self.patches = out
            self.changed()

    def patch_trouble(self):
        """For the messages, see trouble() in care.py."""
        p, now, out = self.patches, time.time(), {}
        if not p.get("can"):
            return out
        last = p["last"]
        since = max((last or {}).get("when", 0), self.care("patches")["since"], now - self.up_for())
        wrong = False if not p["on"] else bool(last and last["ok"] is False) or now - since > LATE
        out[("patches", "run")] = (wrong, "patches", "The security updates of your server did not work", (last["error"] if last and last["error"] else "There was no round for some days.").rstrip(".") + ". Press Update now in OneClickarr, under Settings, Updates.", "The security updates of your server work again")
        out[("patches", "restart")] = (bool(p["restart"]) and not self.care("patches")["restart"] and now - p["restart"] > WAITS, "patches", "Your server needs a restart", "Some security updates only work after it. Everything starts again by itself.", "Your server was restarted")
        return out

    @staticmethod
    def up_for():
        try:
            return float(read("/proc/uptime").split()[0])
        except (IndexError, ValueError):
            return 0

    def op_patches(self, ask_):
        what = ask_.get("what")
        if what == "look":
            self.look_at_patches()
            return {}
        if what not in ("on", "off", "now", "restart"):
            raise No("Unknown request.")
        if not self.patches:
            self.look_at_patches()
        if what == "restart":
            if self.active() or self.saving:
                raise No("OneClickarr is busy just now. Restart when that is done.")
            return {"job": self.queue("Restarting your server", self.do_restart)}
        if not self.patches["can"]:
            raise No(self.patches["why"])
        if what == "now" and not self.patches["on"]:
            raise No("Switch the security updates on first.")
        return {"job": self.queue({"on": "Switching on security updates", "off": "Switching off security updates", "now": "Installing security updates"}[what], {"on": self.do_patches_on, "off": self.do_patches_off, "now": self.do_patches_now}[what])}

    def do_patches_on(self, job):
        linux = about()
        how, why = way(linux)
        self.step(job, "Setting up your Linux for it")
        worked, text = self.on_host(GET.format(file=FILE, text=config(linux)) if how == "apt" else GET_DNF, 900)
        if not worked:
            raise No(f"Your Linux said: {self.last_line(text)}")
        broken, _ = sources(text)
        self.look_at_patches()
        if not self.patches["on"]:
            raise No("It was set up, but something else on this computer switches it off again. Look in /etc/apt/apt.conf.d for a file that sets Unattended-Upgrade to 0." if how == "apt" else "It was set up, but its timer does not run.")
        self.keep_patches(True)
        self.tell_broken(job, broken)

    def tell_broken(self, job, broken):
        """Another maker's source, for example the one of a music player, does not stop the security updates of the system."""
        if broken:
            self.step(job, f"Your Linux can't use {' and '.join(broken[:3])}, where another program gets its updates. The security updates don't need it")

    def do_patches_off(self, job):
        self.step(job, "Changing the settings of your Linux")
        linux = about()
        if way(linux)[0] == "apt":
            self.on_host(f"rm -f {FILE}", 60)
            self.look_at_patches()
            worked, text = (True, "") if not self.patches["on"] else self.on_host(f"cat > {FILE} <<'END'\n{config(linux, False)}END\n", 60)  # it was on before OneClickarr came
        else:
            worked, text = self.on_host(f"systemctl disable --now {' '.join(TIMERS)} 2>/dev/null; [ ! -e {DNF}.before-oneclickarr ] || mv {DNF}.before-oneclickarr {DNF}; ! systemctl is-active -q dnf5-automatic.timer dnf-automatic.timer", 60)
        if not worked:
            raise No(f"Your Linux said: {self.last_line(text)}")
        self.look_at_patches()
        self.keep_patches(False)

    def keep_patches(self, on):
        self.set_care("patches", {**self.care("patches"), "on": on, "since": int(time.time())})

    def do_patches_now(self, job):
        self.step(job, "Your Linux gets and installs them. This can take some minutes")
        apt = way(about())[0] == "apt"
        began = time.time()
        worked, text = self.on_host("export DEBIAN_FRONTEND=noninteractive; apt-get -q -o DPkg::Lock::Timeout=240 update || true; unattended-upgrade" if apt else "systemctl start dnf5-automatic.service 2>/dev/null || systemctl start dnf-automatic.service", 3600)
        self.look_at_patches()
        last = self.patches["last"] or {}
        if not worked or last.get("when", 0) > began - 120 and last.get("ok") is False:
            raise No(f"Your Linux said: {last.get('error') or self.last_line(text)}")
        broken, vital = sources(text)
        if vital:
            raise No(f"The security updates could not be looked up: {broken[0]} does not answer as it should. Is this computer online? Try it again later.")
        n = len(last.get("what", [])) if last.get("when", 0) > began - 120 else 0
        self.step(job, f"Installed {n} update{'' if n == 1 else 's'}" if n else "Everything is up to date" if apt else "Done")
        self.tell_broken(job, broken)

    @staticmethod
    def last_line(text):
        lines = [x.strip() for x in text.splitlines() if x.strip()]
        for wanted in (r"(E|Error)\b", r".*\b(errors?|failed|failure|cannot|can't|unable|could not|no such)\b"):  # dnf ends with a table of numbers, whatever happened
            got = next((x for x in reversed(lines) if re.match(wanted, x, re.I)), None)
            if got:
                return got[:240]
        return lines[-1][:240] if lines else "nothing"

    def do_restart(self, job, why="Asked for on the page"):
        self.step(job, "Your server restarts now. Your apps come back by themselves after a few minutes")
        with self.lock:
            self.state["restarted"] = {"when": int(time.time()), "for": self.patches.get("restart") or 0}
            self.save()
        self.note(f"Restarted the server. {why}")
        time.sleep(3)  # so that the page still hears it
        worked, text = self.on_host("systemctl reboot || shutdown -r now || reboot", 60)
        if not worked and "timeout" not in text.lower():
            raise No(f"Your Linux said: {self.last_line(text)}")

    def restart_due(self):
        """A restart at night, only when one is wanted. If the last one did not help, it does not try the same again."""
        p = self.patches
        return bool(self.care("patches")["restart"] and p.get("restart") and self.state.get("restarted", {}).get("for") != p["restart"] and self.up_for() > 3600)
