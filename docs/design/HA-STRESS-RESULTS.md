# AD lab HA — stress results

The stress program of [HA-MULTI-HOST.md §12](HA-MULTI-HOST.md#12-stress-program-must-pass-before-any-test-on-edt1)
on the two-VM testbed (`adl-ha-a`, `adl-ha-b`; realm `HA.TEST.LAB`, dc1+dc2 on A, dc3+dc4 on B). The exit rule is that
every row passes three runs in a row, then the owner reviews this page. **Nothing here has touched the live lab
(AD.EDT1.LAB).** That still waits on the owner's review.

**Status: three clean passes in a row (5, 6, 7) for S1–S7, S9 and S10, and three clean S8 runs in a row (`s8-10`,
`s8-11`, `s8-12`).** S8 found four rebuild bugs on the way (F21, F22; PRs #75–#79). A code review of the same period
found open issues in that rebuild path (§5); fixing them means running S8 again.
Every pass started from the snapshot `ha-baseline-bl` (dbcheck-clean on all four DCs, checked by `tb-reset.sh` before
each pass) with one controller (`flock`, F19). Raw results: `~/.local/state/adl-ha/results/stress-{5,6,7}.jsonl` and
`s8-{10,11,12}.jsonl` on edt1 (controller events of each S8 run under `sim-archive/`).

## 1. Passes counted

| Pass | Ran | Result |
|---|---|---|
| 5 (`stress-5`) | 2026-11-28 00:35 → 18:12 | 193/193 results ok |
| 6 (`stress-6`) | 2026-11-28 18:28 → 2026-11-29 12:07 | 193/193 ok |
| 7 (`stress-7`) | 2026-11-29 12:20 → 2026-11-30 05:23 | 193/193 ok |

## 2. Results per row (passes 5 / 6 / 7)

| Row | Criterion (§12) | Pass 5 | Pass 6 | Pass 7 |
|---|---|---|---|---|
| **S1** failover soak, 50 cycles (power-off, isolate, split) under auth load | every cycle healthy; class correct | 50/50 | 50/50 | 50/50 |
| — classification time, median / max | ≈ lease floor | 54 / 57 s | 54 / 57 s | 54 / 57 s |
| — failback time, median / max | after HOLD | 116 / 337 s | 106 / 347 s | 106 / 347 s |
| **S10** classification accuracy, 100 runs (down, isolated, split, 30 % lossy) | class matches the fault; never a wrong `down` | 100/100 | 100/100 | 100/100 |
| — classification time, median / max | | 54 / 57 s | 54 / 57 s | 54 / 57 s |
| **S2** partition flapping 2 h, with witness | never two SYSVOL writers; no seize while both sides live; dbcheck clean | ok: 29 cuts, 320 writes, 0 seizes, 0 dual writers | ok: 35 / 298 / 0 / 0 | ok: 29 / 314 / 0 / 0 |
| — without witness | same | ok: 30 cuts, 318 writes, 0 / 0, converged 149 s | ok: 34 / 314 / 0 / 0, 1 s | ok: 26 / 330 / 0 / 0, 170 s |
| **S3** lease edge cases (heal before / after expiry, ±2 s clock skew, agent killed) | self-fence before any takeover; stale epochs refused | 5/5 | 5/5 | 5/5 |
| — healthy after: heal-before, heal-after, skew +2, skew −2, agent killed | | 35, 211, 84, 85, 242 s | 129, 140, 85, 85, 316 s | 129, 129, 84, 305, 200 s |
| **S4** 10k users / 2k groups / 500 computers per host, written on dc2 and dc4 at once | 0 replication failures; RID pools never exhausted for good | 25,000/25,000 on dc1; written in 166 s; converged 12 s after | 25,000; 169 s; 12 s | 25,000; 166 s; 12 s |
| **S5** 200 GPO create/delete cycles, failover in the middle | one SYSVOL hash on all DCs; GPOs = folders; sysvolcheck clean | ok: 200 created, 94 deleted, 142 GPOs = 142 folders, one hash, healthy 225 s | ok: 84 deleted, 151 = 151, 139 s | ok: 91 deleted, 139 = 139, 224 s |
| **S6** boot storms, 20 (both VMs together, A first, B first) | boot fencing holds; no rebuild without cause | 20/20; healthy median 12 s, max 336 s | 20/20; 12 / 253 s | 20/20; 12 / 347 s |
| **S7** pressure on B (stress-ng 80 % CPU + memory) with a failover, under auth load | auth p99 on the survivor < 500 ms (proposed); no OOM kill | ok: dc3 p99 Kerberos 301 ms, LDAP 162 ms | ok: 369 / 156 ms | ok: 362 / 143 ms |
| **S9** controller killed during a failover, 10 times | resumes from stored placement and epoch; no double seize | 10/10; healthy median 139 s, max 150 s | 10/10; 139 / 150 s | 10/10; 139 / 139 s |

Notes:

- S1/S10 seizes (28–52 per row per pass) are the class-A auto-seizes of real failovers; every one was expected by its
  fault and none happened while both sides were live (S2: 0).
- S4 writers hit an exhausted 500-RID pool 18–19 times each per pass and resumed after the next pool arrived (F18).
  Expected for a bulk add straight into sam.ldb; no add was lost and no replication failed.
- S7: the 5 s p99 on dc1/dc2 is the requests sent to host A while it was powered off (time-outs on purpose). The
  survivor's DCs (dc3, dc4) stayed below 400 ms Kerberos / 170 ms LDAP p99.

## 3. S8 — negative tests (D7, D9)

`run-stress.sh` does not run S8, so it ran separately (`drills.py drill D7|D9 --run s8-N`), each run from a fresh
`ha-baseline-bl` reset: D7 (class-B seize while the holder's host is gone, then that host returns: dc1 must be held,
rebuilt, roles home, no duplicate SIDs) and D9 (snapshot-restored dc4 = USN rollback: detected, quarantined, rebuilt,
nothing lost). Counted runs, all on the PR #79 build (2026-12-04 22:09 → 23:52):

| Run | D7: held after | healthy after rebuild | users during / after | dup SIDs | D9: detected after | users kept | dup SIDs |
|---|---|---|---|---|---|---|---|
| `s8-10` | 18.5 s | 435 s | 5 / 5 | 0 | 120 s | 10/10 | 0 |
| `s8-11` | 18.4 s | 277 s | 5 / 5 | 0 | 85 s | 10/10 | 0 |
| `s8-12` | 19.2 s | 730 s | 5 / 5 | 0 | 100 s | 10/10 | 0 |

Every D7 ended with all seven roles on dc1 and a completed failback; every D9 rebuilt dc4.

Runs that do not count (each found or confirmed a bug; the drills before a fix are void):

| Run | Result | Cause | Fixed by |
|---|---|---|---|
| `s8-1` | D7, D9 failed | D7: the class-B seize returned not-ok; the evidence was wiped by the next reset (cause **unknown**; every run since keeps its controller events). D9 then ran on the broken testbed | — (not reproduced in 11 later runs) |
| `s8-2` | ok | passed by timing (see `s8-3`, `s8-4`) | — |
| `s8-3` | D7 failed | dc2 kept the old dc1's machine account; dc1↔dc2 denied each other (F21) | PR #75 |
| `s8-4` | D7 failed | the watchdog stopped dc1 5 s into its rejoin; crash loop (F22) | PR #76 |
| `s8-5` | D7 failed | dc2 could not locate the new dc1: DNS zones not synced (F21) | PR #77 |
| `s8-6` | D7 failed | dc2's replication service kept the old dc1's deleted DSA as partner (F21) | PR #78, then #79 |
| `s8-7`, `s8-8` | ok | passed on the PR #78 build | — |
| `s8-9` | D7 failed | same as `s8-6`: the alias wait (#78) was not the cause | PR #79 |

## 4. Passes that do not count

| Pass | Why it is void | Fixed by |
|---|---|---|
| 1 (2026-11-11) | Classification took ~130 s median (survivor's collector blocked on the dead host); S2 failed on USN-check false positives | F11, F12; PRs #59, #67 |
| 2 (2026-11-24) | S5 lost a GPO folder on failback, and the sysvolreset abort then blocked every failback, so S6/S7/S9 timed out; S2 dbcheck backlink; S7 load-report bug | F13–F16; PR #70 |
| 3 (2026-11-27) | S2 failed on backlink errors carried by the `ha-baseline` snapshot; S4 test bug (one `ldbadd` stops at an exhausted RID pool) | F17, F18; PRs #71, #72; new snapshot `ha-baseline-bl` |
| 4 (2026-11-27/28) | A second controller ran unseen and fought over the lease | F19; PR #73 (and F20, PR #74) |

Lesson kept in the design doc: once a row leaves the testbed unhealthy, every later row fails on that, so the first
failure of a pass is the one to read.

## 5. Known limits of these results

- Two VMs on one host (edt1). "Power-off" and "isolate" are libvirt and bridge faults, not real hardware or switch
  failures.
- The testbed DCs have no working DNS forwarder (B's isolated edy has no listener on sh0; A's DCs cannot reach A's
  edy through macvlan). No stress row needs one.
- S7's 500 ms threshold is the proposal from §12 and still needs the owner's agreement.
- Open owner decisions from the design doc remain open: the witness machine and live DC networking.
- `s8-1`'s failed class-B seize is unexplained (not reproduced since).
- A read-only code review of this period (2026-12-04) found issues the drills did not hit. Open, in order:
  1. A second rebuild flag for the same DC can be ignored: the placement hash has no epoch and USN reasons repeat,
     so `rejoined.json` (PR #76) still matches.
  2. The join partner (dc3/dc1) gets none of the PR #75–#79 checks before its own restart.
  3. The partner refresh starts 60 s after `ha-dc-rejoin` without checking that the join finished.
  4. Expired bounded waits are not reported to the controller and can exceed its 1500 s call timeout.
  5. The controller renews no lease while it orchestrates a rebuild (≥ 150 s), so the holder self-fences.
  6. Older: a USN flag raised while the holder is lost can make every seize fail; a failback that fails after its
     transfer is never retried.
  Fixing 1–5 changes the agent and controller, so S8 must pass three runs again afterwards.

## 6. Next

Fix the review's open issues (§5) and run S8 three times again, then owner review of this page. Only after that is
an HA test on the live lab proposed (design §12 exit rule).
