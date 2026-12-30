"""Admins, and the owner who always stays the owner."""
import json
import os
import tempfile
import time
import unittest
from unittest import mock

from oneclickarr import bosses, drives, helper, page


class Desk(unittest.TestCase):
    def setUp(self):
        self.desk = helper.Desk.__new__(helper.Desk)
        import threading
        self.desk.lock = threading.RLock()
        self.desk.state = {"login": {"user": "owner", "password": "the-owners-own-word"}, "people": {"a1": {"name": "anna", "show": "Anna", "password": "river-lamp-4711", "boss": True, "have": ["komga", "navidrome"], "email": "anna@example.com"},
                           "b2": {"name": "ben", "show": "Ben", "password": "river-lamp-4712", "boss": True, "have": []}, "c3": {"name": "cleo", "show": "Cleo", "password": "short-word", "age": 0, "have": []}}}

    def test_what_an_admin_may(self):
        for ask in ({"op": "install", "apps": ["sonarr"]}, {"op": "people", "what": "add", "name": "dan"}, {"op": "people", "what": "change", "id": "c3"}, {"op": "people", "what": "remove", "id": "c3"}, {"op": "people", "what": "word", "id": "a1"}, {"op": "delete", "app": "sonarr"},
                    {"op": "setup", "name": "Home"}, {"op": "care", "part": "alerts"}, {"op": "backup", "what": "run"}, {"op": "history"}):
            with self.subTest(ask):
                self.assertIsNone(self.desk.barred("a1", ask))

    def test_what_only_the_owner_may(self):
        for ask in ({"op": "people", "what": "boss", "id": "c3"}, {"op": "people", "what": "boss", "id": "a1", "on": False}, {"op": "people", "what": "change", "id": "b2"}, {"op": "people", "what": "message", "id": "b2"}, {"op": "people", "what": "remove", "id": "b2"}, {"op": "people", "what": "remove", "id": "a1"},
                    {"op": "setup", "login": {"user": "anna"}}, {"op": "login", "app": "jellyfin"}, {"op": "owner", "app": "jellyfin"}, {"op": "backup_key"}, {"op": "backup", "what": "all"}, {"op": "history", "what": "clear"}, {"op": "care", "part": "history", "values": {"on": False}}, {"op": "install", "apps": ["sonarr", "portainer"]},
                    {"op": "place", "kind": "movies", "path": "/x"}, {"op": "shelf", "what": "add", "kind": "movies", "path": "/x"}, {"op": "fast", "what": "on", "path": "/x"}, {"op": "fast", "what": "off"}):
            with self.subTest(ask):
                self.assertIsNotNone(self.desk.barred("a1", ask))
        self.assertIsNotNone(self.desk.barred("c3", {"op": "state"}))  # no admin any more

    def test_making_one(self):
        for more in ({}, {"sure": True}):  # without the password, and with one that is too short
            with self.assertRaises(drives.No):
                self.desk.boss_people({"on": True, **more}, "c3", self.desk.state["people"]["c3"])

    def test_old_rights_from_the_trash(self):
        """An app comes back with the account of somebody who was an admin in it, and is not one any more, or is gone."""
        anna = {**self.desk.state["people"]["a1"], "boss": False, "ever": ["komga"], "want": ["komga"], "have": [], "snags": {}}
        self.desk.state.update(people={"a1": anna}, former=[["old", "old@example.com", ["komga"]], ["older", "older@example.com"]], apps={"komga": {}})
        self.desk.apps = {"komga": {"name": "Komga"}}
        self.desk.box, self.desk.step = lambda: "box", lambda job, text: job["steps"].append({"text": text})
        done = []
        with mock.patch.dict(bosses.RAISE, {"komga": lambda box, name, on: done.append(("rights", name, on))}), \
                mock.patch.dict(bosses.people.LISTS, {"komga": lambda box: [{"name": "older", "email": "older@example.com", "boss": True}]}), \
                mock.patch.dict(bosses.people.PEOPLE, {"komga": (lambda box, p: done.append(("in", p["email"])), lambda box, name, *_: done.append(("out", name)))}):
            self.desk.person_in({"steps": []}, anna, "komga", "box")
            self.assertFalse(self.desk.close_old("komga"))
        self.assertIn("older", self.desk.state["apps"]["komga"]["still_in"])
        who = anna["email"] if "komga" in bosses.people.BY_MAIL else anna["name"]
        self.assertEqual([x[0] for x in done], ["rights", "in", "rights", "out", "out"])
        self.assertEqual(done[0], ("rights", who, False))
        self.assertEqual((anna["have"], anna["snags"]), (["komga"], {}))

    def test_app_that_can_be_shared_since_the_update(self):
        """It was there before, so nobody gets in without the owner saying so. An app that comes new still opens for those who get everything."""
        dan = {"name": "dan", "password": "river-lamp-4713", "later": True, "want": ["komga"], "have": ["komga"], "met": ["komga"], "snags": {}}
        self.desk.state.update(people={"d4": dan}, apps={"komga": {"checked": True}, "bindery": {"checked": True}})
        self.desk.pass_by()
        self.assertEqual(dan["passed"], ["bindery"])
        self.desk.state["apps"]["navidrome"] = {"checked": True}
        got = []
        self.desk.box, self.desk.person_in = lambda: "box", lambda job, p, a, box: got.append(a)
        self.desk.people_into({"steps": []}, ["bindery", "komga", "navidrome"])
        self.assertEqual((got, dan["want"], dan["met"]), (["navidrome"], ["komga", "navidrome"], ["komga", "navidrome"]))
        self.desk.pass_by()
        self.assertEqual(dan["passed"], ["bindery"])

    def test_signs_in_as_themselves(self):
        box = bosses.Theirs(mock.Mock(login=lambda a: ("owner", "x")), self.desk.state["people"]["a1"])
        self.assertEqual([box.login(a)[0] for a in ("navidrome", "komga", "sonarr")], ["anna", "anna@example.com", "owner"])

    def test_every_app_has_both(self):
        from oneclickarr import people
        self.assertEqual(set(bosses.RAISE), set(people.PEOPLE))


class TheirPage(unittest.TestCase):
    def setUp(self):
        self.spot = tempfile.mkdtemp()
        self.list = os.path.join(self.spot, "admins.json")
        for name, value in (("DATA", self.spot), ("ADMINS", self.list), ("CODE", "ABCD")):
            patch = mock.patch.object(page, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.keeper = page.Keeper()
        self.assertIsNone(self.keeper.create("ABCD", "the owners own word"))
        self.tell({"a1": "river-lamp-4711"})

    def tell(self, people):
        with open(self.list, "w", encoding="utf-8") as f:
            json.dump({"owner": "owner", "people": {i: {"name": "anna", "show": "Anna", "salt": "00" * 16, "hash": page.Keeper.mix(w, "00" * 16)} for i, w in people.items()}}, f)
        os.utime(self.list, ns=(time.time_ns(), time.time_ns()))

    def test_names(self):
        self.assertEqual([self.keeper.person(n) for n in ("", "Owner", " anna ", "ben")], [None, None, "a1", False])
        self.assertIsNone(self.keeper.check("river-lamp-4711", "x", "a1"))
        self.assertIsNotNone(self.keeper.check("the owners own word", "x", "a1"))
        self.assertIsNotNone(self.keeper.check("river-lamp-4711", "x"))
        self.assertIsNotNone(self.keeper.check("river-lamp-4711", "x", "nobody"))

    def test_out_with_the_rights(self):
        owner, anna = self.keeper.open_session(), self.keeper.open_session("a1")
        who = lambda s, k=None: k.who(s[0], s[1]) if k else self.keeper.who(s[0], s[1])  # noqa: E731
        self.assertEqual((who(owner), who(anna), self.keeper.who("x", "x"), self.keeper.who("")), ("", "a1", None, None))
        self.assertEqual(who(anna, page.Keeper()), "a1")  # also after a restart
        self.tell({"a1": "another-lamp-4711"})
        self.assertEqual((who(owner), who(anna)), ("", None))
        again = self.keeper.open_session("a1")
        self.tell({})
        self.assertIsNone(who(again))
        os.unlink(self.list)
        self.assertEqual((who(owner), who(again)), ("", None))
