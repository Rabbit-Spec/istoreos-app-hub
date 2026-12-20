# LinkEase Full 3.1.0 — 2026-12-20

Full runtime version increment from 3.0.34 to 3.1.0.

- Desktop: `bcb5a0489954acf5bb8fb05bf2f6fdc43d46b638` (linkeasefull).
- apptunnel: `0f5daa6153d8efe8a0822653ef224486561ea8a0` (design3).
- SDKs remain sdkbase `83a61d1ae80d`, sdktransport `586db5a6500b`,
  sdkcomponentsfull `0f5996728d4a` and relaywire `a73bc9ac7df7`.

Packages: linkeasefull 3.1.0-r1, app-meta-linkeasefull 3.1.0-r13.
Apps entry remains 3.0.26-r1; core Web remains 0.1.43-r1 (NAS UI 0.3.3).
The independent standard runtime remains 1.7.7-r3. Its package tests follow the
new Full version/hashes; no standard runtime or metadata update is included.

[GitHub Release](https://github.com/istoreos/istoreos-app-hub/releases/tag/linkeasefull-runtime-v3.1.0)

Both amd64 and arm64 bundles pass checksum/manifest/ELF/tool verification. The
amd64 smoke passes OpenWrt authentication, storage selection, backup API and
byte-for-byte checks of 471 Desktop/NAS resources against published Web 0.1.43.
All 44 affected package contracts pass.

| Target | SHA-256 |
|---|---|
| linux-arm64 | 8c4a4e785e743d15946b1450cbc9fcfcbede652297367e9ccaa3452d7a53beda |
| linux-amd64 | f3e057d2f5fb50f7fe59e494f458809133eaf21115eac5fdaf37d55ab41f9ba2 |
