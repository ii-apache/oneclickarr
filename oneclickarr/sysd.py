"""Asks systemd, the program that starts everything on most Linux computers, how a timer or service is doing.

It only reads. systemd listens for the administrator on a socket of its own, in the language of D-Bus, of which this
speaks just enough for one question: what is this property of that unit?
"""
import contextlib
import os
import re
import socket
import struct

HOST = os.environ.get("HOST_ROOT", "/host")
DOOR = f"{HOST}/run/systemd/private"
FORMS = {"y": "B", "b": "I", "n": "h", "q": "H", "i": "i", "u": "I", "x": "q", "t": "Q", "d": "d"}


def _pad(data, to):
    return data + b"\0" * (-len(data) % to)


def _text(value):
    raw = value.encode()
    return struct.pack("<I", len(raw)) + raw + b"\0"


def place(unit):
    """'my-backup.timer' -> its place in systemd"""
    return "/org/freedesktop/systemd1/unit/" + re.sub(rb"[^A-Za-z0-9]", lambda m: b"_%02x" % m[0][0], unit.encode()).decode()


def question(serial, unit, kind, name):
    body = _pad(_text(f"org.freedesktop.systemd1.{kind}"), 4) + _text(name)
    head = b""
    for code, sign, value in ((1, "o", place(unit)), (2, "s", "org.freedesktop.DBus.Properties"), (3, "s", "Get"), (6, "s", "org.freedesktop.systemd1"), (8, "g", "ss")):
        head = _pad(head, 8) + bytes([code, 1]) + sign.encode() + b"\0"
        head = head + b"\x02ss\0" if sign == "g" else _pad(head, 4) + _text(value)
    return _pad(struct.pack("<cBBBIII", b"l", 1, 0, 1, len(body), serial, len(head)) + head, 8) + body


def value_in(body):
    """The one simple value an answer holds."""
    size = body[0]
    sign, at = body[1:1 + size].decode(), size + 2
    if sign in ("s", "o"):
        at += -at % 4
        length = struct.unpack_from("<I", body, at)[0]
        return body[at + 4:at + 4 + length].decode(errors="replace")
    form = FORMS[sign]
    wide = struct.calcsize(form)
    return struct.unpack_from("<" + form, body, at + -at % wide)[0]


class Systemd:
    """with Systemd() as ask: ask("x.timer", "Timer", "LastTriggerUSec"). OSError when there is no systemd, None when it does not say."""

    def __enter__(self):
        self.link, self.serial = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM), 0
        try:
            self.link.settimeout(4)
            self.link.connect(DOOR)
            self.link.sendall(b"\0AUTH EXTERNAL " + str(os.getuid()).encode().hex().encode() + b"\r\n")
            self.file = self.link.makefile("rb")
            if not self.file.readline().startswith(b"OK"):
                raise OSError("systemd does not talk to this program")
            self.link.sendall(b"BEGIN\r\n")
        except OSError:
            self.link.close()
            raise
        return self.ask

    def __exit__(self, *_):
        with contextlib.suppress(OSError):
            self.file.close()
        self.link.close()

    def _read(self, size):
        got = self.file.read(size)
        if len(got) != size:
            raise OSError("systemd closed the line")
        return got

    def ask(self, unit, kind, name):
        self.serial += 1
        self.link.sendall(question(self.serial, unit, kind, name))
        while True:
            top = self._read(16)
            if top[:1] != b"l":
                raise OSError("unknown answer")
            length, _, fields = struct.unpack_from("<III", top, 4)
            if length > 1 << 20 or fields > 1 << 16:
                raise OSError("unknown answer")
            head, body = self._read(fields + -fields % 8), self._read(length)
            if top[1] not in (2, 3) or struct.pack("<I", self.serial) not in head:
                continue  # news about something else
            if top[1] == 3:
                return None
            with contextlib.suppress(KeyError, IndexError, struct.error, UnicodeDecodeError):
                return value_in(body)
            return None
