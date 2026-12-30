"""Reads the WireGuard file (.conf) a VPN company gives its customers."""
import base64
import binascii
import ipaddress
import re
import socket

HOST = re.compile(r"[A-Za-z0-9.-]{1,253}")


class BadFile(ValueError):
    """The file can't be used. The text is shown to the person."""


def _key(text, what):
    try:
        if len(base64.b64decode(text, validate=True)) == 32:
            return text
    except (binascii.Error, ValueError):
        pass
    raise BadFile(f"The {what} in this file is damaged. Download the file again.")


def read(text):
    """Turns the file into the values the VPN app needs."""
    part, found = "", {}
    for line in text.replace("\r", "\n").split("\n"):
        line = line.split("#", 1)[0].strip()
        if line.startswith("["):
            part = line.strip("[]").lower()
        elif "=" in line:
            key, value = (s.strip() for s in line.split("=", 1))
            found.setdefault((part, key.lower()), value)
    if ("interface", "privatekey") not in found:
        if "openvpn" in text.lower() or "\nremote " in text or "<ca>" in text:
            raise BadFile("This is an OpenVPN file. Choose WireGuard on your VPN's website and download that file instead.")
        raise BadFile("This is not a WireGuard file. It should end in .conf and contain a line that starts with PrivateKey.")
    for need, name in ((("peer", "publickey"), "PublicKey"), (("peer", "endpoint"), "Endpoint"), (("interface", "address"), "Address")):
        if not found.get(need):
            raise BadFile(f"This file has no {name} line. Download it again, or pick another server.")
    # The address the VPN gave this customer. Only IPv4: many home networks and Docker have no IPv6.
    ours = []
    for piece in found[("interface", "address")].split(","):
        try:
            net = ipaddress.ip_interface(piece.strip())
        except ValueError as e:
            raise BadFile("The Address line in this file can't be read.") from e
        if net.version == 4:
            ours.append(str(net))
    if not ours:
        raise BadFile("This file only has an IPv6 address. Pick a server with IPv4.")
    host, _, port = found[("peer", "endpoint")].rpartition(":")
    if not port.isdigit() or not 0 < int(port) < 65536 or not HOST.fullmatch(host):
        raise BadFile("The Endpoint line in this file can't be read.")
    return {
        "private_key": _key(found[("interface", "privatekey")], "private key"),
        "public_key": _key(found[("peer", "publickey")], "public key"),
        "preshared_key": _key(found[("peer", "presharedkey")], "preshared key") if found.get(("peer", "presharedkey")) else "",
        "addresses": ",".join(ours), "endpoint_host": host, "endpoint_port": port, "endpoint_ip": lookup(host),
    }


def lookup(host):
    """The VPN app wants a number, not a name."""
    try:
        return str(ipaddress.IPv4Address(host))
    except ValueError:
        pass
    try:
        return socket.getaddrinfo(host, None, socket.AF_INET)[0][4][0]
    except OSError as e:
        raise BadFile(f"The VPN server {host} can't be found. Check this server's internet connection, or pick another VPN server.") from e
