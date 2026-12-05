# AD lab HA — stress results

The stress program of [HA-MULTI-HOST.md §12](HA-MULTI-HOST.md#12-stress-program-must-pass-before-any-test-on-edt1)
on the two-VM testbed (`adl-ha-a`, `adl-ha-b`; realm `HA.TEST.LAB`, dc1+dc2 on A, dc3+dc4 on B). The exit rule is that
every row passes three runs in a row, then the owner reviews this page. **Nothing here has touched the live lab
(AD.EDT1.LAB).** That still waits on the owner's review.

**Status: three clean passes in a row (5, 6, 7) for S1–S7, S9 and S10, and three clean S8 runs in a row on the final
rebuild code (`s8-23`, `s8-24`, `s8-25`).** S8 found five rebuild bugs on the way (F21–F23; PRs #75–#79, #84), and the
code review's rebuild-path issues are fixed (F24, PR #81). Ready for the owner's review.
Every pass started from the snapshot `ha-baseline-bl` (dbcheck-clean on all four DCs, checked by `tb-reset.sh` before
each pass) with one controller (`flock`, F19). Raw results: `~/.local/state/adl-ha/results/stress-{5,6,7}.jsonl` and
`s8-*.jsonl` on edt1 (controller events of each S8 run under `sim-archive/`; from `s8-18` on, both agents' audit
logs, state files and DC logs too, under `evidence/`).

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
nothing lost). Counted runs, on the PR #84 build with the PR #85 drill (2026-12-05 08:07 → 09:48):

| Run | D7: held after | healthy after rebuild | roles on dc1 | users during / after | dup SIDs | D9: detected after | users kept | dup SIDs |
|---|---|---|---|---|---|---|---|---|
| `s8-23` | 21.2 s | 725 s | 7/7 at once | 5 / 5 | 0 | 90 s | 10/10 | 0 |
| `s8-24` | 21.2 s | 441 s | 7/7 at once | 5 / 5 | 0 | 245 s | 10/10 | 0 |
| `s8-25` | 19.9 s | 441 s | 7/7 at once | 5 / 5 | 0 | 95 s | 10/10 | 0 |

In every counted run the rebuild itself (remove-dead → rejoin → join verified → every partner refreshed and verified)
took 2–2½ min with each partner complete in its first round; the rest of "healthy after" is the wait for replication
to settle plus the 90 s failback hold. D9 detection ranged 85–365 s over all D9 runs that detected (the USN check
compares with partners once a minute; its spread is not explained further).

The earlier clean set (`s8-10..12`, PR #79 build) is superseded: the review fixes (PR #81) and F23 (PR #84) changed the
agent and controller after it.

Runs that do not count (each found or confirmed a bug, or the drill was wrong; the runs before a fix are void):

| Run | Result | Cause | Fixed by |
|---|---|---|---|
| `s8-1` | D7, D9 failed | D7: the class-B seize returned not-ok; the evidence was wiped by the next reset (cause **unknown**). D9 then ran on the broken testbed | — (not seen again) |
| `s8-2` | ok | passed by timing (see `s8-3`, `s8-4`) | — |
| `s8-3` | D7 failed | dc2 kept the old dc1's machine account; dc1↔dc2 denied each other (F21) | PR #75 |
| `s8-4` | D7 failed | the watchdog stopped dc1 5 s into its rejoin; crash loop (F22) | PR #76 |
| `s8-5` | D7 failed | dc2 could not locate the new dc1: DNS zones not synced (F21) | PR #77 |
| `s8-6` | D7 failed | dc2's replication service kept the old dc1's deleted DSA as partner (F21) | PR #78, then #79 |
| `s8-7`, `s8-8` | ok | passed on the PR #78 build | — |
| `s8-9` | D7 failed | same as `s8-6`: the alias wait (#78) was not the cause | PR #79 |
| `s8-10..12` | ok | clean on the PR #79 build; superseded by PRs #81, #84 | — |
| `s8-13` | ok | first run on the PR #81 build | — |
| `s8-14` | D7 failed (drill) | the rebuild started 16 s after A booted and PR #81 clears the flag at the rejoin, so dc1 was held for only 4 s and the 5 s status poll missed it. A's audit shows it held at boot and never started before the rejoin | PR #82 (drill: audit evidence) |
| `s8-15` | ok | — | — |
| `s8-16` | D9 failed | the rollback was never flagged and the testbed never recovered; the next reset wiped both agents' state, so the cause is **unknown** (D9 detected in every other run that started from a healthy testbed) | — (evidence capture added: `s8n2.sh`, liveness log) |
| `s8-17` | D7 failed (drill) | the drill's hard power-off left a NUL-filled line in A's audit; the drill's audit parse stopped at it | PR #83 (drill) |
| `s8-18` | ok | — | — |
| `s8-19` | D7 failed | dc2's replication service, restarted with clean repsFrom, refused both DNS NCs from the new dc1 for good (F23) | PR #84 |
| `s8-20`, `s8-21` | ok | first runs on the PR #84 build | — |
| `s8-22` | D7 failed (drill) | the failback's transfer was verified from dc3 and dc1 held all seven roles minutes later, but D7 read dc1's local roles once, right after healthy (the DNS partition roles reach dc1's view by replication). Not proven: the drill did not record what it saw | PR #85 (drill: bounded wait, records `roles_first`) — `roles_first` was 7/7 in every run since |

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
- Two S8 failures are unexplained: `s8-1`'s class-B seize and `s8-16`'s D9 (rollback never flagged). Neither
  recurred; from `s8-18` on every run keeps both agents' state, so a recurrence will leave evidence.
- Three D7 failures were drill faults (`s8-14`, `s8-17`, `s8-22`); each drill fix is in the table with the evidence
  that the system behaved. `s8-22`'s explanation is likely but not proven.
- The code review of 2026-12-04 (issues 1–6) is addressed in PR #81 (F24). Not changed, judged low risk: `tb-forest.sh`
  hands the admin password file over the shared root-runner directory with mode 0660; an authfile inside a DC's /tmp
  is still removed when its command ends after the controller gave up waiting (it is lost only if the container dies
  first). Also open from the review: the crash-loop hold expires and restarts the DC about every 2 min.

## 6. Next

Owner review of this page. Only after that is an HA test on the live lab proposed (design §12 exit rule).
