"""One login for the apps from before: the same account, never a second one. And what is left alone."""
import threading
import types
import unittest
from unittest import mock

from oneclickarr import bosses, helper, same
from oneclickarr.net import Refused


class Fake:
    """An app with accounts: {id: [name, mail, password]}"""

    def __init__(self, desk, people, breaks=None):
        self.desk, self.people, self.breaks, self.puts = desk, people, breaks, 0

    def who(self, box):
        login = self.desk.state["apps"]["navidrome"]["login"]
        me = next((i for i, (name, _, word) in self.people.items() if (name, word) == (login["user"], login["password"])), None)
        if me is None:
            raise Refused(401, "Wrong name or password")
        return me, {i: (n, m) for i, (n, m, _) in self.people.items()}

    def put(self, box, i, have, want):
        self.puts += 1
        if self.puts == 1 and self.breaks == "refuses":
            raise Refused(500, "No")
        if self.puts == 1 and self.breaks == "half":
            self.people[i][2] = want.password
            raise Refused(500, "Stopped")
        self.people[i] = [want.name, want.mail or self.people[i][1], want.password]
        if self.puts == 1 and self.breaks == "second":
            self.people["new"] = ["somebody", "", "x"]


class Desk(unittest.TestCase):
    def setUp(self):
        self.desk = desk = helper.Desk.__new__(helper.Desk)
        desk.lock = threading.RLock()
        desk.state = {"login": {"user": "owner", "password": "one-word-for-all", "email": ""}, "apps": {"navidrome": {"there": {"name": "music"}, "login": {"user": "old", "password": "old-word"}}}, "people": {}}
        desk.apps = {"navidrome": {"name": "Navidrome"}, "plex": {"name": "Plex"}}
        desk.save = desk.changed = desk.note = lambda *a, **k: None
        desk.box = lambda: types.SimpleNamespace(login=lambda a: tuple(desk.state["apps"][a]["login"].values()))
        self.copies = []
        desk.keep_before = self.copies.append

    def app(self, breaks=None, **more):
        fake = Fake(self.desk, {1: ["old", "mine@example.org", "old-word"], 2: ["robin", "", "robins-word"], **more}, breaks)
        for p in (mock.patch.dict(same.WAYS, navidrome=(fake.who, fake.put, None)), mock.patch("oneclickarr.connect.time.sleep")):
            p.start()
            self.addCleanup(p.stop)
        return fake

    def login(self):
        return self.desk.state["apps"]["navidrome"]["login"]

    def test_the_same_account_gets_the_login(self):
        app = self.app()
        self.desk.same_in("navidrome")
        self.assertEqual(app.people, {1: ["owner", "mine@example.org", "one-word-for-all"], 2: ["robin", "", "robins-word"]})  # no address was typed, so none is made up
        self.assertEqual(self.login(), {"user": "owner", "password": "one-word-for-all"})
        self.assertEqual(self.copies, ["navidrome"])
        self.assertEqual(self.desk.same_view("navidrome", self.desk.state["apps"]["navidrome"]), "yes")
        self.desk.state["login"]["password"] = "another-word"
        self.assertEqual(self.desk.same_view("navidrome", self.desk.state["apps"]["navidrome"]), "can")

    def test_the_address_too(self):
        self.desk.state["login"]["email"] = "owner@example.com"
        app = self.app()
        self.desk.same_in("navidrome")
        self.assertEqual(app.people[1][1], "owner@example.com")

    def test_a_name_of_somebody_else(self):
        app = self.app(**{"three": ["Owner", "", "x"]})
        with self.assertRaisesRegex(Exception, "Another account"):
            self.desk.same_in("navidrome")
        self.assertEqual((app.puts, self.login()["user"], self.copies), (0, "old", []))

    def test_no_copy_no_change(self):
        app = self.app()
        self.desk.keep_before = mock.Mock(side_effect=same.No("No room"))
        with self.assertRaises(same.No):
            self.desk.same_in("navidrome")
        self.assertEqual(app.puts, 0)

    def test_it_goes_back(self):
        for how in ("refuses", "half"):
            with self.subTest(how):
                self.desk.state["apps"]["navidrome"]["login"] = {"user": "old", "password": "old-word"}
                app = self.app(how)
                with self.assertRaisesRegex(same.No, "Your old login works again"):
                    self.desk.same_in("navidrome")
                self.assertEqual(app.people, {1: ["old", "mine@example.org", "old-word"], 2: ["robin", "", "robins-word"]})
                self.assertEqual(self.login(), {"user": "old", "password": "old-word"})
                self.assertNotIn("same", self.desk.state["apps"]["navidrome"])

    def test_a_second_account_counts_as_wrong(self):
        app = self.app("second")
        with self.assertRaisesRegex(same.No, "not the same as before"):
            self.desk.same_in("navidrome")
        self.assertEqual(app.people[1], ["old", "mine@example.org", "old-word"])

    def test_several_that_manage_everything(self):
        who = lambda box: ([3, 4], {3: ("anna", ""), 4: ("ben", "")})
        with mock.patch.dict(same.WAYS, navidrome=(who, mock.Mock(), None)):
            self.assertEqual([p["id"] for p in self.desk.same_look("navidrome")["pick"]], ["3", "4"])
            self.assertEqual(self.desk.same_look("navidrome", "4")["now"], "ben")
            with self.assertRaisesRegex(same.No, "Pick yours"):
                self.desk.same_in("navidrome")

    def test_what_cannot_be_asked_for(self):
        self.desk.known = lambda a, installed=False: a
        self.desk.needs_login = lambda a: True
        with self.assertRaisesRegex(same.No, "Sign in"):
            self.desk.op_same({"apps": [{"app": "navidrome"}]})
        self.desk.state["apps"]["plex"] = {"there": {"name": "plex"}}
        with self.assertRaisesRegex(same.No, "Plex: "):
            self.desk.op_same({"apps": [{"app": "plex"}]})
        self.desk.state["apps"]["plex"] = {}
        with self.assertRaisesRegex(same.No, "already"):
            self.desk.op_same({"apps": [{"app": "plex"}]})

    def test_no_account_by_itself(self):
        """The owner's account has another name now. In an app from before that is no reason to make one."""
        self.desk.jobs, self.desk.active, told = {}, lambda: [], []
        self.desk.owner_away = lambda a, why: told.append((a, why))
        make = mock.Mock()
        with mock.patch.dict(bosses.people.PEOPLE, navidrome=(make,)):
            self.desk.owner_back("navidrome", self.desk.box(), None)
        make.assert_not_called()
        self.assertEqual(told, [("navidrome", "word")])


class LeftAlone(unittest.TestCase):
    def setUp(self):
        self.desk = helper.Desk.__new__(helper.Desk)
        self.desk.others = {o["name"]: o for o in ({"name": "music", "app": "navidrome"}, {"name": "docker-desk", "app": "portainer"})}
        self.desk.state = {"login": {"user": "owner"}, "apps": {}, "people": {"a1": {"name": "anna", "boss": True, "have": []}}}

    def test_tailscale_is_only_looked_at(self):
        with self.assertRaisesRegex(Exception, "your own Tailscale"):
            helper.Desk.hands_off({"app": "tailscale"})
        helper.Desk.hands_off({"app": "navidrome"})

    def test_the_ones_nobody_picked(self):
        marked = []
        self.desk.others_set = lambda name, **k: marked.append((name, k))
        self.desk.leave_be(["music", "not-there", 5, None])
        self.desk.leave_be("music")
        self.assertEqual(marked, [("music", {"left": True})])

    def test_an_admin_does_not_change_the_owners_login(self):
        for ask in ({"op": "same", "apps": []}, {"op": "bring", "apps": [{"name": "music"}], "same": True}, {"op": "bring", "apps": [{"name": "docker-desk"}]}):
            with self.subTest(ask):
                self.assertTrue(self.desk.barred("a1", ask))
        self.assertIsNone(self.desk.barred("a1", {"op": "bring", "apps": [{"name": "music"}]}))


if __name__ == "__main__":
    unittest.main()
