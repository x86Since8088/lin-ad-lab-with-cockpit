# samba-ad-lab — open work

The single list of open work for this repo (lab on host edt1: DCs `dc1`–`dc5`, `client1`–`client10`, `rdp1`/`rdp2`,
`adlab-ca`, extra-forest DCs `ad2-dc1`/`ad2-dev-dc1`, and the cockpit-adlab plugin). Every item below was checked
against git and the live host on **2026-10-15** (each section was then re-checked by independent skeptical
verifiers; their corrections are folded in). Tick or delete an item in the SAME PR that closes it; add a line when new
open work appears. Memory only points here (`samba-ad-lab-todo`; incident record
`samba-ad-lab-service-restart-loop-2026-10-04`).

## Live state (verified 2026-10-15, after the 11:44 reboot)

- `cockpit-adlab` **1.19.2** (AD Objects: type chips toggle, recursive search with an "in" column, fix for the object table going empty/wrong after fast tree clicks (stale reply painted last), console tracing `adlabDebug(true)`) deployed 2026-11-19 from merged main (PR #60); `deploy.sh --verify` PASS; `payload-1.19.1` kept for rollback. Verified in a stub harness with random reply latency; browser E2E against edt1 not run (needs the cockpit login).
- `cockpit-adlab` **1.19.1** (schema-driven object picker: Search… on Members/Managed By and every DN field, verb args with a picker, Rename/Move, Add to a group; system objects hidden by default) deployed 2026-11-11 from merged main (PRs #48, #49); `deploy.sh --verify` PASS; `payload-1.19.0` kept for rollback (1.18.0 payload no longer on disk). Live read-only check: the group's member/managedBy fields carry pickers, search finds `grp-site-sdn-admin`, container picker lists 15 entries. Browser E2E against edt1 not run (needs the cockpit login); UI flows were exercised in a stubbed harness.
- `cockpit-adlab` **1.18.0** (PKI tab: CA chain view, verbs `pki-ca-chain`/`pki-intermediate-create`, intermediates in `pki-ca-list`) deployed 2026-11-09 from branch `feat/pki-ca-chain` (PR pending merge); `payload-1.17.0` kept for rollback.
- `cockpit-adlab` **1.17.0** (PKI tab: view CA public keys/certs, verbs `pki-ca-list`/`pki-ca-cert`) deployed 2026-11-09 from branch `feat/pki-ca-public-key-view` (PR pending merge); `payload-1.16.1` kept for rollback.
- `cockpit-adlab` **1.16.1** deployed 2026-10-15 20:29Z from merged main (`ff73a8f`, PR #35) —
  `/usr/local/sbin/adlab-admin` -> `/opt/cockpit-adlab/payload-1.16.1/bin/adlab-admin`, post-install assertions ok,
  `payload-1.16.0` retained for rollback. `config` now distinguishes `present`/`missing`/`unreadable`/`in-container`:
  as eddie `admin_pass_file` is `status=unreadable exists=null` (was the false "missing"), as root `status=present`;
  `gpo_template_dir` is `in-container` (it is a path inside a DC container, never on the host). `status` reports 17
  containers; `domain-info`, `fsmo-show`, `dc-list`, `schema` all exercised against the new build.

- `samba-ad-lab.timer` fires `samba-ad-lab.service` 45 s after boot; the service is **disabled** (no
  `multi-user.target.wants` link). This boot: timer fired 11:45:12, lab start ran 57 s, `Result=success`, `NRestarts=0`;
  `multi-user.target` reached at 25.4 s with no `samba-ad-lab` in its chain; power-profiles-daemon active at 11:44:57
  (inside gnome-shell's 25 s window) with 0 D-Bus timeouts. The "before" numbers (1m36s, the ppd timeout) come from the
  2026-10-08 boot record in memory; the journals of earlier boots are rotated and can no longer be re-derived.
- The repo's `samba-ad-lab.timer` and `samba-ad-lab.service.d/10-bounded-restart.conf` are byte-identical to
  `/etc/systemd/system` (PR #34). `samba-ad-lab.service` itself is a template (`@LAB_DIR@`) and still carries
  `[Install] WantedBy=multi-user.target`: a stray `systemctl enable samba-ad-lab.service` would re-gate boot (rollback
  path only).
- **Host-only, not in the repo:** `/etc/systemd/system/adlab-container-supervisor.service.d/10-killmode.conf`
  (`KillMode=process`). `adlab-container-supervisor.timer` (every minute) is what starts `ad2-dc1`, `ad2-dev-dc1` and
  `adlab-ca` at boot, and podman leaves a started container's conmon in the caller's cgroup; without the drop-in systemd
  SIGTERMs those conmons when the oneshot exits (samba exits 127 each minute, `adlab-ca` loses its conmon). With it all
  three are up with live conmons (checked after this boot). The supervisor journal now logs "Found left-over process N
  (conmon) in control group … Ignoring." three times a minute: benign, do not "fix" it by reverting the drop-in.
  Rollback: remove the drop-in directory and `systemctl daemon-reload`.
- **Restored by hand 2026-10-15:** `chronyd` on `dc1`–`dc5` (see the first code follow-up); it lasts until those
  containers restart.

## Code follow-ups

- [x] **DC `chronyd` does not survive a container restart (regression of PR #33 signed time)** — `21-start.sh` part
  done in PR #38: `clear_stale_pidfiles` (the PR #34 helper, generalised) clears `/run/chrony/chronyd.pid` from each
  stopped DC's layer before `podman start`, and `dc-entrypoint.sh` removes it before `chronyd -x`. Stub-tested only;
  not yet exercised across a real DC restart or reboot. Manual recovery meanwhile:
  `podman exec dcN sh -c 'rm -f /run/chrony/chronyd.pid; chronyd -x -f /etc/chrony/adlab-dc.conf'`.
- [ ] **Verify the DC chronyd fix across a real DC restart or reboot.** At the next boot: `podman top dcN -eo comm | grep -c chronyd`
  is 1 on all five DCs, with no `WARNING: chronyd failed to start` in `podman logs --since <boot> dcN`, and `21-start.sh`
  prints `note: dcN: removed stale chronyd.pid` for any DC that had one (a clean stop may leave none). Until then PR #38 is stub-tested plus a real
  `podman mount`/`unmount` pass on a stopped container only.
- [ ] **Track the system installer.** The repo-root `install.sh` (15.9 KB, 2026-09-07) installs the sysvol scripts under
  `/usr/local/libexec/samba-ad-lab/` but is not whitelisted in the ignore-everything `.gitignore`, so it exists only in the
  live checkout (`git ls-files` shows `install-start.sh`, `cockpit-adlab/install.sh`, `sysvol/install-timer.sh`, `tools/install-tools.sh`
  but not `install.sh`). Add `!install.sh`, review it (it runs as root) and commit it.
- [ ] **Rebuild the DC image and rolling-recreate `dc1`–`dc5` so the `dc-entrypoint.sh` chronyd pidfile cleanup is
  baked in (PR #38).** The running DCs keep the old entrypoint in their image layer, so until then only the
  `21-start.sh` pre-start cleanup protects them (the lab-start path only, not a bare `podman restart dcN`).
  Non-destructive for the primary DCs (their forest lives in `/opt/sc/lab-state`); one DC at a time, let replication
  settle (`30-verify.sh`). `ad2-dc1`/`ad2-dev-dc1` run an older image without chrony — never recreate them to "fix" this.
- [ ] **The supervisor's unit files vanished on 2026-10-15 ~21:47 and took the extra-forest DCs down for ~38h.** `/etc/systemd/system/adlab-container-supervisor.{service,timer}` were deleted. Only `adlab-container-supervisor.service.d/10-killmode.conf` remained. It was NOT `container-supervise-disable`: that verb stops the timer, and the timer stayed loaded as `not-found`, still running. The next `daemon-reload` came at 21:47:19–21, from two inbox-runner jobs. It reloaded the service without its unit file, so the drop-in's `KillMode=process` no longer applied, and systemd reaped the cgroup that held `ad2-dc1`/`ad2-dev-dc1`'s conmons. Both died at 21:47:22 with exit 127. Nothing restarted them: the supervisor service could not load, and its start counters stayed at 4059. Restored 2026-10-17 11:31 CDT with `adlab-admin container-supervise-enable`. That rewrote the units, `KillMode=process` applies again, the supervisor started both DCs, samba listens on 389/88/445, and the conmons survive later ticks. **Open:** find what deleted the files. No job in `/srv/jobs/outbox` and no journal line names it. Also consider not holding long-lived conmons in a oneshot's cgroup at all, e.g. start the DCs in their own scope (`systemd-run --scope`), so losing the unit cannot kill a forest that has no persistent state.
- [ ] **Supervisor unit generator lacks `KillMode=process`.** `cockpit-adlab/adlab-admin` `v_container_supervise_enable`
  (the unit text is a string literal in that function) writes `Type=oneshot`/`User=root`/`ExecStart=… container-supervise` with no `KillMode`
  (the deployed `/usr/local/sbin/adlab-admin` is the same). The drop-in keeps edt1 working across regeneration; emit
  `KillMode=process` from the generator (with a comment saying why) so a fresh install is right too. Same trap and fix as
  `samba-ad-lab.service`.
- [ ] **Supervisor counts a start as success even if the container dies seconds later.** In `v_container_supervise`
  (`cockpit-adlab/adlab-admin`) a `podman start` that returns 0 resets the entry to `{"starts": n+1}`, so
  `attempts` never increments and the 5-retry/backoff limit can never trip: `/var/lib/adlab/container-supervisor.json`
  today shows `rdp1` 16266, `rdp2` 16265, `ad2-dc1`/`ad2-dev-dc1` 4059 starts each and no attempts. Treat a previous
  supervised start with `FinishedAt − StartedAt < 15 s` as a failed attempt, back off, give up after the existing 5, and
  record the exit code in `last_error`.
- [ ] **Rebuild the `ad-rdp` image so new containers carry the entrypoint pidfile cleanup (PR #34).**
  `localhost/ad-rdp:latest` was built 2026-08-27 and `rdp1`/`rdp2` still run it; `21-start.sh` `clear_stale_xrdp_pids`
  already protects them (at the 2026-10-15 clean reboot it was a no-op; the hard-reset path with a real stale pidfile has
  not been exercised since the stub test). **Never recreate `rdp1`** (its domain join lives in its writable layer) and
  note that `rdp/20-up-rdp.sh` L15 runs `podman rm -f` on every rdp container unconditionally — give it the same
  refuse-to-rm guard. `rdp/10-build-rdp.sh` L16 builds straight to `$IMG_RDP` (`rdp/rdp.env` L18 =
  `localhost/ad-rdp:latest`), so a throwaway-tag build needs an `IMG_RDP` override.
- [ ] **Extra-forest DCs have no persistent state.** `ad2-dc1`/`ad2-dev-dc1` were created by the plugin
  (`cockpit-adlab/adlab-admin` `_run_dc`, called from `v_domain_add`), which mounts only `administrator.pass` — no
  `/var/lib/samba` volume — so `podman rm` destroys the forest. `20-up.sh`'s extra-forest block (L145–148) does
  `podman rm -f` then `podman run` for any extra DC that is not running (its L105 comment says an existing container "is
  left alone"; the code does not); it is dormant only because `EXTRA_DOMAINS=()` in `/etc/samba-ad-lab/lab.env`. Give
  extra forests a state mount like `dc_state_args` and make both paths refuse to `rm` an existing container. Until then
  never run `20-up.sh` with `EXTRA_DOMAINS` set.
- [ ] **The Python suite must run as NON-ROOT; one test fails under `sudo`/the job runner.**
  `test_config_verb_reports_resolved_paths` asserts `env_file_source == "env:ADLAB_ENV"`, but `$ADLAB_ENV` is honoured
  only when `euid != 0` and the file is owned by the caller — deliberately, since "an env var that redirects a root
  process's config is a privilege escalation" (`adlab-admin` L60–62). Run as root it resolves via `install.conf`
  instead and the assertion fails. **Pre-existing, not a regression:** the same single test fails on 2fba7fb
  (269 passed / 1 failed) exactly as on current main. Either skip it when `os.geteuid() == 0`, or document the suite as
  non-root-only. As eddie: 273 passed.

## Review, Windows test and demo (2026-12-05)

Sources (outside the repo): `~/Documents/ClaudeSystem/adlab-review/REVIEW-2026-12-05.md` (§5 lists every recommendation),
`WINDOWS-COMPAT-2026-12-05.md`, the demo in `~/Documents/ClaudeSystem/adlab-demo/` (`CAPABILITIES.md`, `chapters.md`) and the
demo spec in `~/Documents/ClaudeSystem/cockpit-e2e/demo/`. Done in another session; nothing from it was committed. Windows
VMs may be started and stopped for these items, never rebooted or reset to chase a fault.

### Bugs (found while recording the demo)
- [x] **DNS page lists no SRV records** (fixed in 1.22.1: `dns-records` walks the tree) in `ad.edt1.lab` or `_msdcs`; `dns-records` probably lists only the zone apex.
- [x] **`client-onboard` IP collision** (fixed in 1.22.1: picks a free address): it derives the IP from an index, so it can pick an address already in IPAM. Pick
  a free address from IPAM instead.
- [ ] **A slow helper (1–2+ min) shows only "Loading…"**, even after it times out. Show the timeout or error.
- [ ] **Deleting a user needs the display name**, not the sAMAccountName.
- [ ] **Escape does not close the New, Delete or Rename dialogs** (seen under Playwright; check with a real keyboard first).
- [ ] **`gpo-unlink` logs "No GPO(s) linked" as an error** when there is nothing to unlink; treat it as a no-op.

### Windows test failures
- [ ] **Domain members do not get time from the DCs (MS-SNTP).** All three members are `NT5DS` but sit on the local CMOS
  clock (leap indicator 3, peer `Pending`); plain NTP to dc1 works, so the signed path (chrony `ntp_signd`) fails. Needs
  a `w32tm` debug trace as admin. Biggest Windows gap together with reverse DNS.
- [ ] **Reverse DNS for the lab ranges leaks to the ISP:** PTR queries for 172.15.4.0/24 are forwarded upstream and come
  back with AT&T names. Add reverse zones for 172.15.4.0/24 and 172.20.10.0/24 (or refuse RFC1918 PTRs upstream).
- [ ] **ADWS (9389) is absent**, so `Get-ADUser`/`Get-ADDomain` and the RSAT AD module fail. Decide: document as a Samba
  limit, or provide an ADWS stand-in.
- [ ] **`DirectoryEntry` over 636 with the SSL flag returns "operations error"** on the member servers, while
  `LdapConnection` Negotiate/Kerberos binds over 636 work. Find out why.
- [ ] **The libvirt VM `w11client` presents as `WS2025-MEM2` and fails its secure channel** (Netlogon access denied,
  gpupdate 1129); its own AD object `WIN11CLIENT` is orphaned. Rejoin needs domain credentials: **owner's step**. Then
  remove the stale computer objects and DNS records (`win11client`/`ws2025-mem2` both at .51).

### Review gaps (REVIEW §5; P1 first)
- [ ] **P1 Prove GPO on a real Windows client** (`registry.pol` value, `GptTmpl.inf` right, startup script; `gpupdate`,
  `gpresult`) and record it in `docs/reference/SYSVOL.md`. The Windows test already shows a new linked GPO applying on
  two member servers.
- [ ] **P1 Link the lab Windows GPO to a real OU** and remove the empty OUs (`OU=LabWorkstations`, `OU=WIn11`) and the
  empty/orphan GPOs.
- [ ] **P1 Cross-forest DNS:** conditional forwarder verbs; `domain-trust-create` sets them on both sides.
- [ ] **P1 Clean up the 500 `stress-*` users** in `OU=adlab-stress` (owner's OK) and make `stress/60-stress.sh` clean up
  after itself.
- [ ] **P2 GPO authoring beyond ADMX `registry.pol`:** security templates, GPP, logon/startup scripts; link order,
  enforced and block inheritance; an RSoP-like view.
- [ ] **P2 DNS zone verbs:** zone create (with the reverse zones above), conditional forwarders, scavenging 7/7 days.
- [ ] **P2 Sites and subnets** for 172.15.4.0/24 and 172.20.10.0/24.
- [ ] **P2 Extra forests in the scripts:** sysvol, verify, agent, TLS and the `dc` enums iterate `list_domains()`.
- [ ] **P2 New-forest wizard:** `domain-add` still needs ~8 manual steps (1.5–2.5 h).
- [ ] **P2 Fine-grained password policies, an `ntp-check` verb, an LDAPS expiry alarm** (dc1's cert expires 2027-09-01).
- [ ] **P3** functional level above 2008 R2 (find the real Samba ceiling), per-forest admin passwords, schema LDIF import,
  `redircmp`/`redirusr` to lab OUs, decide on the child-domain-as-forest naming.

## HA: multi-host DCs (design: [docs/design/HA-MULTI-HOST.md](docs/design/HA-MULTI-HOST.md))

Owner directive 2026-11-11: edt1 is the active host, mini-srv (later) is the passive failover host, DCs are balanced
across hosts, and edy trusted nodes drive this through a management API. **No phase touches the live lab until the owner
approves that phase.** Phases 0–3 run on the two-VM testbed only (design §10).

**GATE (owner 2026-11-11): "you cannot test this on edt1 until design is finalized and fully stress tested."** The design
was signed off as final on 2026-11-11, and the isolated testbed was approved on edt1. **No HA test touches the live lab**
until the stress program (design §12) passes and the owner reviews the results.

- [x] **Owner: sign off the design as final** and choose the testbed host. Signed off 2026-11-11; testbed host = edt1 (isolated VMs).
- [x] **Phase 0a: testbed VMs + plugins + isolated edy (built 2026-11-11).** `adl-ha-a` (192.168.2.41 / 10.31.0.11) and
  `adl-ha-b` (.42 / .12) on edt1, libvirt net `adl-shared` (edt1 10.31.0.1). Both VMs carry edt1's six cockpit plugins at
  edt1's versions. The isolated edy cluster runs `adl-edy-a` (founder) + `adl-edy-b` (second trusted, PKI replica) on edy
  1.0.0.202611110517, replicating both ways. edt1's fleet has no record of them. Autostart is OFF, so after an edt1 reboot
  start them with `virsh start`. Secrets (cockpit/sudo password, edy API keys) are in `~/.config/adl-ha/` (0600); the edy
  admin/master/safe passwords stay root-only in the VMs.
- [x] **Phase 0b: keep edy current.** `tb-edy.sh install-trigger`: eddie user units `adl-ha-edy-update.{path,timer}`
  (promoted main build changes + daily) run `tb-edy.sh update` (B then A, health gate, rollback; skips stopped/current VMs).
- [x] **Phase 0c: test forest `HA.TEST.LAB` (2026-11-11).** dc1+dc2 on A (Default-First-Site-Name, all FSMO on dc1),
  dc3+dc4 on B (site adl-ha-b), all `[ALL GOOD]`, site SRV records resolve. Baseline snapshot `forest-baseline` of
  both VMs (`tb.sh revert forest-baseline --yes-revert` resets both together). `dc-entrypoint.sh` takes an optional
  `SITE` (live DCs unaffected until an image rebuild, and then only when SITE is set). Two Ubuntu 24.04 VMs `adl-ha-a`/`adl-ha-b`
  (4 vCPU / 8 GB / 40 GB; ssh key-only, cockpit + cockpit-podman + the cockpit-adlab plugin, rootful podman). Per VM:
  LAN `192.168.2.41`/`.42`, an isolated VM-local subnet (`172.31.4.0/24` / `172.31.5.0/24`, in-VM podman bridge, no DCs),
  and a shared subnet on edt1 `10.31.0.0/24` (libvirt `adl-shared`, edt1 .1, no forward/DHCP/DNS) where the DCs of BOTH
  VMs live (macvlan, A .16/28, B .32/28; VIPs .53 DNS anycast, .100 writer). **Isolated edy-proxy-go
  deployment**: A runs first-run new cluster, B registers with A; nothing registers with or uses edt1's edy (script still
  to write: port the `edy-testcluster` recipe into the VMs, listen on ha0 only, DHCP/PXE/netboot/ARP off). Then the test
  forest `HA.TEST.LAB` (never `AD.EDT1.LAB`), 2 DCs per VM on the shared subnet, AD site per VM (by /28); admin password
  generated root-only on the VM; `qemu-img` snapshot once green.
  **Keep edy-proxy-go current on both VMs** (owner 2026-11-11): `ha-testbed/tb-edy.sh update`. It takes the promoted main
  build (as `edy-testcluster` does), rolls B then A, gates each step on health, rolls back automatically, logs to
  `ha-testbed/edy-versions.log`, and runs on every new main build plus daily. Both VMs must be current before each
  stress run. Exit: `30-verify.sh` green on both VMs, cross-site
  replication green.
- [ ] **Phase 1: lab.env multi-host.** (The testbed's `tb-forest.sh` is the working reference for per-host DCs, sites
  and the macvlan shared subnet.) A per-host block in lab.env (host → subnet, network, DC indexes, site,
  forwarder), `dc_ip` that follows the host, `20-up.sh --host H` that brings up only that host's DCs, a site/subnet
  bootstrap (`samba-tool sites create`, `sites subnet create`, `sites setsite` at join), and `fix_ad_resolv` with one DC
  per host. No behavior change for a single-host lab.env (the live lab file stays valid). Exit: testbed rebuilt from these
  scripts; existing `tests/` pass.
- [ ] **Phase 2: read-only `ha-*` verbs.** `ha-status`, `ha-health`, `ha-rejoin-check` in `cockpit-adlab/adlab-admin` +
  schema + tests (non-root suite). Can deploy to live edt1 after review since they are read-only (owner OK still asked).
- [ ] **Phase 3: lease, watchdog, fenced SYSVOL.** `adlab-ha-watchdog` timer + `/var/lib/adlab/ha/{placement,lease}.json`;
  `sysvol-replicate.sh` uses the writer lease + directory cross-check, freezes on mismatch; GPO/SYSVOL verbs refuse
  without the lease; `21-start.sh` boot fencing. All gated on `HA_MODE=1` (off = today's behavior). Mutating `ha-*` verbs
  with `epoch` + `op_id`: placement-apply, dc-deploy/remove/rebuild, fsmo-transfer/seize (class A gate), sysvol-writer,
  drain/undrain, fence/unfence, attest-host-dead. `tools/ha-sim.sh` = scripted controller. Exit: drills D1–D9 (design §9)
  pass on the testbed, each with a recorded result.
- [ ] **Phase 3b: stress program** (design §12, S1–S9: failover soak ×50, partition flapping, lease edge cases, cross-host
  write load, SYSVOL churn, boot storms, mini-srv-budget pressure, negative tests, controller loss). All rows pass three
  runs in a row; results in `docs/design/HA-STRESS-RESULTS.md`; owner review. Required before ANY HA test on edt1.
  - 2026-11-23: pass 1 (2026-11-11) S1 49/50, S10 100/100, S2 failed (USN false positives, fixed PR #59). Failover
    classification fixed (design F11/F12): S1 ×10 samples `classify-1` 10/10 (median 60 s, tail 159 s) and, after the
    sam.ldb repsFrom read, `classify-2` 10/10 in 51–57 s. Testbed snapshot `ha-baseline` (2026-11-19). Next: full
    pass from `ha-baseline-bl` (`tb-reset.sh ha-baseline-bl && run-stress.sh stress-N`; `ha-baseline` carried backlink errors, F17), three clean passes in a row.
  - 2026-12-04: passes 5, 6, 7 (2026-11-28 → 11-30) clean, 193/193 each; S8 (D7, D9) clean three runs in a row
    (`s8-10..12`) after four rebuild fixes (F21, F22; PRs #75–#79). Results: `docs/design/HA-STRESS-RESULTS.md`.
    Open before owner review: the code review's issues in the rebuild path (results §5), then S8 three times again.
  - 2026-12-05: review issues fixed (F24, PR #81) and one more rebuild bug found and fixed (F23, PR #84); S8 clean three
    runs in a row on that build (`s8-23..25`). Two unexplained S8 failures (`s8-1`, `s8-16`) noted. **Waiting on the
    owner's review of `docs/design/HA-STRESS-RESULTS.md`; no HA test on edt1 before it.**
  - Testbed gap: B's isolated edy has no DNS listener on sh0 (10.31.0.12) and A's DCs cannot reach A's edy (macvlan),
    so testbed DCs have no working forwarder. Not needed by the stress rows; fix with the edy-proxy-go dev session.
- [ ] **Phase 4: edy controller** (edy-proxy-go session, not this repo; feature requests relayed 2026-11-11 to the
  "edy-proxy-go dev" session): host-cluster entity, Hosting Domain
  Authentication toggle, controller on raft leader, lease renewal, state machine, alerts; conditional forwarding for AD
  zones, DHCP DNS = one DC per site, Kerberos settings hints (`_gc._tcp`, kdc fallback list). Re-run D1–D9 with
  `edy-testcluster` as controller + witness. Live-fleet registration of test nodes needs the owner's go-ahead.
- [ ] **Phase 5: mini-srv live** (needs owner approval + mini-srv netbooted): `static-mini` 172.15.5.0/24 routed, sites
  `edt1`/`mini-srv`, join `dc6`/`dc7`, move dc4/dc5's roles to dc1, demote dc4/dc5 one at a time (`30-verify.sh` between
  each), `HA_MODE=1` with manual-attest failover, nightly `domain backup online` kept cross-host. Then drill D1, D5, D6
  live with the owner present.
- [ ] **Phase 6: automatic failover** (blocked on the owner's witness decision: a third-failure-domain trusted node).
  Prerequisite also: extra forests get persistent state before they join HA (see the code follow-up above).

## Owner decisions

- **From the 2026-12-05 review (REVIEW §6):** may the AD Recycle Bin be enabled (irreversible) and the lockout
  threshold set from 0? May the 500 `stress-*` users and the empty OUs be deleted? Should extra forests be durable
  (state mounts, supervised, in HA scope)? Is the cross-forest trust a real requirement? Which functional level should
  be shown to Windows Server 2025? Which Windows VMs may be used for the GPO proof?
- **HA tiebreaker (blocks Phase 6 only).** Owner 2026-11-11: "the other nodes that have to talk with trusted should have
  a vote". Counted one vote per failure domain (design §5.2), so automatic failover to mini-srv needs any voting edy node on
  a THIRD machine (cloud edge, SBC, another bare-metal host). Which one? Until then failover is manual-attest
  (`ha-attest-host-dead`). Other HA defaults are in design §11 and stand unless overridden.

- **Root executes lab scripts from the SMB share.** `samba-ad-lab.service` has
  `ExecStart=/srv/smb/share/sc/ai-orchestrator-group/ai-orchestrator-storage/projects/samba-ad-lab/source/21-start.sh`
  (mode 775, `eddie:smbusers`, setgid dir; `smbusers` has one local member, `eddie`; remote writers depend on the share
  ACL). The trust surface is the whole tree, not one file: `21-start.sh` `cd`s to its own directory, sources
  `rdp/rdp.env` → `../lab.env`, and runs `40-agent.sh` → `agent.env`; the parent `projects/samba-ad-lab` is `root:users`
  2775. The sysvol scripts were moved to `/usr/local/libexec/samba-ad-lab/` by the lab's system installer (the repo-root
  `install.sh`, 2026-09-07 — see the untracked-installer item; PR #31 only fixed their `lab.env` lookup). `lab.env` and `rdp.env` are already installed root-owned under
  `/etc/samba-ad-lab` (identical to the share copies today) but the boot script ignores them, and `agent.env` is not
  installed anywhere. Choose: install `21-start.sh`, `40-agent.sh`, `agent.env` and the `rdp/` helpers under
  `/usr/local` and point them at `/etc/samba-ad-lab`, or accept the risk.
- **Leftover containers beyond `CLIENT_COUNT=10`:** `client11` and `client12` (Created, never started) and `client13`
  (Exited (0), "292 years ago"). Not deleted; remove them or keep them.
- **`samba-ad-lab/source` `stash@{0}`** ("pre-reset snapshot 2026-09-18: superseded draft, work merged via PR 12"): the
  work it protected is merged and the tree is clean; drop it or keep it. Not dropped.
- **Host hygiene (root-owned):** `/etc/adlab/lab-root` (2026-09-08) still points at the share project dir and nothing
  reads it any more; `/usr/local/libexec/samba-ad-lab/sysvol-lib.sh.bak.1789971669` is a pre-PR #31 leftover; branches
  already merged into main remain on origin (`gh api repos/x86Since8088/lin-ad-lab-with-cockpit/branches` lists 10 besides
  `main`, including those of PRs #34/#36/#38) and stale remote-tracking refs linger locally (`git fetch --prune`).

## Not open (for context)

- Restart loop, bounded restart and the boot gate are fixed and verified across a real reboot (PR #34). The stale xrdp
  pidfile is mitigated in `21-start.sh` and the entrypoint; it has been verified only across a clean reboot (the
  hard-reset path is not exercised). The ad2/adlab-ca kill loop is fixed by the host-only supervisor drop-in above, not by
  PR #34 (its generator fix is the second code follow-up). Incident record: memory
  `samba-ad-lab-service-restart-loop-2026-10-04`.
- The Power Mode quick-settings tile and the ppd `amd_pstate` boost `EINVAL` (CPB off in firmware) are not lab issues;
  they are tracked in memory `edt1-power-mode-cpb-disabled` and the cross-project todo. The lab no longer delays ppd, and
  nothing here could look at the tile itself.
