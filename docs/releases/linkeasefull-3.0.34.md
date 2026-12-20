# LinkEase Full 3.0.34 — 2026-12-20

Source: Desktop `febaad2449468728a8cf5f5cc36fe8c5bb0dcf78` (linkeasefull),
apptunnel `0f5daa6153d8efe8a0822653ef224486561ea8a0` (design3).
The effective SDK pins are sdkbase `83a61d1ae80d`, sdktransport `586db5a6500b`
and sdkcomponentsfull `0f5996728d4a`; relaywire follows `a73bc9ac7df7`.
All official source checkouts are clean.

| Package | Version |
|---|---|
| linkeasefull | 3.0.34-r1 |
| linkease-app-entry | 3.0.26-r1 |
| linkeasefull-web | 0.1.43-r1 (NAS UI 0.3.3) |
| app-meta-linkeasefull | 3.0.34-r12 |
| app-meta-linkease | 3.0.0-r5 |

The independent standard runtime remains 1.7.7-r3. Its binary assets are
unchanged; the standard app directory receives the shared Full compatibility
contract update and metadata notification bump.

Releases:

- https://github.com/istoreos/istoreos-app-hub/releases/tag/linkeasefull-runtime-v3.0.34
- https://github.com/istoreos/istoreos-app-hub/releases/tag/linkease-app-entry-runtime-v3.0.26
- https://github.com/istoreos/istoreos-app-hub/releases/tag/linkeasefull-web-v0.1.43

Both runtime architectures pass checksum/layout/ELF verification. The amd64
smoke passes OpenWrt authentication, first storage selection, backup API and
byte-for-byte verification of 471 Desktop/NAS resources. Both entry archives
and the five-file Web package pass their verifiers. GitHub SHA-256 digests
match all 13 local assets.

Desktop frontend: 886 tests pass; NAS UI: 42 tests pass; SharedHost and
Desktop backend integration suites pass. The affected standard/Full package
contracts pass (11 and 33 tests). The wider Full suite retains a pre-existing
AgentFlow managed-app restart-error propagation failure. The historical global
version-ledger test still expects removed kai_session and obsolete unrelated
package versions; it is not a current release gate.

## Runtime SHA-256

| Target | SHA-256 |
|---|---|
| linux-amd64 | b2241eb4c4f941d835a20599df1640c6f08684a6ad6d278e930c9b2bd5b7c4fb |
| linux-arm64 | 7b0db4bc3ed3bf2723f5ac108a6056322315ff01d9eb9ea04aacd30cee862a00 |
