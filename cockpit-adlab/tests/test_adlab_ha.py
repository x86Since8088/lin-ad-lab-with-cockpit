#!/usr/bin/env python3
"""Unit tests for adlab-ha's safety rules (design §5, §7.3 v1.1). No podman, no root:
DC access is faked, state lives in a temp dir. The drills on the testbed exercise the
same code against real DCs; these pin the rules so a refactor cannot loosen them."""
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_tmp = tempfile.mkdtemp(prefix="adlab-ha-test-")
os.environ["ADLAB_HA_STATE"] = os.path.join(_tmp, "state")
os.environ["ADLAB_HA_CONF"] = os.path.join(_tmp, "host.json")
with open(os.environ["ADLAB_HA_CONF"], "w") as f:
    json.dump({"host_id": "adl-ha-b", "host_name": "adl-ha-b", "sh0_ip": "10.31.0.12", "realm": "HA.TEST.LAB",
               "domain_nb": "HATEST", "dcs": {"dc3": {"ip": "10.31.0.33", "state_dir": _tmp + "/dc3"}},
               "all_dcs": {"dc1": "10.31.0.17", "dc3": "10.31.0.33"}, "dc_host": {"dc1": "adl-ha-a", "dc3": "adl-ha-b"},
               "peer_hosts": {"adl-ha-a": "10.31.0.11"}}, f)
loader = importlib.machinery.SourceFileLoader("adlab_ha", os.path.join(HERE, "..", "adlab-ha"))
spec = importlib.util.spec_from_loader("adlab_ha", loader)
ha = importlib.util.module_from_spec(spec)
loader.exec_module(ha)


_REAL_GETEUID = os.geteuid


class Base(unittest.TestCase):
    def tearDown(self):
        os.geteuid = _REAL_GETEUID      # never leak a fake euid into other test modules

    def setUp(self):
        import shutil
        shutil.rmtree(ha.STATE, ignore_errors=True)
        os.makedirs(ha.STATE)
        self.calls = []
        self.alive = False
        self.owners = {"pdc": "dc1", "infrastructure": "dc1", "domaindns": "dc1", "forestdns": "dc1",
                       "rid": "dc1", "schema": "dc1", "naming": "dc1"}
        ha.container_state = lambda dc: "running"
        ha.fsmo_owners = lambda dc: dict(self.owners)
        ha.ldap_alive = lambda frm, ip, timeout=5: self.alive

        def fake_auth(dc, cmd, timeout=120):
            self.calls.append(cmd)
            return 0, "", ""
        ha.dc_auth_exec = fake_auth
        os.geteuid = lambda: 0

    def env(self, verb, args=None, epoch=None, op_id=None):
        r = {"schema_version": "adlab-ha/1", "verb": verb, "args": args or {}}
        if epoch is not None:
            r["epoch"] = epoch
        r["op_id"] = op_id or ("t-%d" % (time.time_ns() % 10 ** 12))
        return ha.handle(r)

    def place(self, e, writer="dc1", holder="adl-ha-a", expires=None):
        L = {"host": holder, "epoch": e, "expires_at": expires if expires is not None else time.time() + 60, "ttl_s": 60}
        return self.env("ha-placement-apply", {"placement": {"sysvol_writer": {"dc": writer, "host": holder}},
                                                "lease": L}, epoch=e)


class TestEpochs(Base):
    def test_renew_never_moves_epoch(self):
        self.assertTrue(self.place(3)["ok"])
        r = self.env("ha-lease-renew", {"lease": {"host": "adl-ha-b", "epoch": 4, "expires_at": time.time() + 60}})
        self.assertTrue(r["ok"])
        self.assertEqual(ha.epoch(), 3)                     # the D2 bug: a renew raised it
        self.assertTrue(self.place(4, writer="dc3", holder="adl-ha-b")["ok"])   # so epoch 4's placement still lands

    def test_equal_epoch_needs_identical_document(self):
        self.assertTrue(self.place(5)["ok"])
        self.assertTrue(self.place(5)["ok"])                 # identical doc: accepted (re-send)
        r = self.place(5, writer="dc3")
        self.assertEqual(r["error"]["code"], "stale_epoch")  # same epoch, different doc: two controllers

    def test_lower_epoch_refused(self):
        self.place(6)
        self.assertEqual(self.place(5)["error"]["code"], "stale_epoch")
        r = self.env("ha-fence", {"reason": "x"}, epoch=5)
        self.assertEqual(r["error"]["code"], "stale_epoch")

    def test_op_id_replay(self):
        self.place(1)
        a = self.env("ha-fence", {"reason": "x"}, epoch=1, op_id="same-op")
        b = self.env("ha-fence", {"reason": "x"}, epoch=1, op_id="same-op")
        self.assertTrue(a["ok"])
        self.assertTrue(b["replayed"])

    def test_mutating_needs_epoch_and_op_id_and_root(self):
        r = ha.handle({"schema_version": "adlab-ha/1", "verb": "ha-fence", "args": {}})
        self.assertEqual(r["error"]["code"], "refused")
        os.geteuid = lambda: 1000
        r = self.env("ha-fence", {}, epoch=1)
        self.assertIn("requires root", r["error"]["message"])
        self.assertTrue(self.env("ha-rejoin-check")["ok"])   # a read is fine as non-root

    def test_unknown_schema(self):
        r = ha.handle({"schema_version": "adlab-ha/2", "verb": "ha-status"})
        self.assertEqual(r["error"]["code"], "unsupported_schema")


class TestRebuildRefresh(Base):
    """s8-3 (2026-12-04): a partner refreshed after a same-name rebuild must first pull the new
    incarnation's account from the DC it joined through, or dc1<->dc2 deny each other for good."""
    def setUp(self):
        super().setUp()
        self.ran = []
        self._run, self._unres, self._pause, self._stale = ha.run, ha.unresolved_dsa_aliases, ha._pause, ha.stale_reps_from
        ha.run = lambda argv, timeout=60, inp=None: (self.ran.append(argv) or (0, "", ""))
        ha.unresolved_dsa_aliases = lambda dc: []
        ha.stale_reps_from = lambda dc: []
        ha._pause = lambda s: None

    def tearDown(self):
        ha.run, ha.unresolved_dsa_aliases, ha._pause, ha.stale_reps_from = self._run, self._unres, self._pause, self._stale
        super().tearDown()

    def test_sync_from_pulls_domain_config_and_dns_then_restarts(self):
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "reason": "refresh after dc1 rebuild", "sync_from": "dc1"}, epoch=2)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.calls, ["samba-tool drs replicate dc3 dc1 'DC=ha,DC=test,DC=lab'",
                                      "samba-tool drs replicate dc3 dc1 'CN=Configuration,DC=ha,DC=test,DC=lab'",
                                      "samba-tool drs replicate dc3 dc1 'DC=ForestDnsZones,DC=ha,DC=test,DC=lab'",
                                      "samba-tool drs replicate dc3 dc1 'DC=DomainDnsZones,DC=ha,DC=test,DC=lab'",
                                      "samba-tool drs kcc dc3"])
        self.assertIn(["podman", "restart", "-t", "10", "dc3"], self.ran)

    def test_waits_for_the_rebuilt_dcs_alias_before_restarting(self):
        # s8-6: the partner was restarted before the rebuilt DC's _msdcs alias had replicated
        seq = [["4a86ba58"], ["4a86ba58"], []]
        ha.unresolved_dsa_aliases = lambda dc: seq.pop(0)
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc1"}, epoch=2)
        self.assertTrue(r["ok"], r)
        self.assertEqual(seq, [])
        self.assertEqual(self.calls[-3:-1], ["samba-tool drs replicate dc3 dc1 'DC=ForestDnsZones,DC=ha,DC=test,DC=lab'"] * 2)
        self.assertEqual(r["result"]["synced"][-2]["rc"], 0)
        self.assertIn(["podman", "restart", "-t", "10", "dc3"], self.ran)

    def test_alias_wait_is_bounded(self):
        ha.unresolved_dsa_aliases = lambda dc: ["4a86ba58"]
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc1", "alias_wait_s": 0}, epoch=2)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["result"]["synced"][-2]["rc"], 1)
        self.assertIn(["podman", "restart", "-t", "10", "dc3"], self.ran)

    def test_kcc_until_repsfrom_names_no_deleted_dsa(self):
        # s8-9: restarted while repsFrom still named the old dc1's deleted NTDS Settings, the
        # replication service pulled from that GUID for good
        seq = [["07e811ee"], ["07e811ee"], []]
        ha.stale_reps_from = lambda dc: seq.pop(0)
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc1"}, epoch=2)
        self.assertTrue(r["ok"], r)
        self.assertEqual(seq, [])
        self.assertEqual(self.calls.count("samba-tool drs kcc dc3"), 3)
        self.assertEqual(r["result"]["synced"][-1]["rc"], 0)
        self.assertIn(["podman", "restart", "-t", "10", "dc3"], self.ran)

    def test_kcc_wait_is_bounded(self):
        ha.stale_reps_from = lambda dc: ["07e811ee"]
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc1", "kcc_wait_s": 0}, epoch=2)
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["result"]["synced"][-1]["rc"], 1)
        self.assertIn(["podman", "restart", "-t", "10", "dc3"], self.ran)

    def test_join_partner_gets_the_checks_without_pulls(self):
        # review 2026-12-04: the DC the rebuilt one joined through (sync_from == itself) got none
        seq = [["07e811ee"], []]
        ha.stale_reps_from = lambda dc: seq.pop(0)
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc3"}, epoch=2)
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.calls, ["samba-tool drs kcc dc3"] * 2)
        self.assertTrue(r["result"]["complete"])
        self.assertIn(["podman", "restart", "-t", "10", "dc3"], self.ran)

    def test_failed_alias_check_counts_as_unresolved(self):
        seq = [None, []]
        ha.unresolved_dsa_aliases = lambda dc: seq.pop(0)
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc1"}, epoch=2)
        self.assertEqual(seq, [])
        self.assertTrue(r["result"]["complete"])

    def test_expired_waits_are_reported(self):
        ha.unresolved_dsa_aliases = lambda dc: None
        ha.stale_reps_from = lambda dc: ["07e811ee"]
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc1", "budget_s": 0}, epoch=2)
        self.assertTrue(r["ok"], r)
        self.assertFalse(r["result"]["complete"])
        self.assertEqual(r["result"]["expired"], ["aliases", "repsFrom"])
        self.assertIn(["podman", "restart", "-t", "10", "dc3"], self.ran)

    def test_complete_refresh(self):
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc1"}, epoch=2)
        self.assertEqual((r["result"]["complete"], r["result"]["expired"]), (True, []))

    def verify_setup(self, fail_first):
        """dc3 pulls domain + DNS NCs from dc1; the first `fail_first` syncs through dc3's own
        service fail (WERR_FILE_NOT_FOUND)."""
        self.alive = True
        self._repl = ha.repl_summary
        ha.repl_summary = lambda dc: [{"nc": n, "from": "dc1", "last_success": 1, "failures": 0}
                                      for n in ("DC=ha,DC=test,DC=lab", "DC=ForestDnsZones,DC=ha,DC=test,DC=lab")] + \
            [{"nc": "DC=ha,DC=test,DC=lab", "from": "dc4", "last_success": 1, "failures": 0}]
        self.addCleanup(lambda: setattr(ha, "repl_summary", self._repl))
        n = {"fail": fail_first}

        def auth(dc, cmd, timeout=120):
            self.calls.append(cmd)
            if cmd.startswith("samba-tool drs replicate dc3 dc1") and n["fail"] > 0:
                n["fail"] -= 1
                return 1, "", "WERR_FILE_NOT_FOUND"
            return 0, "", ""
        ha.dc_auth_exec = auth

    def restarts(self):
        return self.ran.count(["podman", "restart", "-t", "10", "dc3"])

    def test_verifies_pulls_from_the_rebuilt_dc_after_restart(self):
        # s8-19: dc2's restarted service refused the DNS NCs from the new dc1 until restarted again
        self.verify_setup(0)
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc3", "rebuilt": "dc1"}, epoch=2)
        self.assertTrue(r["result"]["complete"], r)
        self.assertEqual(self.restarts(), 1)
        self.assertEqual([c for c in self.calls if c.startswith("samba-tool drs replicate")],
                         ["samba-tool drs replicate dc3 dc1 'DC=ForestDnsZones,DC=ha,DC=test,DC=lab'",
                          "samba-tool drs replicate dc3 dc1 'DC=ha,DC=test,DC=lab'"])

    def test_refused_sync_restarts_again(self):
        self.verify_setup(6)               # every sync of the first three attempts fails
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc3", "rebuilt": "dc1"}, epoch=2)
        self.assertTrue(r["result"]["complete"], r)
        self.assertEqual(self.restarts(), 2)
        self.assertEqual(r["result"]["synced"][-1]["out"], "restarts 2, failing: []")

    def test_still_refused_is_incomplete(self):
        self.verify_setup(10 ** 6)
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc3", "rebuilt": "dc1", "restart_tries": 3}, epoch=2)
        self.assertFalse(r["result"]["complete"])
        self.assertIn("verify", r["result"]["expired"])
        self.assertEqual(self.restarts(), 3)

    def test_bad_rebuilt_refused(self):
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "rebuilt": "dc1;x"}, epoch=2)
        self.assertEqual(r["error"]["code"], "bad_request")

    def test_without_sync_from_only_restarts(self):
        self.place(2)
        self.assertTrue(self.env("ha-dc-restart", {"dc": "dc3"}, epoch=2)["ok"])
        self.assertEqual(self.calls, [])

    def test_bad_sync_from_refused(self):
        self.place(2)
        r = self.env("ha-dc-restart", {"dc": "dc3", "sync_from": "dc1; rm -rf /"}, epoch=2)
        self.assertEqual(r["error"]["code"], "bad_request")
        self.assertEqual(self.calls, [])


class TestRejoinNotStopped(Base):
    """s8-4 (2026-12-04): the watchdog stopped a DC 5 s into its rejoin because the placement
    still flagged it for rebuild; the half-joined DC crash-looped and was held for an operator."""
    def setUp(self):
        super().setUp()
        self.ran = []
        self._run = ha.run
        ha.run = lambda argv, timeout=60, inp=None: (self.ran.append(argv) or (0, "", ""))

    def tearDown(self):
        ha.run = self._run
        super().tearDown()

    def flag(self, h, flag="class-B seized [flag 1]"):
        ha.jwrite("placement.json", {"epoch": 4, "hash": h, "doc": {"rebuild": {"dc3": flag}}})

    def test_flagged_dc_is_stopped(self):
        self.flag("h1")
        ha.hold_flagged_running()
        self.assertIn(["podman", "stop", "-t", "10", "dc3"], self.ran)

    def test_rejoined_for_this_flag_is_left_running(self):
        self.flag("h1")
        ha.jwrite("rejoined.json", {"dc3": "class-B seized [flag 1]"})
        ha.hold_flagged_running()
        self.assertEqual(self.ran, [])
        self.assertEqual(ha.rebuild_pending(ha.jread("placement.json")), {})

    def test_rejoin_records_the_flag_it_answers(self):
        self.flag("h1")
        conf = ha.conf
        ha.conf = lambda: dict(conf(), dc_network="dcnet", admin_pass_file="/x", dc_image="img")
        try:
            ha.v_dc_rejoin({"dc": "dc3", "peer_ip": "10.31.0.17"}, {})
        finally:
            ha.conf = conf
        self.assertEqual(ha.jread("rejoined.json"), {"dc3": "class-B seized [flag 1]"})

    def test_a_new_flag_is_stopped_again(self):
        ha.jwrite("rejoined.json", {"dc3": "class-B seized [flag 1]"})
        self.flag("h2", "class-B seized [flag 2]")
        ha.hold_flagged_running()
        self.assertIn(["podman", "stop", "-t", "10", "dc3"], self.ran)

    def test_same_reason_flagged_again_after_clear_is_stopped(self):
        # review 2026-12-04: the second flag gave the same placement document (same hash)
        self.place(4)
        self.env("ha-placement-apply", {"placement": {"rebuild": {"dc3": "USN rollback detected by adl-ha-b"}}}, epoch=5)
        ha.jwrite("rejoined.json", {"dc3": "USN rollback detected by adl-ha-b"})
        self.env("ha-placement-apply", {"placement": {"rebuild": {}}}, epoch=6)
        self.assertEqual(ha.jread("rejoined.json"), {})
        r = self.env("ha-placement-apply", {"placement": {"rebuild": {"dc3": "USN rollback detected by adl-ha-b"}}}, epoch=7)
        self.assertTrue(r["ok"], r)
        self.ran.clear()
        ha.hold_flagged_running()
        self.assertIn(["podman", "stop", "-t", "10", "dc3"], self.ran)


class TestSeize(Base):
    def proof(self, cls="down", **kw):
        p = {"lease": {"host": "adl-ha-a", "epoch": 2}, "takeover": "quorum", "classification": cls}
        p.update(kw)
        return p

    def expired_lease_on_record(self):
        self.place(2, holder="adl-ha-a", expires=time.time() - 1000)   # A's lease, long expired here

    def seize(self, role="class-a", proof=None, **extra):
        a = {"role": role, "to": "dc3", "lease_proof": proof or self.proof()}
        a.update(extra)
        return self.env("ha-fsmo-seize", a, epoch=3)

    def test_happy_class_a(self):
        self.expired_lease_on_record()
        r = self.seize()
        self.assertTrue(r["ok"], r)
        self.assertEqual(len([c for c in self.calls if "fsmo seize" in c]), 4)

    def test_split_never_seizes(self):
        self.expired_lease_on_record()
        r = self.seize(proof=self.proof("split"))
        self.assertIn("split", r["error"]["message"])
        self.assertEqual(self.calls, [])

    def test_unknown_needs_attestation(self):
        self.expired_lease_on_record()
        self.assertFalse(self.seize(proof=self.proof("unknown"))["ok"])

    def test_before_expiry_plus_grace(self):
        self.place(2, holder="adl-ha-a", expires=time.time() - 5)      # expired, but inside the grace
        r = self.seize()
        self.assertIn("grace", r["error"]["message"])
        self.assertTrue(r["error"]["retryable"])

    def test_proof_must_match_local_record(self):
        self.expired_lease_on_record()
        r = self.seize(proof=dict(self.proof(), lease={"host": "adl-ha-a", "epoch": 1}))
        self.assertIn("does not match", r["error"]["message"])

    def test_holder_alive_refused(self):
        self.expired_lease_on_record()
        self.alive = True
        r = self.seize()
        self.assertIn("holder alive", r["error"]["message"])
        self.assertEqual(self.calls, [])

    def test_class_b_needs_all_flags(self):
        self.expired_lease_on_record()
        self.assertFalse(self.seize(role="rid")["ok"])
        self.assertFalse(self.seize(role="rid", class_b=True, i_understand=True)["ok"])   # no actor/reason
        r = self.seize(role="rid", class_b=True, i_understand=True, actor="op", reason="host gone for good")
        self.assertTrue(r["ok"], r)

    def test_attestation_never_for_class_b(self):
        self.expired_lease_on_record()
        self.env("ha-attest-host-dead", {"host": "adl-ha-a", "actor": "op", "reason": "dead",
                                         "attestation_id": "att-1"}, epoch=2)
        r = self.seize(role="rid", class_b=True, i_understand=True, actor="op", reason="r",
                       proof=self.proof("unknown", attestation_id="att-1", takeover="attestation"))
        self.assertIn("never authorises a class-B", r["error"]["message"])

    def test_attestation_bound_to_one_epoch(self):
        self.expired_lease_on_record()
        self.env("ha-attest-host-dead", {"host": "adl-ha-a", "actor": "op", "reason": "dead",
                                         "attestation_id": "att-2"}, epoch=2)
        p = self.proof("unknown", attestation_id="att-2", takeover="attestation")
        self.assertTrue(self.seize(proof=p)["ok"])
        r = self.env("ha-fsmo-seize", {"role": "pdc", "to": "dc3", "lease_proof": p}, epoch=4)
        self.assertIn("bound to epoch", r["error"]["message"])


class TestClassBAfterTakeover(Base):
    def test_class_b_seize_after_lease_moved_uses_history(self):
        self.place(2, holder="adl-ha-a", expires=time.time() - 1000)        # A's lease, lapsed
        self.place(3, writer="dc3", holder="adl-ha-b")                     # takeover: lease now B's
        proof = {"lease": {"host": "adl-ha-a", "epoch": 2}, "takeover": "quorum", "classification": "down"}
        r = self.env("ha-fsmo-seize", {"role": "rid", "to": "dc3", "class_b": True, "i_understand": True,
                                       "actor": "op", "reason": "gone for good", "lease_proof": proof}, epoch=4)
        self.assertTrue(r["ok"], r)

    def test_forged_history_epoch_refused(self):
        self.place(2, holder="adl-ha-a", expires=time.time() - 1000)
        self.place(3, writer="dc3", holder="adl-ha-b")
        proof = {"lease": {"host": "adl-ha-a", "epoch": 7}, "takeover": "quorum", "classification": "down"}
        r = self.env("ha-fsmo-seize", {"role": "rid", "to": "dc3", "class_b": True, "i_understand": True,
                                       "actor": "op", "reason": "x", "lease_proof": proof}, epoch=4)
        self.assertIn("history", r["error"]["message"])


class TestGuardrails(Base):
    def setUp(self):
        super().setUp()
        with open(os.environ["ADLAB_HA_CONF"]) as f:
            self.conf0 = json.load(f)
        c = dict(self.conf0)
        c["dcs"] = {"dc3": {"ip": "10.31.0.33", "state_dir": _tmp + "/dc3"},
                    "dc4": {"ip": "10.31.0.34", "state_dir": _tmp + "/dc4"}}
        with open(os.environ["ADLAB_HA_CONF"], "w") as f:
            json.dump(c, f)

    def tearDown(self):
        with open(os.environ["ADLAB_HA_CONF"], "w") as f:
            json.dump(self.conf0, f)
        super().tearDown()

    def test_never_quarantine_last_running_dc(self):
        ha.container_state = lambda dc: "running" if dc == "dc4" else "exited"
        ok, why = ha.quarantine_allowed("dc4")
        self.assertFalse(ok)
        self.assertIn("last running DC", why)

    def test_never_two_held_on_one_host(self):
        ha.jwrite("held.json", {"dc3": "x"})
        ok, why = ha.quarantine_allowed("dc4")
        self.assertFalse(ok)

    def test_never_quarantine_a_role_holder(self):
        ha.jwrite("last_roles.json", {"dc4": ["pdc"]})
        ok, why = ha.quarantine_allowed("dc4")
        self.assertFalse(ok)
        self.assertIn("FSMO", why)

    def test_allowed_otherwise(self):
        self.assertTrue(ha.quarantine_allowed("dc4")[0])


class TestWriterAndFence(Base):
    def test_sysvol_writer_refuses_when_placement_behind(self):
        self.place(3)
        r = self.env("ha-sysvol-writer", {"dc": "dc3", "phase": "prepare"}, epoch=4)
        self.assertIn("placement behind", r["error"]["message"])

    def test_fence_stops_writes_not_lease(self):
        self.place(1, writer="dc3", holder="adl-ha-b")
        self.assertTrue(ha.lease_view()["may_write"])
        self.env("ha-fence", {"reason": "failback"}, epoch=1)
        lv = ha.lease_view()
        self.assertFalse(lv["may_write"])
        self.assertTrue(lv["valid"] and lv["holder"] == "adl-ha-b")   # serving (read-only) may continue

    def test_lease_uses_local_ttl_when_controller_clock_is_ahead(self):
        rec = ha.store_lease({"host": "adl-ha-b", "epoch": 1, "expires_at": time.time() + 10_000, "ttl_s": 60})
        self.assertLessEqual(rec["expires_local"], time.time() + 61)   # skew can only shorten a lease


class TestCollectorNeverBlocks(Base):
    """Stress pass 1: failover classification median ~130 s (floor ~50 s) because the
    survivor's collector waited on LDAP to the dead host's DCs inside the USN probe."""

    def setUp(self):
        super().setUp()
        self.saved = {k: getattr(ha, k) for k in ("tcp_alive", "run", "repl_summary", "chrony_state",
                                                  "sysvol_hash", "capacity", "usn_rollback_check")}
        self.probed = []
        ha.repl_summary = lambda dc: []
        ha.chrony_state = lambda dc: (0, 0.0)
        ha.sysvol_hash = lambda p: "h"
        ha.capacity = lambda: {}

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(ha, k, v)
        super().tearDown()

    def test_usn_probe_skips_unreachable_partners(self):
        ha.tcp_alive = lambda ip, port, timeout=1.0: False      # dc1's host is dead

        def no_run(argv, timeout=60, inp=None):
            self.probed.append(argv)
            return 0, "", ""
        ha.run = no_run
        r = ha.usn_rollback_check("dc3")
        self.assertEqual(self.probed, [])                       # no probe at all, so no wait
        self.assertFalse(r["rollback"])
        self.assertEqual(r["unreachable"], ["10.31.0.17"])

    def test_usn_probe_only_live_partners(self):
        ha.tcp_alive = lambda ip, port, timeout=1.0: True

        def fake_run(argv, timeout=60, inp=None):
            self.probed.append(argv)
            return 0, json.dumps({"invocation_id": "x", "partners": {"10.31.0.17": 5}, "local_usn": 9}), ""
        ha.run = fake_run
        r = ha.usn_rollback_check("dc3")
        self.assertEqual(self.probed[0][-1], "10.31.0.17")
        self.assertFalse(r["rollback"])

    def test_collect_never_runs_the_usn_probe(self):
        ha.tcp_alive = lambda ip, port, timeout=1.0: False

        def boom(dc):
            raise AssertionError("collect() must only read the USN cache")
        ha.usn_rollback_check = boom
        t0 = time.time()
        st = ha.collect()
        self.assertLess(time.time() - t0, 5)
        self.assertIn("collect_ms", st)

    def test_usn_cycle_needs_two_checks_to_confirm(self):
        ha.usn_rollback_check = lambda dc: {"rollback": True, "partners_ahead": {"10.31.0.17": 99}, "local_usn": 1}
        c1 = ha.usn_cycle(min_gap_s=0)
        self.assertFalse(c1["dc3"]["r"]["confirmed"])
        time.sleep(0.01)
        ha.usn_cycle(min_gap_s=0)
        self.assertTrue(ha.jread("usn_check.json")["dc3"]["r"]["confirmed"])


class TestSysvolGptRescue(Base):
    """Stress S5 (2026-11-24): a GPO created in the writer's last SYSVOL interval before it died
    had its folder deleted by the failback pull, then sysvolreset aborted on it forever."""
    G1, G2, G3 = "{11111111-1111-1111-1111-111111111111}", "{22222222-2222-2222-2222-222222222222}", "{33333333-3333-3333-3333-333333333333}"

    def setUp(self):
        super().setUp()
        self.saved = {k: getattr(ha, k) for k in ("run", "dc_exec", "gpo_inventory", "container_state")}
        self.pol = os.path.join(ha.sysvol_dir("dc3"), "ha.test.lab", "Policies")
        import shutil
        shutil.rmtree(ha.sysvol_dir("dc3"), ignore_errors=True)
        os.makedirs(self.pol)
        for g in (self.G1, self.G2):
            os.makedirs(os.path.join(self.pol, g))
            open(os.path.join(self.pol, g, "GPT.INI"), "w").write(g)
        self.argv = []
        self.reset_out = (0, "", "")
        ha.container_state = lambda dc: "running"
        ha.dc_exec = lambda dc, cmd, timeout=60: self.reset_out

        def fake_run(argv, timeout=60, inp=None):
            self.argv.append(argv)
            if "--list-only" in argv:     # the writer has G1 only (G2 was created in its last minute)
                return 0, "drwxr-xr-x 4096 2026/11/24 21:00:00 %s\n" % self.G1, ""
            return 0, "", ""
        ha.run = fake_run

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(ha, k, v)
        super().tearDown()

    def test_live_gpo_folders_are_protected_and_reported_rescued(self):
        ha.gpo_inventory = lambda dc: {"live": [self.G1, self.G2], "deleted": []}
        ok, why, info = ha.sysvol_pull("dc3", "rsync://10.31.0.11/sysvol/")
        self.assertTrue(ok, why)
        rs = [a for a in self.argv if a[0] == "rsync" and "--list-only" not in a][0]
        prot = [rs[i + 1] for i, x in enumerate(rs) if x == "--filter"]
        self.assertIn("P /ha.test.lab/Policies/%s/" % self.G2, prot)
        self.assertEqual(info["rescued"], [self.G2])
        self.assertEqual(info["gpt_missing"], [])

    def test_contimeout_only_for_rsync_daemon_sources(self):
        ha.gpo_inventory = lambda dc: {"live": [self.G1], "deleted": []}
        ha.sysvol_pull("dc3", "local:dc3")
        ha.sysvol_pull("dc3", "rsync://10.31.0.11/sysvol/")
        pulls = [a for a in self.argv if a[0] == "rsync" and "--list-only" not in a]
        self.assertNotIn("--contimeout=5", pulls[0])       # local: a usage error in real rsync
        self.assertIn("--contimeout=5", pulls[1])

    def test_deleted_gpo_folder_is_not_protected(self):
        ha.gpo_inventory = lambda dc: {"live": [self.G1], "deleted": [self.G2]}
        ok, why, info = ha.sysvol_pull("dc3", "rsync://10.31.0.11/sysvol/")
        rs = [a for a in self.argv if a[0] == "rsync" and "--list-only" not in a][0]
        self.assertFalse(any(self.G2 in x for x in rs))
        self.assertEqual(info["rescued"], [])

    def test_sysvolreset_missing_gpt_is_a_warning_not_a_failed_pull(self):
        ha.gpo_inventory = lambda dc: {"live": [self.G1, self.G3], "deleted": []}
        self.reset_out = (255, "", "ERROR(<class 'FileNotFoundError'>): Could not access /var/lib/samba/sysvol/"
                                   "ha.test.lab/Policies/%s: No such file or directory" % self.G3)
        ok, why, info = ha.sysvol_pull("dc3", "local:dc3")
        self.assertTrue(ok, why)
        self.assertEqual(info["gpt_missing"], [self.G3])
        self.assertEqual(info.get("acl_reset"), "partial")

    def test_other_sysvolreset_failure_still_fails(self):
        ha.gpo_inventory = lambda dc: {"live": [self.G1], "deleted": []}
        self.reset_out = (1, "", "set_nt_acl_conn: NT_STATUS_ACCESS_DENIED")
        ok, why, info = ha.sysvol_pull("dc3", "local:dc3")
        self.assertFalse(ok)

    def test_strays_removed_only_with_a_tombstone(self):
        ha.gpo_inventory = lambda dc: {"live": [self.G1], "deleted": [self.G2]}
        os.makedirs(os.path.join(self.pol, self.G3))          # absent from the directory, no tombstone
        gone = ha.sysvol_remove_strays("dc3")
        self.assertEqual(gone, [self.G2])
        self.assertTrue(os.path.isdir(os.path.join(self.pol, self.G3)))
        self.assertTrue(os.path.isdir(os.path.join(self.pol, self.G1)))

    def test_hash_excluding_rescued_equals_hash_of_tree_without_them(self):
        full = ha.sysvol_hash(ha.sysvol_dir("dc3"))
        ex = ha.sysvol_hash_excluding(ha.sysvol_dir("dc3"), [self.G2])
        self.assertNotEqual(full, ex)
        import shutil
        shutil.rmtree(os.path.join(self.pol, self.G2))
        self.assertEqual(ex, ha.sysvol_hash(ha.sysvol_dir("dc3")))


if __name__ == "__main__":
    unittest.main()
