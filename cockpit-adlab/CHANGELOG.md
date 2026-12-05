# Changelog

## 1.22.1 - 2026-12-05

Two bugs found while recording the demo.

- **DNS page shows SRV records.** `dns-records` listed only a zone's top
  level (`samba-tool dns query ZONE @`), so `_tcp`, `_sites`, `DomainDnsZones`
  and `_msdcs`'s `dc`/`gc`/`pdc` subtrees showed up empty. It now walks the
  tree breadth-first in one exec (one authfile; ~2 s on the lab, 65 SRV records
  in `ad.edt1.lab`, 36 in `_msdcs`), names are relative to the zone
  (`_ldap._tcp`), and the result says `truncated` past 400 nodes.
- **`client-onboard` no longer collides on an address.** It took the address
  from the client index, so client11/client12 landed on rdp1/rdp2 (.30/.31)
  and podman refused ("IPAM error: ... already allocated"). It now keeps the
  index address only when it is free, else takes the first free one from
  `CLIENT_BASE`, skipping every container on the network (a stopped one's
  `--ip` too), the DC/RDP/CA ranges and the zone's A records; on an IPAM
  refusal it tries the next free address (3 tries).

## 1.22.0 - 2026-11-23

DNS: **⚙ Settings** opens a fullscreen **DNS server settings** modal.

- **Settings** — a form rendered from the helper's schema (`DNS_SETTINGS`,
  published by `dns-settings`): upstream forwarders (edy-proxy-go DNS, up to
  three, tried in order), dynamic updates, zone scavenging, zone-transfer
  allow/deny. Each field shows its smb.conf key and warns when DCs disagree;
  a per-DC table shows the values and whether a restart is still pending.
- **Apply** (`dns-settings-set`) validates every value (addresses with
  `ipaddress`, no free text reaches smb.conf), rewrites `[global]` on every
  running DC (testparm-checked; restored if rejected), then restarts DCs ONE AT
  A TIME — samba reads these only at start — and stops at the first DC that
  does not answer its zone again. **Preview changes** = the same call as a dry
  run, showing each DC's smb.conf diff.
- **Advanced: config files** — `dns-config-files`: smb.conf (DNS lines
  highlighted), resolv.conf, krb5.conf and hosts of any DC of the forest,
  read-only, plus the pending preview diff.
- **Test resolution** — `dns-forwarder-test`: a name through every DC and
  directly at each DC's forwarders.
- **No delegation form, on purpose:** SAMBA_INTERNAL (4.23.6) stores a child
  NS delegation but answers names under it with an authoritative NXDOMAIN from
  the parent zone (tested on the HA testbed). Names AD does not host already go
  to the forwarders, i.e. edy-proxy-go.
- `dc-entrypoint.sh`: a JOINED DC now gets lab.env's forwarder (join writes
  none; it answered non-AD names NXDOMAIN). Takes effect for DCs created from a
  rebuilt image; existing DCs are set with the form.
- Live read-only check (edt1): dc1-dc5 all forward to 172.16.4.1, every DC
  resolves example.com through itself and at edy; a dry run reports no change.

## 1.21.1 - 2026-11-20

**Fix: 1.21.0 dropped the 1.20.0 drag-to-move feature.** Its `adlab.js` was
edited from a 1.19.2 copy and replaced the 1.20.0 file wholesale. This release
is a three-way merge of both changes (drag to move + selection in the URL); the
only lines removed relative to 1.20.0 are the three the URL change replaces.

## 1.21.0 - 2026-11-20

AD Objects: **the selection is in the URL**, so a reload or a shared link lands
on the same container and object.

- `#/objects?ou=<container DN>&sel=<object DN>` (`ou=gpos` = the Group Policy
  Objects folder, where `sel` is the GPO GUID). Updated with
  `cockpit.location.replace`, so clicking around adds no Back/Forward entries.
- Opening/closing a modal keeps it (the view state rides along in `domOpts()`);
  a tab or forest change drops it.
- An `ou` that no longer exists falls back to the domain root and the URL is
  corrected.

## 1.20.0 - 2026-11-20

AD Objects: **drag a row onto a tree container to move it.**

- Rows in the object table are draggable; a tree container (OU, container or
  the domain) highlights as a drop target. Refused targets: the object's
  current parent, the object itself, anything inside it, and the Group Policy
  Objects folder.
- A drop opens a **Move object** confirmation (from, to, new DN; a warning that
  an OU's or container's contents move with it). Nothing moves until you
  confirm; it runs the same `object-rename` as Rename / move.
- After a move a container reloads the tree, a leaf the list and preview.

## 1.19.2 - 2026-11-19

AD Objects console: filter chips, recursive search, stale lists, console tracing.

- **Type chips toggle.** A chip click changed the filter but never redrew the
  chips, and the handler kept the stale state, so a chip could not be turned
  back on and never looked off. Chips now redraw on each click (`aria-pressed`
  set). With every chip off the list is empty, not the helper's default classes.
- **recursive** checkbox next to the search box: `scope=sub` under the selected
  container, with an **in** column (path below it); hides advanced-view-only
  objects unless Advanced Features is on.
- **Fixed: the object table went empty or wrong after a few tree clicks.**
  Every click starts a listing, and an older, slower reply landing last painted
  the previous container's objects (often an empty list) under the newly
  selected one. Only the newest listing may draw now (`listSeq`); the GPO
  folder listing has the same guard. Reproduced and verified in a stub harness
  with random reply latency.
- **Console tracing:** helper failures always log `[adlab] <verb> failed …`;
  `adlabDebug(true)` (or `localStorage["adlab.debug"]="1"`) traces every call:
  verb, masked args, time and result size, plus dropped stale replies.

## 1.19.1 - 2026-11-11

Object picker: hide system objects by default, as ADUC does.

- `object-list --hide_advanced yes` adds `(!(showInAdvancedViewOnly=TRUE))`.
  On the live forest the container picker went from 162 entries (mostly the
  `CN=System` subtree: DomainUpdates operations, …) to the 15 real ones.
- The picker sends it unless its new **Advanced (system objects)** checkbox is
  ticked, and sorts results: the search base (domain head) first, then by name.
- Test: `test_list_hide_advanced_filters_system_objects` (296 pass).

## 1.19.0 - 2026-11-11

A schema-driven, reusable **object picker** — the ADUC "Select Users, Contacts,
Computers, …" dialog — everywhere the console names a directory object.

- **One picker catalog in the helper** (`PICKERS` in `adlab-admin`). Each entry
  names the object types offered, the search base (`domain`, or a path under
  `CN=Configuration` for authentication policies/silos), what is handed back
  (`dn`, `sAMAccountName` or `name`, with an optional `trim_suffix` for machine
  names), and `include_base` (offer the domain head, for GPO links and moves).
  `schema` publishes it, resolved for the current domain, as `pickers`.
- **DN attributes get a picker from the live schema.** `object-schema` attaches
  a resolved `picker` to every writable DN-syntax attribute (`ATTR_PICKERS`:
  member → users/groups/computers/contacts, managedBy → users/groups/contacts,
  manager/secretary/assistant → users/contacts, assigned authN policy/silo →
  config objects; any other DN attribute → any object). Single vs multi follows
  the attribute's own `isSingleValued`. Read-only and back-link attributes get none.
- **Verb arguments reference pickers by name** (`arg(..., picker="member")`):
  user/group/member/account/computer arguments of the users, groups, SPN,
  crypto, delegation, RBCD, Protected Users, authentication policy/silo and
  member-server verbs, and the DN arguments of the object, OU and GPO-link verbs
  (52 arguments). Arguments that name a NEW object never get one.
- `object-list` gains `include_base` and a `domainDNS` class filter.
- **UI:** one `objectPicker` component (object-type checkboxes, search field and
  button, results table, a Selected list that persists across searches for
  multi-valued targets, double-click to accept a single value, Accept/Cancel)
  and `withObjectPicker` (a "Search…" button beside any field). Wired into the
  object editor (every DN field: Members and Managed By on groups, Manager, …),
  every generic verb form whose argument declares a picker, **Rename / Move**
  ("Move to…" picks the destination container) and **Add to a group** (now a
  searchable multi-select: one search adds the member to several groups, with a
  per-group result). Help entry `object-picker`. `pickerTable` gains `onActivate`.
- Tests: 5 new `TestObjectPickers` cases (catalog closed under reference, the
  annotated arguments, the published catalog, DN fields from the schema,
  `include_base`). The UI flows were exercised in a stubbed-cockpit harness.

## 1.18.0 - 2026-11-09

CA chain view on the PKI tab, plus intermediate CAs.

- **New read-only verb `pki-ca-chain`** (`--id <fingerprint>` or `--issued <file>`
  from `pki-cert-list`). Builds the path leaf -> root over the certs the helper can
  see (node root and intermediates, AD root-trust/AIA/NTAuth) by matching
  Authority Key ID -> Subject Key ID, falling back to issuer DN == subject DN, and
  checks every signature step with `openssl verify -partial_chain` (argv lists, no
  shell). Loop guard and a maximum depth of 8. Returns ordered steps and a status:
  `complete`, `incomplete` (issuer missing / signature does not verify) or
  `untrusted` (root not in the AD root-trust container), plus `chain_pem`
  (leaf first). `--issued` is validated (`^[A-Za-z0-9][A-Za-z0-9._-]*\.crt$`) and
  only ever read from `/ca/issued`; private keys are never read or returned.
- **New verb `pki-intermediate-create`** (`name`, optional `cn`, `days`,
  `key_bits`, `publish`): creates an intermediate CA on the CA node under
  `/ca/intermediates/<name>/` (key mode 600), signed by the root with
  `basicConstraints critical CA:TRUE,pathlen:0`, `keyCertSign,cRLSign`, SKI/AKI.
  Idempotent. `publish=true` also adds it to the AD AIA container (not
  root-trust). The root key stays on the node.
- `pki-ca-list` / `pki-ca-cert` now include intermediates found on the node
  (`published_in: node-intermediate`) and report `ski`, `aki`, `is_ca`, `path_len`.
- **UI:** the CA view modal gains a Chain section (ordered steps, per-step
  signature and status badges; clicking a CA step opens that cert, Back walks
  back; "Download chain (.pem)"); each issued certificate has a **View chain**
  action (`#/pki?modal=pki-chain-view&target=<file>`); a **Create intermediate**
  action button.
- Tests: 12 new `TestPkiChain` cases on real openssl root -> intermediate -> leaf
  fixtures (ordering, complete/incomplete/untrusted, same-DN wrong-key issuer,
  cross-signed loop, depth cap, filename validation, no private key in output).

## 1.17.0 - 2026-11-09

View the public keys / certificates of the CAs on the PKI tab.

- **New read-only verbs `pki-ca-list` and `pki-ca-cert`.** `pki-ca-list` lists
  every CA certificate visible - the CA node's root plus the `cACertificate`
  values in AD (Certification Authorities root-trust, AIA, NTAuthCertificates,
  which may hold CAs that are not ours) - de-duplicated by SHA-256 fingerprint,
  with subject, key algorithm/size, validity and where each is published.
  `pki-ca-cert --id <fingerprint>` (full or >=8-hex prefix; default the node
  root) returns the full detail: issuer, serial, validity, certificate SHA-256,
  public-key (SPKI) SHA-256, the public-key PEM and the certificate PEM. Only
  public material is read (never `ca.key`); the id is validated as hex.
- **PKI tab: "Certification Authorities" table** with a **View public key**
  action per row, opening a deep-linkable modal
  (`#/pki?modal=pki-ca-view&target=<sha256>`) with read-only monospace PEM
  boxes, each with Copy and Download (`.pub.pem` / `.crt`).
- Tests: 4 new `TestPki` cases against real openssl-generated certificates.

## 1.16.1 - 2026-10-15

Stop `config` reporting a present file as missing.

- **`config` conflated "absent" with "I could not look".** Each path was
  reported with `os.path.exists()`, which returns False under `EACCES` just as
  it does for a genuinely missing file. `ADLAB_SECRET_DIR` is `0700 root:root`,
  so a non-root operator running `adlab-admin config` was told
  `admin_pass_file` did **not exist** when the file was there and merely
  unreadable. `config` is the diagnostic README.md and `.envdefault` point
  operators at, so this was the exact class of misleading diagnostic the verb
  exists to prevent. Paths now carry a `status` of `present` / `missing` /
  `unreadable` / `in-container` / `unset`, and `exists` became strictly
  three-valued: `true` only on a successful stat, `false` only for a genuinely
  absent path, and `null` whenever it could not be determined. **Read `status`
  to tell those apart; never infer absence from a falsy `exists`.**
- **`config` stat'ed a container path on the host.** `ADLAB_GPO_TEMPLATE_DIR`
  is "as seen INSIDE a DC container" (`.envdefault`) and every use goes through
  `podman exec`, so the host filesystem cannot answer for it — it was reported
  `false` unconditionally, which read as a missing directory on a healthy lab.
  It now reports `status: in-container` and `exists: null`.
- `install_conf_exists` is unchanged for compatibility; the same information is
  now also available, with a status, as `install_conf_state`.
- Tests: the helper is now module-level `_path_entry` so the permission and
  container branches are testable without root (`os.stat` is faked, because
  root bypasses directory permissions and the test must hold for either user).
  Added a forcing test written against the public `config` verb that fails on
  the old implementation for the right reason.

## 1.11.2 - 2026-09-19

Fix a deploy-time regression that could take the live plugin down.

- **`deploy.sh` payload retention sorted lexicographically.** The "keep exactly
  one previous payload" cleanup used `sort -r`, so `payload-1.9.0` sorted *after*
  `payload-1.10.x`. With 1.10.0 in use and 1.9.0 also present, deploying 1.10.1
  kept 1.9.0 and **removed `payload-1.10.0`** — the directory the live
  `/usr/share/cockpit/adlab/*` and `/usr/local/sbin/adlab-admin` symlinks still
  pointed at. Now `sort -Vr` (semantic version, reversed), so the newest previous
  payload is the one kept.
- **`install.sh` refused a dangling self-owned symlink.** `owned_by_us()` used
  `readlink -f`, which fails once a link target's parent directory is gone, so a
  link into a just-removed payload read as "not ours" and a redeploy aborted with
  `already exists and is not ours`. Now `readlink -m`, which canonicalizes without
  requiring the target to exist: a dangling link still under our root is treated
  as ours and replaced, while a link pointing outside our root is still refused.
  This means a host already broken by the sorting bug self-heals on the next
  deploy instead of needing a manual `rm` of the dangling links.
- Regression test added (`tests/deploy.test.sh`, root-free, DESTDIR-staged):
  reproduces the retention outage and the dangling-link recovery. VERSION → 1.11.2.

## 1.11.1 - 2026-09-19

Fix: `kerberos-audit-status` crashed with `invalid literal for int() with base
10: '0\n0'` on a DC whose log has zero `TGS-REQ SUCCESS` lines. `grep -c` already
prints `0` (and exits 1) on no matches, so the `|| echo 0` guard appended a
second `0`. Dropped the guard and made the count parse take the first number
(empty output = missing log = 0). Regression test added; 225 tests.

## 1.11.0 - 2026-09-19

Contextual help everywhere — a help button on every page tab and every modal
opens a help modal for that view.

- **Every tab** gets a "? Help" button (added centrally in `content()`, keyed by
  the current tab) that opens a help modal describing the tab.
- **Every modal** gets a "?" in its header (added centrally in `modal()` and
  `transientModal()`), so routed modals, schema-driven verb forms and transient
  result/error popups all carry help. The help modal itself has no "?".
- Help content is a curated `HELP` registry for the 13 tabs and the routed GPO/
  object modals; for **verb modals it is schema-backed** — derived from the
  verb's `help` text and its arguments (name, required, choices), so it stays
  accurate as verbs change.
- UI-only (adlab.js/adlab.css); no helper/API change. Verified live in a browser
  (tab help + verb-modal help). VERSION → 1.11.0.

## 1.10.1 - 2026-09-19

Safety fix for the parent-domain feature: `domain-remove` now removes the
domain's podman network **only if the domain owns it**. A child domain (created
with `domain-add --parent`) shares the parent's network, so tearing the child
down must not delete the shared network — it now reports `network_kept` and
leaves it. Regression test added; 224 tests.

## 1.10.0 - 2026-09-19

Domain provisioning can specify a parent domain to join a forest. Since samba AD
does not support in-forest child domains, "joining a forest" is realized the
samba-supported way — a **forest/external trust**. See `docs/DOMAIN-TRUSTS.md`.

- **`domain-add --parent <realm>`** — instead of a standalone forest, the new
  domain is provisioned on the **parent's podman network** (so it can reach the
  parent DC), each child getting its own address block (`.50`, `.60`, …), and is
  labelled with its parent. A contiguous `CHILD.parent` namespace best emulates a
  child domain. Without `--parent`, behaviour is unchanged (independent forest).
- **`domain-trust-create --realm <local> [--parent <partner>] [--type] [--direction]`**
  — establish a forest (or external) trust between the two domains, created on
  **both sides**, run on the local DC (credentials via an authfile, never argv;
  the partner DC is reached by IP with a temporary resolver entry).
- **`domain-trust-list [--realm]`** / **`domain-trust-delete --realm [--parent]`**
  — inspect and remove trusts.
- `domain-list` now reports each domain's `parent`.
- **UI** — the "Add domain" form gains a **parent** field (schema-driven); the
  Domains tab shows a **parent** badge and **Trusts** / **Create trust** actions
  per domain.
- Rationale in help/docs: samba AD is single-domain-per-forest; a parent
  relationship is a trust, and a contiguous child namespace on the parent's
  network is the closest emulation of a child domain.
- 6 new unit tests; 223 total. VERSION → 1.10.0.

## 1.9.0 - 2026-09-19

Crypto control plane — a dedicated "Crypto" tab and schema-backed verbs to
enable or disable encryption per situation across the lab. See
`docs/CRYPTO-CONTROL.md`.

- **`crypto-catalog`** — the schema-backed inventory of every crypto setting
  across situations (Kerberos account etypes posture, Kerberos KDC etypes, SMB
  encryption/signing, NTLM, LDAP/TLS, schannel) with current values, allowed
  choices and the hardened recommendation. This is what the Crypto tab renders.
- **`crypto-account-etypes --account [--set <preset>]`** — read, or set, one
  account's Kerberos encryption types (`msDS-SupportedEncryptionTypes`) live via
  ldbmodify. Presets: `aes-only` (0x18), `aes+rc4` (0x1C), `rc4-only` (0x4),
  `all` (0x1F), `clear` (unset).
- **`crypto-harden --scope <spn-users|all-users|computers> [--preset] [--commit]`**
  — bulk-set etypes across a situational filter; **dry-run by default** (shows
  what would change), applies only with `--commit true`. Never touches krbtgt.
- **`crypto-set --id <catalog id> --value <v>`** — enable/disable a server crypto
  setting (writes the smb.conf param + reload). Danger: a wrong value can break
  authentication, and some params only take effect after a DC restart.
- **UI** — a "Crypto" tab: the account-encryption posture (RC4-allowed vs
  AES-only counts, RC4 SPN-user targets) with one-click SPN-user hardening, and
  the server crypto settings grouped by situation with inline apply and a
  hardened/review status per setting.
- 10 new unit tests (`TestCrypto`); 217 total. VERSION → 1.9.0.

## 1.8.0 - 2026-09-19

Kerberos ticket anomaly detection (Kerberoasting) — a dedicated "Kerberos" tab
and verbs that flag RC4-downgrade service-ticket requests and bulk-TGS sweeps,
plus a static exposure view. See `docs/KERBEROS-ANOMALIES.md`.

- **`kerberos-roast-exposure`** (static, always available) — every SPN-bearing
  account with its `msDS-supportedEncryptionTypes` decoded and an RC4-roastable
  vs AES-only verdict (unset ⇒ legacy RC4). This is the Kerberoastable surface;
  user service accounts are the high-value targets. ldbsearch-based.
- **KDC audit** — the two live detections read the samba/Heimdal KDC audit:
  - **`kerberos-audit-enable` / `-status` / `-disable`** — turn KDC request
    logging on/off. The DC entrypoint starts samba with `--debuglevel=1`, which
    overrides smb.conf `log level`, so the only runtime lever is `smbcontrol` to
    the pre-forked KDC **worker** processes (the master's level does not
    propagate). This is runtime-only and resets on a DC restart.
  - **`kerberos-ticket-requests`** — parsed `TGS-REQ SUCCESS` audit records
    (client, target SPN, requested vs issued etype, source, time), optionally
    within `--window` minutes.
  - **`kerberos-anomalies`** — the two goal detections in one window:
    (1) **RC4 downgrade** — requests whose requested etypes include RC4 (23/24)
    or whose issued service-ticket etype is RC4; (2) **bulk TGS** — accounts
    exceeding a distinct-SPN or total-TGS threshold (defaults 6 / 20), the
    Kerberoasting-sweep signal.
- **UI** — a "Kerberos" tab with the anomalies (RC4 requests + bulk-TGS
  accounts), the exposure table, KDC audit status, and enable/disable controls.
- Detection nuance (from live testing): the KDC issues the service ticket with
  the target account's strongest key, so a client that *requests* RC4 against an
  AES-capable account still gets AES — the tool records both the *requested*
  etypes (`etypes=`, the attacker's downgrade attempt) and the *issued* etype
  (`etype=<tkt>/<svc>`, the roastable one), and flags either.
- 10 new unit tests (`TestKerberos`); 207 total. VERSION → 1.8.0.

## 1.7.2 - 2026-09-19

Accuracy fix after full live validation of the SPN verbs: samba enforces SPN
uniqueness in the directory (`samldb_spn_uniqueness_check`), so `spn-add --force`
**cannot** create a duplicate — a real collision is refused with a Constraint
violation regardless of `--force` (which only bypasses `samba-tool`'s own
pre-check). Corrected the `spn-add` help text, the verb docstring/comments and
`docs/SPN.md`, which had implied force could create a duplicate. Added a
regression test asserting the uniqueness error surfaces. Live-validated
end-to-end (reads incl. long GUID SPNs, `-S`/`-A`/`-D`/`-Q`/`-X`); 197 tests.

## 1.7.1 - 2026-09-19

SPN fixes found by live validation against the lab:

- **Long SPNs were truncated.** `ldbsearch` folds attribute values longer than
  ~79 chars onto continuation lines; the SPN reads used `parse_ldif_entries`,
  which does not unfold, so GUID-based SPNs (e.g. the DRS
  `E3514235-…/…/ad.edt1.lab`) came back cut off — and `spn-query` for one then
  matched nothing. Switched `spn-list`/`spn-list-all`/`spn-query`/
  `spn-find-duplicates` to `parse_ldif_full`, which unfolds. Regression test added.
- **`spn-add --force` now works.** `samba-tool spn add` has no `--force` option,
  so the previous `-A` path errored. Force now writes `servicePrincipalName`
  directly with `ldbmodify` (bypassing the uniqueness check), which is the real
  `setspn -A` behavior.
- Removed a duplicate `_ldap_escape` the SPN block had introduced (the shared one
  is reused). 196 tests. VERSION → 1.7.1.

## 1.7.0 - 2026-09-19

Service Principal Names — a setspn-compatible control plane, a dedicated SPNs
tab, and SPN visibility on every account object.

SPNs bind a Kerberos service to the account that runs it (the `servicePrincipalName`
attribute on a user or computer). This adds first-class management mirroring
Windows `setspn.exe`, backed by samba's `spn` subcommand plus two directory reads.

- **Helper verbs (group `spn`)** — the setspn map:
  - `spn-list --account` → **setspn -L** (SPNs on one account).
  - `spn-list-all` → every user/computer that carries an SPN (powers the tab and
    the object preview).
  - `spn-add --account --spn [--force]` → **setspn -S** (add, refuses a duplicate)
    / **-A** (`--force true` skips the duplicate check). `samba-tool spn add`.
  - `spn-delete --account --spn` → **setspn -D** (`samba-tool spn delete`; danger).
  - `spn-query --spn` → **setspn -Q** (which account(s) hold an SPN; flags a
    duplicate).
  - `spn-find-duplicates` → **setspn -X** (one SPN on more than one account — the
    Kerberos-breaking case).
  Reads use `ldbsearch` (no credentials, any up DC); add/delete run `samba-tool
  spn` locally as root on the PDC emulator, like the other object writes.
- **Dedicated “SPNs” tab** — a control plane listing every account with SPNs
  (account, type, count, each SPN with a ✕ delete and a per-account “+ SPN”),
  plus toolbar Add SPN / Query SPN / Find duplicates. All schema-driven.
- **SPNs on the object** — the AD Objects preview now shows an **SPNs** section for
  ANY account that carries them (users too, not just the computer Delegation tab),
  with a link through to the SPN tab.
- 11 new unit tests (`TestSpn`); 195 total. VERSION → 1.7.0. See `docs/SPN.md`.

## 1.6.0 - 2026-09-19

OS-exclusive GPOs — a GPO is created Windows- or Linux-exclusive so a Linux
policy setting never applies on a Windows system and vice versa.

The lab serves policy to both Windows clients and Linux clients (samba-gpupdate
+ adsys). The two mechanisms one might reach for to keep a GPO's settings on one
OS do **not** hold: the Windows registry CSE writes *every* `registry.pol` entry
regardless of root key (so Linux-rooted keys are written — just inert — on
Windows; separation there is a consumption convention, not a gate), and WMI
filters fail *open* on Linux (samba-gpupdate fetches `gPCWQLFilter` but never
evaluates it; adsys ignores it; `samba-tool` cannot even create one). So
exclusivity is enforced at the **source** — the wrong-OS setting is never
allowed into the GPO. See `docs/GPO-OS-SCOPE.md`.

- **`gpo-create`** now takes a required **`os` (Windows|Linux)** and records the
  GPO's OS scope (host-side `/var/lib/adlab/gpo-os.json`, root-only, keyed by
  GUID). The schema-driven "New GPO" form gains the selector automatically.
- **`gpo-set-os`** (new) — declare or change the scope of an existing/legacy GPO
  (e.g. `Default Domain Policy`), opting it into enforcement.
- **Enforcement** (declared scope only; untyped legacy GPOs are never blocked):
  `gpo-settings-apply` and `gpo-template-stack` refuse any registry entry whose
  OS crosses the scope; `gpo-pref-set` refuses on a Windows GPO (the samba Unix
  CSE preferences are Linux-only). Settings are classified by key namespace
  (`Software\Policies\{Ubuntu,Canonical,GNOME}` = Linux; else Windows).
- **Certificate Auto-Enrollment** (`Software\Policies\Microsoft\Cryptography\
  AutoEnrollment` / `…\PolicyServers`) is Microsoft-rooted but consumed by
  Windows AND both Linux clients, so it is classed **shared** and allowed in a
  GPO of either scope — the one documented cross-OS setting.
- **UI** — the Group Policy list gains an **OS** column (a Windows/Linux badge,
  blank for untyped legacy GPOs) and a per-GPO **set OS** action; the page banner
  explains the exclusivity. **`gpo-list`/`gpo-show`** now report `os_scope`
  (`gpo-show` also *infers* one from SYSVOL when none is declared).
- 17 new unit tests (`TestGpoOsScope`); 184 total.

## 1.5.0 - 2026-09-18

Linux administrative templates in Group Policy (adsys/Ubuntu ADMX).

Windows ships no "Linux" ADMX; the Linux GPO clients define their own. The GP
editor already read the SYSVOL ADMX **central store** (`PolicyDefinitions/`) and
faceted every setting by OS type, but the store held only the Windows set plus
samba's own `GNOME_Settings.admx`/`samba.admx` — there was no representation of
the real Linux client-policy templates an operator sets (dconf, privilege/sudo,
scripts, apparmor, mounts, proxy, certificate autoenrollment). This adds that.

- **`gpo-linux-seed`** — generates a self-contained, lint-clean, adsys-faithful
  `Ubuntu.admx` (namespace `Canonical.Policies.Ubuntu`, 23 policies across 9
  categories, keys under `Software\Policies\Ubuntu`) and installs it into the
  central store on the PDC emulator. Additive and idempotent. The generator is a
  pure function in the helper (unit-tested lint-clean + self-contained), so the
  lab always has a Linux template set with no network fetch and no cross-file
  category dependency — the upstream `all/Ubuntu.admx` `<using>`s a base file and
  is a 550 KB generated blob, unfit to vendor.
- **`admx-import-apply`** — completes the ADMX import framework (which could
  `stage`/`plan` but never write). It lands a staged batch in the central store:
  **add + update by default**, and retirements (`admx_plan`'s `retire`) **only**
  with `--retire true`. This is load-bearing: `admx_plan` treats a batch as
  authoritative for the *whole* store, so an additive/partial batch (the Linux
  seed, a single vendor ADMX) would otherwise "retire" every unrelated file.
  Apply is idempotent (batch+store fingerprint). To install the full upstream
  adsys tree instead of the generated subset, `admx-import-stage` it and
  `admx-import-apply` it.
- **`gpo-linux-report`** — which GPOs carry Linux-targeted settings: registry.pol
  keys under a Linux ADMX namespace (`Software\Policies\{Ubuntu,Canonical,GNOME}`)
  plus samba Unix/VGP CSE preference artifacts in the GPO's SYSVOL. Read-only.
- **Faceting fix** — `_derive_tags` now tags `ubuntu`/`adsys`/`canonical` ADMX as
  **Linux** (subsystems ubuntu/gnome/debian). Before, an `Ubuntu.admx` hit the
  Windows default and every Linux setting was mis-tagged Windows and hidden from
  the editor's Linux facet. The seeded 23 policies now show as Linux in the
  catalog (verified live: 396 Linux ADMX entries, 23 Ubuntu).
- **UI** — the "ADMX central store" modal now separates **Linux** from **Windows**
  administrative templates, has a one-click **Install Linux (Ubuntu/adsys)
  templates** button (calls `gpo-linux-seed`, then refreshes the catalog cache so
  the editor's Linux facet updates), an OS column on the policy list (Linux rows
  first), and a **GPOs with Linux settings** report.
- Tests: 157 (+9). Verified live against the lab: seed installed `Ubuntu.admx`
  (store 232 -> 233 files), 23 policies parsed with all names resolved, re-seed
  reported "already applied", and the catalog listed the 23 as Linux.

## 1.4.2 - 2026-09-18

RD/Terminal Server licensing helpers (`rds` verb group). AD-side support only.

- Research + live verification confirmed the AD Lab **already has** the complete
  "Terminal Server License Servers" support structure by Samba default: the
  built-in group (SID S-1-5-32-561, CN=Builtin), the per-user-CAL + RDS-profile
  `msTS*` schema, and — stamped onto every user object at creation — the
  delegation ACE granting the group RPWP on the "Terminal Server License Server"
  property set (5805bc62). Nothing needed creating.
- Added three read-mostly `adlab-admin` verbs so the lab can verify/manage it:
  - `rds-status` — the group, its members, the per-user-CAL schema, whether user
    objects carry the CAL-write delegation, and any site license-server SCP.
  - `rds-ensure` — verifies the support structure; remediates only a genuine gap
    (an inherited ACE on the domain head). A no-op on a healthy Samba lab.
  - `rds-add-server --server <computer$>` — join an RD Licensing server's
    computer account to the group (the one operational step, done when a real
    license server is deployed); verifies the delegation first.
- Tests: +6 (TestRds).

## 1.4.1 — 2026-09-18

### Offline-join blobs are validated as structures, not just as base64

`_decode_odj` proved only that the blob was base64 before handing it to an
answer file. That is not enough to catch the failure it exists to catch.

Windows Setup's `offlineServicing` pass logs `Successfully applied settings
override to component Microsoft-Windows-UnattendedJoin` for having **written**
the settings into the image, not for having joined anything. A blob the OS later
rejects produces no error on the machine and no error in AD — the machine simply
boots into a workgroup with a clean install log, while every signal an operator
would check still looks right, because provisioning created the account and set
its password itself. There is no downstream diagnostic, so the blob has to be
checked here or nowhere.

It is now parsed as the NDR type-serialization v1 stream it is (MS-RPCE 2.2.6):
the private header must be `version=1`, `endianness=0x10`, `header_len=8`,
filler `0xCCCCCCCC`, and the declared object-buffer length must fit in the bytes
present. A malformed blob fails at the point of generation, naming what was
wrong with it.

`_decode_odj` had no test coverage at all; it has eight cases now, including the
BOM/NUL/wrapping round trip and both boundaries of the length check.

## 1.4.0 — 2026-09-17

### Member servers (offline domain join)

New `members` verb group and a **Member Servers** tab.

A Windows machine built by an unattended installer cannot join the way the
lab's `clientN` containers do. The containers run `edy-domain-install` with the
administrator password mounted at `/run/adminpass`; an unattended Setup has no
such mount, and the only credential it can use is one written into its answer
file — which is, by construction, readable by whatever fetched it. The online
join (`Microsoft-Windows-UnattendedJoin/Identification`) therefore means a
domain administrator password in cleartext on the provisioning network.

Offline domain join removes the credential. The machine account is created on
the PDC emulator and its provisioning data is packaged into a blob that
authenticates exactly one computer account and is consumed by the join.

- `member-provision` — create/refresh a machine account, return its blob.
  Samba's `net offlinejoin provision` (4.16+; this host runs 4.23) produces
  output byte-compatible with `djoin.exe /provision`, which is what makes it
  consumable by a stock Windows answer file. `savefile=` is used rather than
  `printblob` because `printblob` writes its success banner and the blob to the
  same stream, so a parser cannot separate the credential from the chatter.
- `member-list` / `member-verify` — distinguish **provisioned** from **joined**.
  `operatingSystem` and `dNSHostName` are written by the machine itself at join
  time, so a populated value is evidence the join completed rather than merely
  that an account exists. After an unattended install that "looked fine", this
  is the distinction an operator actually needs.
- `member-deprovision` — delete the account; refuses DCs and `clientN`.

The blob is a credential: it is returned once on stdout, never written to a host
path, and never enters the audit log (only argument names and non-secret values
are logged, and the blob is a result, not an argument).

New `podman_auth_body()` alongside `podman_auth()`. `AUTH_WRAP` appends
`-A "$af"` to its command and then immediately exits, which fits one
`samba-tool` call and nothing else; provisioning has to read and delete the
blob file *inside* the authfile's lifetime, so it needs a wrapper that hands the
body `$af` and lets it choose its own exit status.

## 1.3.1 - 2026-09-17

GPO editor right pane (`.al-edit-list`): filter, selectable columns, and proper
scrolling. A subsystem group can hold hundreds of settings.

- **Filter** — a search box above the table narrows the settings by name,
  registry key/value, CSE, or ADMX file, with a live "N of M settings" count.
- **Selectable columns** — a "Columns…" picker toggles optional columns
  (key / cse, class, type, ADMX, in GPO); the setting name and the action
  button always show. The choice persists while the modal is open.
- **Scrolling** — the pane is now a fixed header + filter over a scroll region
  that scrolls **both axes**: rows scroll vertically under a **sticky column
  header**, and wide content (extra columns) scrolls horizontally instead of
  squishing every column. Short columns stay single-line; the long
  setting/key columns wrap within a cap. The setting detail/editor view scrolls
  the same way.
- UI only. Verified in a mock-bridge harness: 40-setting group scrolls
  vertically (sticky header), filter narrows to 1 of 40, enabling class/type/
  ADMX columns triggers horizontal scroll.

## 1.3.0 - 2026-09-17

Persistent, differentially-refreshed ADMX catalog cache — the GPO editor's left
pane now opens instantly instead of re-parsing the whole central store.

- **The problem**: `gpo-catalog` re-read and re-parsed every `.admx`/`.adml` in
  the central store on every editor open (a `podman exec` per file) — ~4004
  policies, **~38s measured on edt1**.
- **The cache**: `/var/lib/adlab/catalog-cache.json` (0644, world-readable)
  stores each ADMX file's PARSED policies keyed by a `size:mtime` signature.
  Serving from a warm cache is **~0.14s**. OS/subsystem facets and operator tag
  overrides are applied at serve time (not cached), so retagging never needs a
  re-parse.
- **Differential refresh** (`gpo-catalog --refresh true`): stats the central
  store once, re-ingests only ADMX whose file — or its ADML — is newer/changed,
  and **keeps** the rest. Touching one file re-parses one file (~1s), not 4004.
  `--rebuild true` forces a full re-parse.
- **Delete detection**: entries whose backing ADMX no longer exists are purged
  from the cache on refresh.
- **Change events over a channel**: the cache file is rewritten atomically and
  ONLY when something changed, so the mtime bump is a real "refreshed" event.
  The editor subscribes to a Cockpit **fswatch** channel on the cache file, so a
  refresh from any session (or the periodic tick) reloads every open editor's
  tree. The session user can read the file, so the watch needs no elevation.
- **UI**: the editor loads the tree from cache immediately, runs a background
  differential refresh, polls one every 2 minutes while open, and tears down the
  watch + timer when the modal closes. The plugin also warms the cache in the
  background at load so the first editor open is fast too.
- Unit tests: 134 (+5 — the pure refresh planner's reuse/reingest/delete/force
  branches and cache-serving without any podman calls). Verified live on edt1:
  cold build 39.6s → warm serve 0.14s; a one-file change re-ingests in 1.0s; an
  unbacked entry is purged.

## 1.2.2 - 2026-09-17

GPO preferences modal: sort the available policy by OS.

- The **GPO preferences (CSEs)** modal (`modal=gpo-prefs`) gained an **OS
  selector** (All OSes / Windows / Linux) and **subsystem chips**
  (debian/redhat/ubuntu/…) that filter which CSE preference types are offered,
  with a "N of M preference types shown" count. This is the same override-aware
  faceting the full editor uses: the CSE list and its OS/subsystem tags come
  from `gpo-catalog` (which applies operator tag overrides), not a hardcoded
  list. Selecting Windows correctly shows none — the samba CSE preferences are
  all Linux — so the operator immediately sees the platform scope instead of
  scanning a flat list.
- `adlab-admin gpo-catalog` gained an optional **`--source cse|admx`** filter.
  `cse` SKIPS the ADMX parse entirely, which on a host with the full central
  store loaded is thousands of policies / tens of seconds (~38s measured on
  edt1). The prefs modal only needs the ten CSEs, so it calls
  `gpo-catalog --source cse` and opens fast; the full editor still loads the
  whole catalog as before. Backward compatible (the arg is optional).
- If `gpo-catalog` is unavailable the modal falls back to the flat CSE list
  (all types, no OS filter), so it never becomes unusable.

## 1.2.1 - 2026-09-17

AD Objects console: GPOs in the tree, links viewable (UI only — no helper
contract change; the version bump is a plugin build marker).

- The "Users & Computers" tab is renamed **AD Objects** (it manages every
  directory object, not just users and computers).
- A synthetic **Group Policy Objects** folder now appears in the tree (the
  GPMC "Group Policy Objects" container). Selecting it lists every GPO
  (name / version / GUID) in the middle pane with a per-row actions menu
  (edit settings, compose, details, preferences, link); selecting a GPO shows
  its metadata and, crucially, its **Links** — the containers it is linked to,
  each clickable to jump to that container in the tree.
- **GPO links are viewable from both directions.** An OU/domain object's
  preview gains a **Linked GPOs** section parsed from its `gPLink`: each linked
  GPO is shown by display name (resolved via `gpo-list`), flagged `enforced` /
  `disabled` per its link options, and clickable to jump to that GPO in the
  Group Policy Objects folder.
- No new verbs: the console reuses `object-tree` / `object-get` / `gpo-list` /
  `gpo-show` (whose `links` come from `samba-tool gpo listcontainers`).
  Verified live in a mock-bridge browser harness (tab rename, GPO folder + list,
  per-GPO links, OU-side linked GPOs with enforced badge, no console errors).

## 1.2.0 - 2026-09-17

Multi-domain (multi-forest) support. The lab can now run any number of
INDEPENDENT Samba forests, each isolated on its own podman network, alongside
the primary. Podman is a hard prerequisite (it always was — this makes the
per-forest network model explicit).

- **Domain lifecycle verbs** in `adlab-admin` (new `domains` verb group):
  - `domain-list` — every forest, primary first, with its DCs and states.
  - `domain-add --realm R --domain_nb NB [--slug s]` — create a NEW forest: its
    own network `adlab-<slug>` on `10.44.N.0/24` (first free N) and a
    provisioned first DC. Rolls the network back if provisioning fails. Refuses
    the primary realm and a duplicate.
  - `domain-remove --realm R [--backup true]` — destroy a whole forest: remove
    every DC container and the network, optionally taking an offline AD backup
    first. Refuses the primary domain.
  - `domain-backup --realm R` — offline `samba-tool domain backup` of any
    domain (including primary) to a host tarball under `/var/lib/adlab/backups`.
  - `dc-decommission --dc NAME` — demote + remove any DC in any forest; refuses
    the primary `dc1` and a forest's last DC (use `domain-remove` for that).
- **Every existing verb is now domain-aware** via a global `--domain <realm>`
  selector, resolved once per invocation into a module `CUR` context. The six
  shared helpers (`dc_name`/`dc_ip`/`all_dcs`/`domain_dn`/`first_up_dc` + `LAB`)
  default to `CUR`, so ~40 verbs act on the selected forest without signature
  changes. `dc-promote` deploys additional DCs into the selected forest.
  Additional-domain containers carry `adlab.*` labels so forests are
  rediscovered from live podman state; the primary is told apart by their
  absence. Clients remain primary-only.
- **AD Lab plugin**: a new **Domains** tab (add / back up / remove forests,
  see each forest's DCs) and a header **forest selector** that scopes every
  non-global verb onto the chosen domain. The DCs tab shows the forest in view
  and gained a per-DC **Decommission** action. `domain-remove` and
  `dc-decommission` require type-to-confirm.
- **`20-up.sh`** gained an optional `EXTRA_DOMAINS` declaration in `lab.env`:
  each entry brings up an additional forest byte-for-byte identical to what
  `domain-add` creates (same names, network, subnet allocation and labels),
  idempotently. Empty by default, so the single-domain lab is unchanged.
- The DC image (`Containerfile.dc`) now installs `tdb-tools`: `samba-tool
  domain backup offline` shells out to `tdbbackup`, so without it every
  `domain-backup` (and `domain-remove --backup`) aborted. Already-running DCs
  keep their old image until recreated (persistent state makes a `20-up.sh`
  recreate non-destructive), so back up the PRIMARY forest only after its DCs
  have been recreated on the rebuilt image; new/added forests get it for free.
- Unit tests: 127 total (+9 for the domain verbs, guards, and a regression
  test pinning `domain-list`'s discovery to `podman ps`'s `.Labels` field
  (`.Config.Labels` is inspect-only and silently hid every additional forest).

## 1.0.1 - 2026-09-07

Install classification is now decided by LAYOUT, not by a development-root path
prefix, and this plugin was deployed to its real install path on edt1.

- `install.sh` decides dev vs deployed by asking whether its own directory is
  what a sibling `payload` symlink resolves to. The old test compared `$SRC`
  against a hardcoded development root and got a checkout sitting ANYWHERE ELSE
  wrong: such a checkout classified itself `deployed`, so it skipped the
  group-writable warning, wrote INSTALL_KIND=deployed for a host that was not
  self-sustaining, and dropped "the checkout is not touched" from
  `--uninstall`. Reproduced before the change and confirmed fixed after.
- Because that literal is gone, pre-flight check 9 now scans `install.sh`
  itself. The carve-out that exempted it is removed. Both of the check's own
  patterns are split so the scanner cannot match itself; the string it searches
  for is unchanged, so nothing is weakened.
- `owned_by_us` recognises a dev link by `$SRC` rather than by "anywhere
  under the development root", which is tighter: it no longer adopts a link
  belonging to a different checkout of the same project.
- The uninstall notice and the dev warning ask the LINK TARGET's layout, so
  they stay correct when the deployed installer tears down links a dev install
  made.
- Added a VERSION file, and deploy.sh now REFUSES without one instead of
  silently defaulting to 1.0.0 - a fixed fallback names every payload directory
  the same thing and makes rollback impossible.
- Deployed to /opt/cockpit-adlab. The two files that reached into the
  development tree - /usr/share/cockpit/adlab/manifest.json and
  /usr/local/sbin/adlab-admin - no longer exist in that form.
- Fixed: tests/test_adlab_admin.py had its `unittest.main()` block ABOVE
  TestConfigLayer, so unittest exited before defining it and seven config-layer
  tests silently never ran (100 collected, not 107). The block is now last, with
  a comment saying why it must stay there.
- Added `TestSuiteCompleteness`, which compares the number of `def test_` in the
  file against what the loader actually collects and fails when they differ.
  A comment is not a control; this is. Proved by re-introducing the defect.
  The suite is 108 tests.
A recursive grep of the deployed tree for the development root or the retired
checkout path now returns nothing at all.
