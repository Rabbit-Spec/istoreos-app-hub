# LinkEase Apps integration

Application registry paths and package ownership are governed solely by
[Application registration](linkease-app-registration.md).

Routed applications use one LuCI launch contract and one runtime entry. An
application does not depend on LinkEaseFull and does not implement uhttpd,
worker, authentication, or fallback decisions in its own controller.

## Product and package boundaries

The source tree groups the shared Apps capability with the LinkEaseFull
business family, but keeps every reusable capability as an independent IPK:

```text
apps/linkeasefull/
  linkeasefull/                 # full desktop runtime
  linkease-app-entry/           # entry arbiter and fallback gateway IPK
  luci-lib-linkeaseauth/        # shared auth and launch integration IPK
  luci-app-linkeasefull/
  luci-app-linkeasefull-embed/
  app-meta-linkeasefull/
```

Directory ownership does not imply a package dependency. The dependency flow
is one-way: `linkeasefull` depends on `linkease-app-entry`, and
`linkease-app-entry` depends on `luci-lib-linkeaseauth`. Neither shared package
depends on `linkeasefull`, so a standalone app can install and run the fallback
gateway without installing the full desktop.

The entry package also has its own small
`linkease-app-entry-runtime-<version>-<target>.tar.gz` artifact. It must not
reuse the LinkEaseFull runtime archive: standalone apps should not download the
full desktop payload, and entry releases must be independently buildable and
upgradable. The source remains in `linkease-desktop`; its release and verify
scripts produce exactly the two worker binaries consumed by this package.

`app-meta-linkeasefull` is the desktop and storage core product. It includes
the embedded OpenWrt desktop component, but deliberately does not pull in
Docker Manager, KaiPlus, Kai, BaiduDrive, KSpeeder, or other business apps.
`app-meta-istorex` is the complete iStoreNAS product bundle and is the layer
that aggregates `app-meta-linkeasefull` with those app meta packages. New apps
must not be added to the LinkEaseFull core merely to make them part of the
iStoreNAS bundle.

## Package contract

An application runtime package:

1. depends on `linkease-app-entry`;
2. installs its manifest at an application-owned stable path;
3. creates a symlink in `/usr/share/linkease/apps.d`;
4. removes a symlink in `prerm` only when `readlink` still points to its own
   manifest;
5. maintains a compatibility symlink to the same manifest in
   `/usr/share/linkeasefull/desktop-apps.d` during migration, without writing a
   second registration directory.

The OpenWrt LuCI embed is an intentional exception: its manifest declares
`desktop.mode=builtin` and names the LinkEaseFull-only `LuciContainer`
component. It remains owned by `luci-app-linkeasefull-embed`, depends on
`linkeasefull`, and registers in the same `/usr/share/linkease/apps.d` directory. The
fallback gateway must ignore builtin manifests rather than pretending they are
standalone `/apps` applications.

Its LuCI package directly depends on both `luci-lib-linkeaseauth` and
`linkease-app-entry`. The former provides the Lua launch/auth interface; the
latter provides the selectable gateway worker used when `/apps` proxying is
available. Do not rely only on the runtime package to pull these dependencies
transitively: the LuCI package directly exposes this capability and must retain
a complete dependency closure if runtime packaging changes. App metadata may
depend on the LuCI package rather than repeating both shared dependencies.

### Dependency ownership for new applications

Package dependencies are part of the shared launch interface, not an optional
packaging detail. Use this ownership model:

| Package role | Required dependency | Reason |
| --- | --- | --- |
| application runtime that owns the manifest | `+linkease-app-entry` | installs the small gateway/supervisor needed for `/apps` routing |
| LuCI package that exposes an open button or compatibility route | `+luci-lib-linkeaseauth +linkease-app-entry` | directly consumes the Lua resolver/auth interface and the entry runtime |
| app-meta package | runtime package and LuCI package | receives shared dependencies transitively through the packages whose capabilities it exposes |
| LinkEaseFull-only builtin | `+linkeasefull` | has no independent application entry and is intentionally desktop-only |

The explicit LuCI dependency on `linkease-app-entry` is intentional even when
the application runtime already depends on it. The LuCI package directly owns
the launch button. If the runtime package is later split, replaced, or changes
its dependency list, installing the LuCI package must still produce a working
launch flow. OpenWrt/opkg deduplicates the repeated dependency, so this adds no
second copy of the runtime.

Current applications follow the same interface while retaining different
implementations:

| Application ID | Runtime package | LuCI package | Notes |
| --- | --- | --- | --- |
| `kai` | `kai` | `luci-app-kaiplus` classic tab | optional classic runtime; `kai` also directly uses `luci-lib-linkeaseauth` for its LuCI authentication middleware; standalone `luci-app-kai` is retired |
| `dockermanager` | `dockermanager` | `luci-app-dockermanager` | Unix-only; no application TCP listener or fallback |
| `fastnet` | `fastnet` | `luci-app-fastnet` | browser-direct target still uses shared launch/auth resolution |
| `kspeeder` | `istoreenhance` | `luci-app-istoreenhance` | package names are historical; manifest application ID remains `kspeeder` |
| `agentflow` | `agentflow` | `luci-app-agentflow` | shared-only app-base service; loopback TCP |
| `baidudrive` | `baidudrive` | `luci-app-baidudrive` | private Web TCP; SDK/P2P transport unchanged |
| `kaiplus` | `kaiplus` | `luci-app-kaiplus` | Reasonix Unix-only service; independent from classic KAI |

For example, a new application's packages normally contain:

```makefile
# Runtime package
define Package/example
  DEPENDS:=+linkease-app-entry
endef

# LuCI package
LUCI_DEPENDS:=+example +luci-lib-linkeaseauth +linkease-app-entry

# Software-center metadata
META_DEPENDS:=+example +luci-app-example
```

Avoid these dependency mistakes:

- depending only on `luci-lib-linkeaseauth`: the Lua route exists, but no small
  entry worker is guaranteed to serve the uhttpd `/apps` mapping;
- relying only on `runtime -> linkease-app-entry`: this makes the LuCI launch
  capability depend on an unrelated future runtime packaging decision;
- adding `linkeasefull` to make routing work: independent applications must
  remain installable without the full desktop;
- repeating shared dependencies in app-meta: app-meta should aggregate product
  packages, not become a second owner of runtime capability;
- implementing uhttpd/worker checks in each controller: delegate through
  `luci.model.linkease.apps_compat` and the shared resolver instead.

Any Makefile dependency change must increment that package's `PKG_RELEASE`.
It does not require a runtime binary version change.

App metadata may use either of two product entry patterns:

- direct-open applications without a management page may launch the shared
  resolver immediately;
- management-first applications such as KAI, FastNet, Docker Manager,
  BaiduDrive, KSpeeder, and AgentFlow enter their own LuCI
  configuration/status page, whose explicit open button launches the shared
  resolver. This preserves access to enable, port, token, and diagnostics
controls instead of unexpectedly leaving the software center for the app UI.
For management-first applications, `META_LUCI_ENTRY` and every app-meta
`entry.sh` `href` must use the same LuCI management URL.

KSpeeder keeps this management-first entry, and its explicit **Open** button
uses the same shared Auth Bridge as the other applications. It does not define
an application-specific `istoreenhance/open` route.

Applications using the shared Auth Bridge use this application-open action:

```text
/cgi-bin/luci/admin/services/linkease_apps/open?id=<app-id>
```

The shared status endpoint is:

```text
/cgi-bin/luci/admin/services/linkease_apps/status?id=<app-id>
```

`open` is a public, read-only intent-capture endpoint so LuCI cannot discard
its `id` query before authentication. `status` remains protected by LuCI.
Authentication is split into two routes:

```text
/cgi-bin/luci/admin/services/linkease_auth/auth?return=<apps-url>
/cgi-bin/luci/admin/services/linkease_auth/auth_finish/<base64url-state>
```

Auth Begin is public and only validates and encodes an `/apps` return target.
Auth Finish is protected by LuCI and performs the session handoff. Putting the
validated return intent in the path lets LuCI preserve it through its login
redirect, supports independent browser tabs, and avoids relying on one shared
pending-return cookie. The cookie flow remains as a compatibility fallback for
old callers. The state is routing data, not a credential, and Finish validates
it again before redirecting.

Existing application-specific routes may delegate through
`luci.model.linkease.apps_compat` while old UI clients are supported.

## Manifest contract

IDs are lower-case letters, digits, `_`, or `-`, begin with a letter or digit,
and are at most 64 characters. The manifest supplies the standalone `/apps`
path and backend transport data. No central controller switch is required.

New managed applications can use a Unix-only backend. Docker Manager does so:

```json
{
  "schemaVersion": 1,
  "id": "dockermanager",
  "standalone": { "basePath": "/apps/dockermanager/" },
  "backend": {
    "type": "http",
    "transport": "unix",
    "values": {
      "socketPath": {
        "default": "/var/run/dockermanager.sock",
        "keys": { "uci": "dockermanager.@dockermanager[0].socket_path" }
      }
    }
  }
}
```

Docker Manager's OpenWrt init always selects `unix`; old `listen_mode`,
`external_port_enabled`, `port`, and `bind_addr` settings have no effect and
are removed during package upgrade. LuCI exposes no TCP settings. Its Open
button uses `linkease_apps/open?id=dockermanager`; it never constructs a URL.

Legacy TCP applications may use `portFromUci` and `defaultPort`. If their
direct listener serves a different path from the `/apps` route, they declare
`standalone.externalOpen.path` (preferred) or the legacy backend
`externalBasePath` (for example `/`). The standalone declaration wins when
both exist. External URLs always reuse the current request host and never
accept a host from a manifest.

Browser-direct `iframe` applications, such as FastNet, use a generic
`desktop.target` with a UCI-backed port. `/apps/<id>/` authenticates through the
shared entry and then redirects to that same-device port; if the shared entry
is unavailable, the Apps LuCI Entry resolves the same target as the external
fallback. LinkEaseFull and the gateway implement the same redirect-only
behavior and never proxy the measurement traffic.

## Managed application profile

The qualified profile exposes only the shared Apps origin to browsers. A Unix
socket is preferred when the pinned runtime supports it. A loopback-only TCP
listener is a valid internal adapter; its port is not an external fallback.

| Application | Qualified internal transport | Retained business contract |
| --- | --- | --- |
| Docker Manager | `/var/run/dockermanager.sock` | backend-owned OpenWrt auth, targets/Compose/LinkSpace |
| KaiPlus | `/var/run/kaiplus.sock` | backend-owned OpenWrt auth, backup directory, changeguard and sessions |
| AgentFlow | `127.0.0.1:<configured internal port>` | own login, project/task orchestration and independently installed coding-agent providers |
| BaiduDrive | `127.0.0.1:<configured internal Web port>` | Baidu NAS SDK/P2P listeners and credentials remain unchanged |
| Codex, OpenCode, Kimi, Claude Code | loopback ttyd, each under its unprivileged user | gateway authentication and WebSocket terminal traffic |

Qualification used the source commit of the pinned KaiPlus 1.0.25 runtime,
`f6913b1fb322b8b6f8e3d9795580510cb703e30d`: it already supports `--listen-mode unix`
and `--socket-path`, including the socket's lifecycle. AgentFlow and BaiduDrive
currently expose TCP startup contracts, so their OpenWrt profiles force loopback
instead of adding an unverified Unix argument. No new runtime binary is needed
for those listener selections. Target-device execution still requires validation.

Private TCP manifests use existing typed config values:

```json
{
  "backend": {
    "type": "http",
    "transport": "tcp",
    "host": "127.0.0.1",
    "values": {
      "port": { "default": 9000, "keys": { "uci": "agentflow.@agentflow[0].port" } },
      "externalPortEnabled": { "default": false }
    }
  }
}
```

The false external-port policy has no UCI override. The resolver honors it
before iframe target resolution as well as for ordinary modules. It therefore
cannot advertise a private ttyd port when the gateway is absent. An iframe with
`proxyMode=app-base` remains an authenticated same-origin frame, not a redirect
to its backend port. `standalone.externalOpen` still controls opening an
independent browser page at the shared route; it does not enable a TCP listener.

All ordinary Open buttons use `linkease_apps/open?id=<id>`. Existing
application-specific open routes may delegate for compatibility. Native
management forms omit public-port controls; internal port values remain in
configuration for administrators and collision handling. Upgrade hooks reconcile
already-running old public instances, leave stopped applications stopped, and
propagate restart failure. Data, credentials and agent installations are retained.
The native package and LuCI dependencies require `luci-lib-linkeaseauth >=1.2.1-r5`
to prevent old iframe fallback behavior in mixed installations.

FastNet and KSpeeder/istoreenhance retain their browser-direct contracts and
ports. They are explicitly excluded from this conversion. Classic KAI remains
on its separately defined legacy gateway contract; LuCI-only builtin entries do
not acquire a new backend listener.

## Runtime and security behavior

The decision order is fixed:

1. use `/apps/<id>/` when uhttpd proxy support, its mapping, and the active
   entry worker are available;
2. otherwise use `http://<request-host>:<shared-port>/apps/<id>/` when the
   running supervisor reports a LAN-capable listener (normally port 19290);
3. otherwise use an application's explicitly supported external listener;
4. otherwise report the registered application as unavailable.

Both shared entry paths retain `mode=apps`. `transport=proxy` or `transport=lan`
explains the chosen route. The running state `listen` is authoritative, not a
pending UCI value. Old workers without that field cannot advertise LAN access.
Default-protected and passthrough authentication retain their existing owners.
Docker Manager has no external listener and never falls back to port 8192.

The package default is `0.0.0.0:19290`, accessible under the device's LAN firewall
policy; installation adds no WAN firewall allowance. Upgrades migrate only the
old shipped `127.0.0.1:19290` default; custom loopback binds remain private.
Ordinary uhttpd needs no proxy patch. The defaults script installs the `/apps`
mapping only when proxy support is present.

Direct entry workers resolve the LuCI login port from committed uhttpd
`listen_http`/`listen_https` settings, preserving the browser hostname. An
optional `linkease_app_entry.main.luci_origin` overrides it for an explicit
public deployment origin. Relative LuCI links from passthrough apps are
navigation redirects, with an absolute Apps return URL; the entry does not
proxy LuCI or submit passwords. A same-host login bridge retains `/apps` cookies
across ports. Different hostnames need an explicit authentication integration.
The direct entry currently serves HTTP; HTTPS LuCI can be used for top-level
login navigation, but that does not make the application listener HTTPS.
Remote tunnels must explicitly expose the shared entry; a LuCI-only tunnel
cannot reach an unpublished LAN port.

For an outer reverse proxy that already routes `/apps/` to the shared entry
and other requests to LuCI, an administrator can set
`linkease_app_entry.main.proxy_origin` to its public origin (for example
`https://router_name.example.com`). The resolver uses the same-origin Apps
path only for that exact authority; other hosts retain normal LAN resolution.
The auth bridge uses the configured scheme when stock uhttpd omits forwarded
protocol headers from CGI. Underscores in deployed device domain names are
accepted. This setting declares an existing proxy; it does not install a
proxy, expose a port, or reconfigure a remote tunnel.

The December 2026 DDNSTO device repair used a private Nginx compatibility
listener on `127.0.0.1:19291`, forwarding `/apps/` to `127.0.0.1:19290` and the
remaining paths to LuCI on port 80. The existing DDNSTO domain's backend was
changed to that listener. Its configuration preserves Host, cookies, streamed
responses and WebSocket upgrades. That listener was manually deployed for the
device and is not installed by the shared Lua package. Publishing the Lua
changes alone does not provision this compatibility listener on other devices.

`open` and `status` are read-only. A GET never changes UCI, enables a port,
starts an application, or switches a worker. Browser launch passes through the
existing Auth Bridge. API requests without an application session receive 401,
invalid IDs receive 400, unknown IDs receive 404, and registered unavailable
applications receive 503.

An authenticated browser request for `/apps/` (`Accept: text/html`) receives a
small application launcher. Explicit JSON clients continue to receive the
manifest index (`Accept: application/json`), so the existing API contract is
unchanged.

`linkease-app-entry supervisor` owns the stable listener and passes its file
descriptor to exactly one worker. It does not proxy HTTP, so the fallback adds
no extra HTTP hop. When LinkEaseFull is unavailable, it starts the same binary
as `linkease-app-entry gateway`. There is one installed executable but two
separate process roles, preserving lifecycle and failure isolation while
sharing one Go runtime on disk.

## Verification

The router acceptance base URL is intentionally non-default:

```sh
cd /config/playwright-runner
BASE_URL=http://192.168.30.7:10000 npm run linkease-apps:preflight
BASE_URL=http://192.168.30.7:10000 npm run linkease-apps:gate
EXPECTED_WORKER=gateway BASE_URL=http://192.168.30.7:10000 npm run linkease-apps:worker-smoke
EXPECTED_WORKER=linkeasefull BASE_URL=http://192.168.30.7:10000 npm run linkease-apps:worker-smoke
```

Reports must not contain authentication material. Production-like final state
for gateway-only testing is `linkeasefull.enabled=0`, force marker present,
`active=gateway`, and no `linkease-full` process.

The application-specific no-proxy matrix and the KAI incident regression are
documented in [the routing test runbook](../operations/linkease-app-routing-test.md).
