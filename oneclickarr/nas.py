"""Finds network drives. Runs in a short-lived container on the home network, and prints what it found as JSON."""
import concurrent.futures
import ipaddress
import json
import socket
import struct
import sys

KINDS = {445: "smb", 2049: "nfs"}


def own_networks():
    """The home networks this computer is on: [(its address, network)]"""
    out = []
    with open("/proc/net/fib_trie", encoding="ascii") as f:
        lines = f.read().splitlines()
    mine = {lines[n - 1].split()[-1] for n, line in enumerate(lines) if "/32 host LOCAL" in line}
    with open("/proc/net/route", encoding="ascii") as f:
        for line in list(f)[1:]:
            card, where, gate, _, _, _, _, mask = line.split()[:8]
            if gate != "00000000" or where == "00000000" or card.startswith(("docker", "br-", "veth", "tailscale", "wg", "tun", "virbr", "zt")):
                continue
            net = ipaddress.ip_network((int(where, 16).to_bytes(4, "little"), bin(int(mask, 16)).count("1")))
            for address in sorted(mine):
                if ipaddress.ip_address(address) in net and net.is_private and net.prefixlen >= 16:
                    out.append((address, net if net.prefixlen >= 22 else ipaddress.ip_network(f"{address}/24", strict=False)))
    return out


def open_ports(address):
    out = []
    for port, kind in KINDS.items():
        try:
            socket.create_connection((address, port), 0.6).close()
            out.append(kind)
        except OSError:
            pass
    return out


def windows_name(address):
    """The name a NAS tells Windows computers."""
    ask = struct.pack(">HHHHHH", 7, 0, 1, 0, 0, 0) + b"\x20" + b"CK" + b"A" * 30 + b"\x00" + struct.pack(">HH", 0x21, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(0.7)
        try:
            s.sendto(ask, (address, 137))
            said = s.recv(2000)
            for n in range(said[56]):
                name, kind, flags = said[57 + 18 * n:72 + 18 * n], said[72 + 18 * n], said[73 + 18 * n]
                if kind == 0x20 or kind == 0 and not flags & 0x80:
                    return name.decode("ascii", "replace").strip()
        except (OSError, IndexError):
            return ""
    return ""


def name_of(address):
    name = windows_name(address)
    if not name:
        try:
            name = socket.gethostbyaddr(address)[0].split(".")[0]
        except OSError:
            name = ""
    return name if name.isprintable() else ""


def find():
    out = {}
    own = own_networks()
    skip = {a for a, _ in own}
    with concurrent.futures.ThreadPoolExecutor(128) as pool:
        places = [str(a) for _, net in own for a in net.hosts() if str(a) not in skip]
        for address, kinds in zip(places, pool.map(open_ports, places)):
            if kinds:
                out[address] = kinds
        names = dict(zip(out, pool.map(name_of, out)))
    return [{"host": a, "name": names[a] or a, "kinds": k} for a, k in out.items()]


def smb_shares(host, user, password):
    from smb.smb_structs import OperationFailure
    from smb.SMBConnection import SMBConnection
    link = SMBConnection(user or "guest", password or "", "oneclickarr", windows_name(host) or host, use_ntlm_v2=True, is_direct_tcp=True)
    try:
        if not link.connect(host, 445, timeout=10):
            return {"error": "login"}
        return {"shares": sorted(s.name for s in link.listShares(timeout=15) if s.type == 0 and not s.name.endswith("$"))}
    except OperationFailure:
        return {"error": "login"}
    finally:
        link.close()


def _rpc(host, port, program, version, what, body=b""):
    """One question in the old language NFS uses for its list of folders."""
    call = struct.pack(">IIIIII", 7, 0, 2, program, version, what) + struct.pack(">IIII", 0, 0, 0, 0) + body
    with socket.create_connection((host, port), 5) as s:
        s.sendall(struct.pack(">I", 0x80000000 | len(call)) + call)
        said, last = b"", False
        while not last:
            head = _exactly(s, 4)
            size = struct.unpack(">I", head)[0]
            last = bool(size & 0x80000000)
            said += _exactly(s, size & 0x7FFFFFFF)
            if len(said) > 1_000_000:
                raise OSError("too much")
    return said[24:]


def _exactly(s, size):
    out = b""
    while len(out) < size:
        more = s.recv(size - len(out))
        if not more:
            raise OSError("cut off")
        out += more
    return out


def _text(said, at):
    size = struct.unpack_from(">I", said, at)[0]
    return said[at + 4:at + 4 + size].decode("utf-8", "replace"), at + 4 + (size + 3) // 4 * 4


def nfs_shares(host):
    port = struct.unpack(">I", _rpc(host, 111, 100000, 2, 3, struct.pack(">IIII", 100005, 3, 6, 0))[:4])[0]  # where is mountd?
    said, at, out = _rpc(host, port, 100005, 3, 5), 0, []
    while struct.unpack_from(">I", said, at)[0]:
        folder, at = _text(said, at + 4)
        out.append(folder)
        while struct.unpack_from(">I", said, at)[0]:  # who may use it
            _, at = _text(said, at + 4)
        at += 4
    return {"shares": sorted(out)}


def main():
    ask = json.loads(sys.stdin.read() or "{}")
    try:
        if ask.get("what") == "find":
            return {"found": find()}
        if ask["kind"] == "nfs":
            return nfs_shares(ask["host"])
        return smb_shares(ask["host"], ask.get("user"), ask.get("password"))
    except Exception as e:  # the page can always go on with a folder name typed by hand
        return {"error": "away", "why": f"{type(e).__name__}: {e}"[:200]}


if __name__ == "__main__":
    print(json.dumps(main()))
