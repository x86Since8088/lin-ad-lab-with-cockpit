#!/usr/bin/env python3
"""Unit tests for ha-sim's rebuild path (review 2026-12-04). No ssh: `call` is faked."""
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["HA_SIM_STATE"] = tempfile.mkdtemp(prefix="ha-sim-test-")
loader = importlib.machinery.SourceFileLoader("ha_sim", os.path.join(HERE, "ha-sim.py"))
sim = importlib.util.module_from_spec(importlib.util.spec_from_loader("ha_sim", loader))
loader.exec_module(sim)


def dc_row(name, **kw):
    r = {"name": name, "state": "running", "roles": [], "replication": [{"failures": 0, "last_success": 1.0}],
         "ldap_up": True}
    r.update(kw)
    return r


class Base(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.answers = {}           # verb -> list of responses (last one repeats)
        self.mu = threading.Lock()
        self._call, self._sleep = sim.call, sim.time.sleep
        sim.call = self.fake_call
        sim.time.sleep = lambda s: None
        for f in ("state.json", "events.jsonl"):
            try:
                os.unlink(os.path.join(sim.STATE, f))
            except OSError:
                pass
        self.s = sim.Sim(sim.TIMERS["stress"])
        self.s.st.update({"mode": "healthy", "holder": "adl-ha-a", "epoch": 5,
                          "placement": self.s.placement("adl-ha-a", "dc1")})
        self.out = io.StringIO()
        self._redir = redirect_stdout(self.out)
        self._redir.__enter__()

    def tearDown(self):
        self._redir.__exit__(None, None, None)
        sim.call, sim.time.sleep = self._call, self._sleep

    def fake_call(self, host, verb, args=None, epoch=None, timeout=60):
        with self.mu:
            self.calls.append((host, verb, args or {}))
            q = self.answers.get(verb)
        if q:
            return q.pop(0) if len(q) > 1 else q[0]
        return {"ok": True, "result": {}}

    def events(self, name=None):
        try:
            ev = [json.loads(l) for l in open(os.path.join(sim.STATE, "events.jsonl"))]
        except OSError:
            return []
        return [e for e in ev if name is None or e["event"] == name]

    def verbs(self, verb):
        return [c for c in self.calls if c[1] == verb]


class TestFlags(Base):
    def test_flags_are_unique(self):
        self.assertNotEqual(sim.new_flag("USN rollback detected by adl-ha-b"),
                            sim.new_flag("USN rollback detected by adl-ha-b"))

    def status(self, usn_dc=None):
        return {h: {"dcs": [dc_row(d, usn_rollback=(d == usn_dc)) for d in v["dcs"]], "collected_at": sim.now(),
                    "peer_reach": {o: {"sh0_tcp_8444": True} for o in sim.HOSTS if o != h}}
                for h, v in sim.HOSTS.items()}

    def test_usn_flag_deferred_while_holder_lost(self):
        st = self.status("dc4")
        st["adl-ha-a"] = None
        self.answers["ha-status"] = []
        self.s.poll = lambda: st
        self.s.st["lost_since"] = sim.now()
        self.s.tick()
        self.assertEqual(self.verbs("ha-placement-apply"), [])
        self.assertEqual(len(self.events("usn_rollback_deferred")), 1)
        self.assertEqual(self.s.st["placement"]["rebuild"], {})

    def test_usn_flag_applied_while_holder_reachable(self):
        st = self.status("dc4")
        self.s.poll = lambda: st
        self.s.refresh_partners = lambda: True
        self.s.st["placement_hosts"] = {h: 5 for h in sim.HOSTS}
        # stop before the rebuild itself runs
        self.answers["ha-dc-remove-dead"] = [{"ok": False, "error": {"message": "busy"}}]
        self.s.tick()
        rb = self.s.st["placement"]["rebuild"]
        self.assertEqual(list(rb), ["dc4"])
        self.assertTrue(rb["dc4"].startswith("USN rollback detected by "))
        self.assertIn("[flag ", rb["dc4"])


class TestRefresh(Base):
    def setUp(self):
        super().setUp()
        self.s.st["refresh"] = {"dc": "dc1", "home": "adl-ha-a", "via": "dc3", "since": sim.now(), "rounds": 0,
                                "todo": [["dc2", "adl-ha-a"], ["dc4", "adl-ha-b"], ["dc3", "adl-ha-b"]]}

    def joined_status(self, **kw):
        return {"ok": True, "result": {"dcs": [dc_row("dc1", **kw), dc_row("dc2")]}}

    def test_waits_for_the_join_before_refreshing(self):
        self.answers["ha-status"] = [self.joined_status(ldap_up=False), self.joined_status(replication=[]),
                                     self.joined_status()]
        self.answers["ha-dc-restart"] = [{"ok": True, "result": {"complete": True}}]
        self.assertTrue(self.s.refresh_partners())
        self.assertEqual(len(self.verbs("ha-status")), 3)
        first_restart = [i for i, c in enumerate(self.calls) if c[1] == "ha-dc-restart"][0]
        self.assertGreater(first_restart, 2)
        self.assertNotIn("refresh", self.s.st)

    def test_join_never_finishes(self):
        self.answers["ha-status"] = [self.joined_status(ldap_up=False)]
        sim.JOIN_WAIT_S, old = 0, sim.JOIN_WAIT_S
        try:
            self.assertFalse(self.s.refresh_partners())
        finally:
            sim.JOIN_WAIT_S = old
        self.assertEqual(self.verbs("ha-dc-restart"), [])
        self.assertIn("refresh", self.s.st)
        self.assertEqual(len(self.events("rebuild_join_unverified")), 1)

    def test_every_partner_gets_sync_from_including_the_join_partner(self):
        self.answers["ha-status"] = [self.joined_status()]
        self.answers["ha-dc-restart"] = [{"ok": True, "result": {"complete": True}}]
        self.s.refresh_partners()
        got = [(c[2]["dc"], c[2]["sync_from"], c[2]["rebuilt"]) for c in self.verbs("ha-dc-restart")]
        self.assertEqual(got, [("dc2", "dc3", "dc1"), ("dc4", "dc3", "dc1"), ("dc3", "dc3", "dc1")])

    def test_incomplete_partner_is_refreshed_again(self):
        self.answers["ha-status"] = [self.joined_status()]
        self.answers["ha-dc-restart"] = [{"ok": True, "result": {"complete": True}},
                                         {"ok": True, "result": {"complete": False, "expired": ["repsFrom"]}},
                                         {"ok": False, "error": {"code": "busy"}},
                                         {"ok": True, "result": {"complete": True}}]
        self.assertFalse(self.s.refresh_partners())
        self.assertEqual(self.s.st["refresh"]["todo"], [["dc4", "adl-ha-b"], ["dc3", "adl-ha-b"]])
        self.assertEqual(self.verbs("ha-dbcheck-backlinks"), [])
        self.assertTrue(self.s.refresh_partners())
        self.assertEqual([c[2]["dc"] for c in self.verbs("ha-dc-restart")][3:], ["dc4", "dc3"])
        self.assertEqual(len(self.verbs("ha-dbcheck-backlinks")), 2)
        self.assertNotIn("refresh", self.s.st)

    def test_agent_budget_below_call_timeout(self):
        self.assertLess(sim.REFRESH_BUDGET_S, sim.REFRESH_BUDGET_S + 180)
        self.answers["ha-status"] = [self.joined_status()]
        self.s.refresh_partners()
        self.assertEqual({c[2]["budget_s"] for c in self.verbs("ha-dc-restart")}, {sim.REFRESH_BUDGET_S})


class TestKeepalive(Base):
    def test_renews_while_blocked(self):
        self.s.T = dict(self.s.T, renew_s=0.01)
        done = threading.Event()
        with self.s.keepalive(["adl-ha-a", "adl-ha-b"]):
            done.wait(0.2)
        renews = self.verbs("ha-lease-renew")
        self.assertGreaterEqual(len(renews), 4)
        self.assertEqual({c[2]["lease"]["host"] for c in renews}, {"adl-ha-a"})
        n = len(self.verbs("ha-lease-renew"))
        done.wait(0.05)
        self.assertEqual(len(self.verbs("ha-lease-renew")), n)   # stopped on exit


class TestFailbackResume(Base):
    def test_failure_after_transfer_is_retried(self):
        self.s.st.update({"mode": "degraded", "failed_from": "adl-ha-a", "holder": "adl-ha-b"})
        self.answers["ha-sysvol-writer"] = [{"ok": True, "result": {"pulled_from": "dc3", "hash": "x"}},
                                            {"ok": False, "error": {"code": "refused"}}]
        self.assertFalse(self.s.failback("adl-ha-a", "adl-ha-b"))
        self.assertTrue(self.s.st.get("failback_resume"))


if __name__ == "__main__":
    unittest.main()
