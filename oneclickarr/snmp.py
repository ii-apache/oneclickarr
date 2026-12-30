"""How a NAS is doing, asked with SNMP version 2c. Nearly every NAS speaks it once it is switched on in its settings."""
import re
import secrets
import socket

SYSTEM, HOST = "1.3.6.1.2.1.1", "1.3.6.1.2.1.25"
CARDS = "1.3.6.1.2.1.31.1.1.1"  # name .1, bytes in .6, bytes out .10
LINUX = "1.3.6.1.4.1.2021"  # memory .4, processor .11
SYNOLOGY, QNAP = "1.3.6.1.4.1.6574", "1.3.6.1.4.1.24681.1.2"


# ---- The language: every value is a kind, a length and the bytes ----

def _pack(kind, body):
    size = len(body)
    if size < 128:
        return bytes([kind, size]) + body
    length = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([kind, 0x80 | len(length)]) + length + body


def _number(n):
    return _pack(2, n.to_bytes(n.bit_length() // 8 + 1, "big", signed=True))


def _name(oid):
    first, second, *rest = map(int, oid.split("."))
    out = [first * 40 + second]
    for n in rest:
        piece = [n & 127]
        while n := n >> 7:
            piece.append(n & 127 | 128)
        out += reversed(piece)
    return _pack(6, bytes(out))


def _open(raw, at=0):
    """(kind, body, where the next one starts)"""
    kind, size = raw[at], raw[at + 1]
    at += 2
    if size & 128:
        count = size & 127
        size, at = int.from_bytes(raw[at:at + count], "big"), at + count
    if at + size > len(raw):
        raise ValueError("cut off")
    return kind, raw[at:at + size], at + size


def _all(raw):
    at = 0
    while at < len(raw):
        kind, body, at = _open(raw, at)
        yield kind, body


def _value(kind, body):
    if kind == 2:
        return int.from_bytes(body, "big", signed=True)
    if kind in (0x41, 0x42, 0x43, 0x46):
        return int.from_bytes(body, "big")
    if kind == 6:
        out, n = [body[0] // 40, body[0] % 40], 0
        for b in body[1:]:
            n = n << 7 | b & 127
            if not b & 128:
                out.append(n)
                n = 0
        return ".".join(map(str, out))
    return body.decode("utf-8", "replace").strip("\0 ") if kind == 4 else None


def question(word, oids, number, many=0):
    """many: how many lines of a table to send at once. 0 asks for exactly these."""
    names = _pack(0x30, b"".join(_pack(0x30, _name(o) + b"\x05\x00") for o in oids))
    return _pack(0x30, _number(1) + _pack(4, word.encode()) + _pack(0xA5 if many else 0xA0, _number(number) + _number(0) + _number(many) + names))


def answer(raw, number):
    """[(oid, value)]. None as value: the NAS has nothing by this name."""
    _, version, body = [b for _, b in _all(_open(raw)[1])]
    del version
    got, _, _, found = [b for _, b in _all(body)]
    if int.from_bytes(got, "big", signed=True) != number:
        raise ValueError("an answer to another question")
    out = []
    for _, pair in _all(found):
        (_, oid), (kind, value) = _all(pair)
        out.append((_value(6, oid), _value(kind, value)))
    return out


class Nas:
    def __init__(self, host, word, port=161, timeout=2):
        self.word, self.pipe = word, socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.pipe.settimeout(timeout)
        self.pipe.connect((host, port))

    def ask(self, oids, many=0):
        number = secrets.randbelow(1 << 30)
        for turn in range(2):
            self.pipe.send(question(self.word, oids, number, many))
            try:
                while True:
                    try:
                        return answer(self.pipe.recv(65535), number)
                    except (ValueError, IndexError):
                        continue
            except TimeoutError:
                if turn:
                    raise
        return []

    def get(self, *oids):
        return dict(self.ask(oids))

    def table(self, oid):
        """{the rest of the name: value} for everything below a name."""
        out, last = {}, oid
        for _ in range(40):
            for name, value in self.ask([last], 25):
                if not name.startswith(oid + ".") or value is None and name in out or name == last:
                    return out
                out[name[len(oid) + 1:]] = value
                last = name
        return out

    def close(self):
        self.pipe.close()


# ---- What it means ----

RAID = {1: ("Healthy", "running"), 2: ("Repairing", "busy"), 3: ("Migrating", "busy"), 4: ("Expanding", "busy"), 5: ("Deleting", "busy"), 6: ("Creating", "busy"), 7: ("Syncing", "busy"), 8: ("Checking", "busy"), 9: ("Assembling", "busy"), 10: ("Stopping", "busy"), 11: ("Degraded", "problem"), 12: ("Crashed", "problem")}
DISK = {1: ("Healthy", "running"), 2: ("Not used yet", "running"), 3: ("Not used yet", "running"), 4: ("Needs repair", "problem"), 5: ("Failed", "problem")}
WHOLE = re.compile(r"/(volume\d+|share/[^/]+|mnt/[^/]+)$")


def columns(rows):
    """{"2.1": x} -> {"1": {2: x}}: a table by its rows."""
    out = {}
    for name, value in rows.items():
        column, _, row = name.partition(".")
        out.setdefault(row, {})[int(column)] = value
    return out


def volumes(rows):
    found, seen = [], set()
    disks = [r for r in columns(rows).values() if str(r.get(2, "")).endswith(".25.2.1.4") and r.get(4) and r.get(5)]
    named = [r for r in disks if WHOLE.fullmatch(r.get(3) or "")]
    for r in named or disks:
        # a disk of more than 8 TB does not fit in this old number and comes out negative
        whole, used = (r[k] % (1 << 32) * r[4] for k in (5, 6))
        if whole < 20e9 or (whole, used) in seen:
            continue
        seen.add((whole, used))
        found.append({"name": (r.get(3) or "Disk").rsplit("/", 1)[-1] or "System", "size": whole, "free": max(0, whole - used)})
    return found[:12]


def health(nas):
    """Everything a NAS tells about itself. Raises TimeoutError when it does not answer."""
    start = nas.get(f"{SYSTEM}.5.0", f"{HOST}.1.1.0", f"{SYSTEM}.3.0", *(f"{LINUX}.4.{n}.0" for n in (5, 6, 14, 15)), f"{LINUX}.11.11.0", f"{SYNOLOGY}.1.2.0", f"{QNAP}.6.0")
    out = {"called": start.get(f"{SYSTEM}.5.0") or "", "uptime": (start.get(f"{HOST}.1.1.0") or start.get(f"{SYSTEM}.3.0") or 0) // 100}
    cores = [v for v in nas.table(f"{HOST}.3.3.1.2").values() if isinstance(v, int)]
    idle = start.get(f"{LINUX}.11.11.0")
    if cores or idle is not None:
        out["cpu"] = round(sum(cores) / len(cores)) if cores else 100 - idle
    stores = nas.table(f"{HOST}.2.3.1")
    whole, free, *cached = (start.get(f"{LINUX}.4.{n}.0") for n in (5, 6, 14, 15))
    if whole and free is not None:
        out["memory_all"], out["memory"] = whole * 1024, max(0, whole - free - sum(c or 0 for c in cached)) * 1024
    else:
        ram = next((r for r in columns(stores).values() if str(r.get(2, "")).endswith(".25.2.1.2") and r.get(5)), None)
        if ram:
            out["memory_all"], out["memory"] = ram[5] * ram[4], ram[6] * ram[4]
    out["volumes"] = volumes(stores)
    heat = start.get(f"{SYNOLOGY}.1.2.0") or start.get(f"{QNAP}.6.0")
    heat = re.match(r"\d+", str(heat or ""))
    if heat and 0 < int(heat[0]) < 120:
        out["heat"] = int(heat[0])
    names, came, went = (nas.table(f"{CARDS}.{n}") for n in (1, 6, 10))
    busiest = max((k for k in names if not re.match(r"lo|docker|veth|br-|tun|sit|ip6", names[k] or "lo")), key=lambda k: (came.get(k) or 0) + (went.get(k) or 0), default=None)
    if busiest is not None:
        out["moved"] = [came.get(busiest) or 0, went.get(busiest) or 0]
    out["disks"], out["arrays"] = [], []
    if start.get(f"{SYNOLOGY}.1.2.0"):
        for r in columns(nas.table(f"{SYNOLOGY}.2.1.1")).values():
            word, state = DISK.get(r.get(5), ("Unknown", "busy"))
            out["disks"].append({"name": r.get(2) or "Disk", "text": r.get(3) or "", "heat": r.get(6), "word": word, "state": state})
        for r in columns(nas.table(f"{SYNOLOGY}.3.1.1")).values():
            word, state = RAID.get(r.get(3), ("Unknown", "busy"))
            out["arrays"].append({"name": r.get(2) or "Array", "word": word, "state": state})
    else:
        for r in columns(nas.table(f"{QNAP}.11.1")).values():
            if r.get(4) in (None, -5):  # no disk in this slot
                continue
            fine = r[4] == 0 and str(r.get(7) or "GOOD").upper() in ("GOOD", "NORMAL", "--")
            warm = re.match(r"\d+", str(r.get(3) or ""))
            out["disks"].append({"name": r.get(2) or "Disk", "text": r.get(5) or "", "heat": int(warm[0]) if warm else None, "word": "Healthy" if fine else "Needs a look", "state": "running" if fine else "problem"})
    return out
