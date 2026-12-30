"""Leads from the pages of download apps that hide behind somebody's own Gluetun to the outside of it.

An app in the network of another container can only be reached through ports that container was started with, and those
are in the person's own compose file. So two small doors stand next to each other: "in" shares Gluetun's network and
only talks to the apps there, "out" is in OneClickarr's network and has their ports. A socket file joins them. No
download goes this way, only the pages: whatever the apps fetch leaves through Gluetun, or not at all.
"""
import contextlib
import os
import socket
import sys
import threading

DOOR = os.environ.get("DOOR", "/tunnel/door.sock")
PORTS = [int(p) for p in os.environ.get("PORTS", "").split(",") if p]


def carry(a, b):
    with contextlib.suppress(OSError):
        while part := a.recv(65536):
            b.sendall(part)
    for s, how in ((a, socket.SHUT_RD), (b, socket.SHUT_WR)):
        with contextlib.suppress(OSError):
            s.shutdown(how)


def join(a, b):
    back = threading.Thread(target=carry, args=(b, a), daemon=True)
    back.start()
    carry(a, b)
    back.join()


def inside(a):
    """The first two bytes say which port is meant."""
    with a, contextlib.suppress(OSError):
        a.settimeout(10)
        want = a.recv(2, socket.MSG_WAITALL)
        a.settimeout(None)
        if len(want) == 2 and int.from_bytes(want, "big") in PORTS:
            with socket.create_connection(("127.0.0.1", int.from_bytes(want, "big")), 10) as b:
                b.settimeout(None)
                join(a, b)


def outside(a, port):
    with a, contextlib.suppress(OSError), socket.socket(socket.AF_UNIX) as b:
        b.connect(DOOR)
        b.sendall(port.to_bytes(2, "big"))
        join(a, b)


def listen(door, work, *more):
    door.listen(64)
    while True:
        a, _ = door.accept()
        threading.Thread(target=work, args=(a, *more), daemon=True).start()


def main(side):
    threading.stack_size(128 * 1024)
    if side == "in":
        with contextlib.suppress(FileNotFoundError):
            os.unlink(DOOR)
        door = socket.socket(socket.AF_UNIX)
        door.bind(DOOR)
        listen(door, inside)
    doors = [threading.Thread(target=listen, args=(socket.create_server(("", port)), outside, port)) for port in PORTS]
    for d in doors:
        d.start()


if __name__ == "__main__":
    main(sys.argv[1])
