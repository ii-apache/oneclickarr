"""Port 53: a program that only answers the computer itself is no reason to refuse AdGuard Home."""
import ipaddress
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from oneclickarr import catalog, engine, helper  # noqa: E402

HOME = "192.0.2.5"


def row(address, listens=True, port=53):
    raw = ipaddress.ip_address(address).packed
    at = "".join(raw[i:i + 4][::-1].hex().upper() for i in range(0, len(raw), 4))
    return f"   0: {at}:{port:04X} 00000000:0000 {'0A' if listens else '01'} 0 0 0\n"


class Port53(unittest.TestCase):
    def setUp(self):
        self.dir = self.enterContext(tempfile.TemporaryDirectory())
        self.containers = []
        self.enterContext(mock.patch.object(helper, "HOST", self.dir))
        self.enterContext(mock.patch.object(helper.Desk, "own_addresses", staticmethod(lambda: [HOME])))
        self.enterContext(mock.patch.object(engine, "containers", lambda: self.containers))
        self.enterContext(mock.patch.object(engine, "mine", lambda *_: {}))

    def taken(self, *listens, programs=(), **more):
        os.makedirs(f"{self.dir}/proc/1/net", exist_ok=True)
        for name in ("tcp", "tcp6", "udp", "udp6"):
            with open(f"{self.dir}/proc/1/net/{name}", "w", encoding="ascii") as f:
                f.write("head\n" + "".join(r if isinstance(r, str) and r.startswith(" ") else row(r) for r in listens if (":" in str(r).split(" 0")[0] and not str(r).startswith(" ")) == name.endswith("6") and (name.startswith("tcp") or not str(r).startswith(" "))))
        for i, name in enumerate(programs):
            os.makedirs(f"{self.dir}/proc/{i + 10}", exist_ok=True)
            with open(f"{self.dir}/proc/{i + 10}/comm", "w", encoding="ascii") as f:
                f.write(name + "\n")
        desk = types.SimpleNamespace(state={"apps": more.get("apps", {})}, apps=catalog.load()[1], dns_at=helper.Desk.dns_at, own_addresses=helper.Desk.own_addresses, heard_53=helper.Desk.heard_53, who_53=helper.Desk.who_53)
        return helper.Desk.ports_taken(desk, but=more.get("but", ())).get(53), helper.Desk.dns_at()

    def test_only_the_computer_itself(self):
        self.assertEqual(self.taken(), (None, []))
        self.assertEqual(self.taken("127.0.0.53", "127.0.0.54"), (None, [HOME]))  # systemd-resolved
        self.assertEqual(self.taken("127.0.0.1", "::1"), (None, [HOME]))  # a NAS of UGREEN
        self.assertEqual(self.taken("127.0.0.1", "::1", "192.100.0.1", "192.100.1.1"), (None, [HOME]))  # with its virtual machines
        self.assertEqual(self.taken("192.168.122.1", "fe80::1"), (None, [HOME]))
        self.assertEqual(self.taken(row("0.0.0.0", listens=False)), (None, []))  # a connection is not somebody who answers
        self.assertEqual(self.taken(row("0.0.0.0", port=8053)), (None, []))

    def test_really_taken(self):
        for one in ("0.0.0.0", "::", HOME, f"::ffff:{HOME}"):
            self.assertTrue(self.taken(one)[0], one)
            self.assertTrue(self.taken("127.0.0.1", one)[0], one)
        self.assertEqual(self.taken("0.0.0.0", programs=("bash", "dnsmasq"))[0], "another program on this computer, probably dnsmasq")
        self.assertEqual(self.taken("0.0.0.0", programs=("bash", "dnsmasq", "named"))[0], "another program on this computer")
        with mock.patch.object(helper.Desk, "own_addresses", staticmethod(lambda: [])):  # when that can't be told, rather not
            self.assertTrue(self.taken("127.0.0.1")[0])

    def test_containers(self):
        self.containers = [{"Id": "x", "Names": ["/pihole"], "Ports": [{"PublicPort": 53, "IP": "0.0.0.0"}]}]
        self.assertEqual(self.taken("0.0.0.0")[0], "pihole")
        self.containers[0]["Ports"][0]["IP"] = "127.0.0.1"
        self.assertIsNone(self.taken("127.0.0.1")[0])


if __name__ == "__main__":
    unittest.main()
