from pathlib import Path
import json
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]


class LinkEasePackageContractTest(unittest.TestCase):
    def read_app(self, app, relative):
        return (REPO / "apps" / app / relative).read_text(encoding="utf-8")

    def makefile_installed_files(self, relative):
        paths = set()
        for line in (REPO / relative).read_text(encoding="utf-8").splitlines():
            if "$(INSTALL_BIN)" not in line and "$(INSTALL_CONF)" not in line:
                continue
            matches = re.findall(r"\$\(1\)(/\S+)", line)
            if matches:
                paths.add(matches[-1])
        return paths

    def luci_installed_files(self, relative):
        root = REPO / relative
        paths = set()
        for subdir, prefix in (
            ("htdocs", "/www/"),
            ("luasrc", "/usr/lib/lua/luci/"),
        ):
            base = root / subdir
            if not base.exists():
                continue
            for file in base.rglob("*"):
                if file.is_file():
                    paths.add(prefix + file.relative_to(base).as_posix())
        return paths

    def procd_instance_block(self, text, name=None):
        if name is None:
            pattern = re.compile(
                r"^[ \t]*procd_open_instance\b.*?^[ \t]*procd_close_instance\b",
                re.DOTALL | re.MULTILINE,
            )
        else:
            escaped = re.escape(name)
            pattern = re.compile(
                r"^[ \t]*procd_open_instance\s+(?:['\"]%s['\"]|%s)(?=\s|$|#).*?^[ \t]*procd_close_instance\b"
                % (escaped, escaped),
                re.DOTALL | re.MULTILINE,
            )
        match = pattern.search(text)
        self.assertIsNotNone(match, "missing procd instance block")
        return match.group(0)

    def test_source_date_packages_do_not_override_pkg_version(self):
        compatibility_comment = (
            "# use PKG_SOURCE_DATE instead of PKG_VERSION for compitable"
        )
        for app, relative in (
            ("linkease-common-bin", "linkease-common-bin/Makefile"),
            ("linkease", "linkease/Makefile"),
            ("linkeasefull", "linkeasefull/Makefile"),
        ):
            with self.subTest(package=app):
                makefile = self.read_app(app, relative)
                self.assertIn(compatibility_comment, makefile)
                self.assertNotRegex(makefile, r"(?m)^PKG_VERSION\s*:=")

    def test_versioned_extra_dependencies_are_apk_compatible(self):
        for app, relative in (
            ("linkease", "linkease/Makefile"),
            ("linkease", "linkease-runtime-transition/Makefile"),
            ("linkease", "luci-app-linkease/Makefile"),
            ("linkeasefull", "linkeasefull/Makefile"),
        ):
            with self.subTest(package=relative):
                makefile = self.read_app(app, relative)
                self.assertNotRegex(
                    makefile,
                    r"(?m)^(?:LUCI_)?EXTRA_DEPENDS.*\([<>]=?\s+",
                    "OpenWrt APK parsing requires the operator and version "
                    "to be one word, for example (>=1.7.6~0)",
                )
                self.assertNotRegex(
                    makefile,
                    r"(?m)^(?:LUCI_)?EXTRA_DEPENDS.*[~]\)",
                    "OpenWrt APK parsing rejects an incomplete version that "
                    "ends with a bare tilde, for example (>=1.7.6~)",
                )

    def test_standard_linkease_uses_legacy_runtime_only(self):
        makefile = self.read_app("linkease", "linkease/Makefile")
        transition = self.read_app(
            "linkease", "linkease-runtime-transition/Makefile"
        )
        common_makefile = self.read_app("linkease-common-bin", "linkease-common-bin/Makefile")
        init = self.read_app("linkease", "linkease/files/linkease.init")
        config = self.read_app("linkease", "linkease/files/linkease.config")
        helper = self.read_app(
            "linkease-common-bin", "linkease-common-bin/files/linkease-config.sh"
        )
        status = self.read_app(
            "linkease", "luci-app-linkease/luasrc/view/linkease_status.htm"
        )
        controller = self.read_app(
            "linkease", "luci-app-linkease/luasrc/controller/linkease.lua"
        )
        meta = self.read_app("linkease", "app-meta-linkease/Makefile")

        self.assertIn("PKG_NAME:=linkease", makefile)
        self.assertIn("PKG_ARCH_LINKEASE:=$(ARCH)", makefile)
        self.assertIn("ARCH_HEXCODE=8664", makefile)
        self.assertIn("ARCH_HEXCODE=aa64", makefile)
        self.assertIn("ARCH_HEXCODE=aa32", makefile)
        self.assertIn("ARCH_HEXCODE=1b0c", makefile)
        self.assertIn("PKG_SOURCE_VERSION:=$(ARCH_HEXCODE)", makefile)
        self.assertIn("PKG_SOURCE:=linkease-bin-$(PKG_SOURCE_DATE)-linux-$(PKG_ARCH_LINKEASE).tar.gz", makefile)
        self.assertIn("PKG_SOURCE_URL:=https://github.com/istoreos/istoreos-app-hub/releases/download/linkease-runtime-v$(PKG_SOURCE_DATE)/", makefile)
        self.assertIn("PKG_BUILD_DIR:=$(BUILD_DIR)/linkease-bin-$(PKG_SOURCE_DATE)-linux-$(PKG_ARCH_LINKEASE)", makefile)
        self.assertIn("0f56ffca8039c268929c6f1a1032f023cb38bc9b47873b9e9f8304f90edaa7ae", makefile)
        self.assertIn("2043801361c425e180e78eec4287444ef29cb7154e5f2664b69d87287786cbd2", makefile)
        self.assertIn("a2eebc616210e0fcb2011bd91185d484dc91c707b8e49a024df0fcb147904e8b", makefile)
        self.assertNotIn("PKG_VERSION:=1.7.5", makefile)
        self.assertIn("PKG_SOURCE_DATE:=1.7.7", makefile)
        self.assertIn("PKG_RELEASE:=3", makefile)
        self.assertIn("DEPENDS:=@(arm||x86_64||aarch64) +linkease-common-bin", makefile)
        self.assertIn("EXTRA_DEPENDS:=linkease-common-bin (>=1.7.6~0)", makefile)
        self.assertIn("PKGARCH:=all", makefile)
        self.assertNotIn("dl.istoreos.com/binary/LinkEase/LinuxStorage", makefile)
        self.assertNotIn("+linkmount", makefile)
        self.assertIn("$(INSTALL_BIN) $(PKG_BUILD_DIR)/linkease $(1)/usr/sbin/linkease", makefile)
        self.assertNotIn("$(1)/usr/sbin/heif-converter", makefile)
        self.assertNotIn("$(1)/usr/sbin/linkease-media", makefile)
        self.assertIn("PKG_NAME:=linkease-common-bin", common_makefile)
        self.assertIn("PKG_ARCH_LINKEASE:=$(ARCH)", common_makefile)
        self.assertIn("PKG_SOURCE_VERSION:=$(ARCH_HEXCODE)", common_makefile)
        self.assertIn("PKG_SOURCE:=linkease-common-bin-$(PKG_SOURCE_DATE)-linux-$(PKG_ARCH_LINKEASE).tar.gz", common_makefile)
        self.assertIn("PKG_SOURCE_URL:=https://github.com/istoreos/istoreos-app-hub/releases/download/linkease-runtime-v$(PKG_SOURCE_DATE)/", common_makefile)
        self.assertIn("PKG_BUILD_DIR:=$(BUILD_DIR)/linkease-common-bin-$(PKG_SOURCE_DATE)-linux-$(PKG_ARCH_LINKEASE)", common_makefile)
        self.assertIn("608806ab0b2983c3abb9c55783673d74533fd56783327354faa246192909a78c", common_makefile)
        self.assertIn("90cc7b43ca881dd6938892b1bb95f8ea55f2b221a44693cdf5875075c0e540c5", common_makefile)
        self.assertIn("58ef68817e34365f749b8e0a684baaffdab80fc8e7ae7293a052a0f0c0715903", common_makefile)
        self.assertNotIn("PKG_VERSION:=1.7.5", common_makefile)
        self.assertIn("PKG_SOURCE_DATE:=1.7.6", common_makefile)
        self.assertIn("PKG_RELEASE:=1", common_makefile)
        self.assertIn("Replaces: linkease (<< 1.7.6~)", common_makefile)
        self.assertNotIn("Conflicts: linkease", common_makefile)
        self.assertIn("PKGARCH:=all", common_makefile)
        self.assertNotIn("linkease-binary-$(PKG_SOURCE_DATE).tar.gz", common_makefile)
        self.assertIn("$(INSTALL_BIN) $(PKG_BUILD_DIR)/heif-converter $(1)/usr/sbin/heif-converter", common_makefile)
        self.assertIn("$(INSTALL_BIN) $(PKG_BUILD_DIR)/linkease-media $(1)/usr/sbin/linkease-media", common_makefile)
        self.assertIn("$(INSTALL_BIN) ./files/linkease-config.sh $(1)/usr/sbin/linkease-config.sh", common_makefile)
        self.assertNotIn("$(INSTALL_BIN) ./files/linkease-config.sh $(1)/usr/sbin/linkease-config.sh", makefile)
        self.assertNotIn("$(1)/usr/sbin/linkease\n", common_makefile)
        self.assertNotIn("/etc/config/linkease", common_makefile)
        self.assertNotIn("/etc/init.d/linkease", common_makefile)
        self.assertNotIn("linkease-migrate.sh", makefile)
        self.assertNotIn("linkease-desktop", makefile)
        self.assertNotIn("apptunnel-client", makefile)
        self.assertNotIn("linkease-full", makefile)
        self.assertIn("PKG_VERSION:=3.0.0", meta)
        self.assertIn("PKG_RELEASE:=5", meta)
        self.assertIn(
            "META_DEPENDS:=+linkease-runtime-transition +linkease +luci-app-linkease +luci-lib-linkeasefile +luci-i18n-linkease-zh-cn",
            meta,
        )
        self.assertNotIn("META_EXTRA_DEPENDS", meta)
        self.assertNotIn("+linkease-common-bin", meta)
        self.assertIn("PKG_NAME:=linkease-runtime-transition", transition)
        self.assertIn("PKG_VERSION:=1.7.6", transition)
        self.assertIn(
            "EXTRA_DEPENDS:=linkease (>=1.7.6~0), luci-lib-linkeasefile (>=2.1.70-r4)",
            transition,
        )
        self.assertIn(
            "$(INSTALL_DATA) ./files/runtime-generation $(1)/usr/share/linkease/runtime-generation",
            transition,
        )

        self.assertIn("PROG=/usr/sbin/linkease", init)
        self.assertIn("LOCAL_API=/var/run/linkease.sock", init)
        self.assertIn("linkeasefull_enabled()", init)
        self.assertIn('uci -q get linkeasefull.@linkeasefull[0].enabled', init)
        self.assertIn("please disable linkeasefull before starting linkease", init)
        self.assertNotIn('uci -q set linkeasefull.@linkeasefull[0].enabled="0"', init)
        self.assertNotIn('uci -q set linkeaselite.@linkeaselite[0].enabled="0"', init)
        block = self.procd_instance_block(init)
        self.assertIn('procd_set_param command "$PROG"', block)
        self.assertIn('procd_append_param command --deviceAddr ":$port" --localApi "$LOCAL_API"', block)
        self.assertIn('[ "$allowPublic" = "1" ] && procd_append_param command --allowPublic', block)
        self.assertNotIn("PROG_DESKTOP", init)
        self.assertNotIn("PROG_APPTUNNEL", init)

        self.assertIn("option port '8897'", config)
        self.assertNotIn("desktop_port", config)
        self.assertNotIn("desktop_base_path", config)
        self.assertNotIn("edition", config)
        self.assertIn("Click to open LinkEase", status)
        self.assertIn("Please disable LinkEase Full before starting LinkEase", status)
        self.assertNotIn("Click to open LinkEase Full", status)
        self.assertNotIn("Click to open LinkEase Legacy", status)
        self.assertIn('pidof linkease >/dev/null', controller)
        self.assertIn('conflict = full_enabled', controller)
        self.assertIn('conflict_service = full_enabled and "linkeasefull" or ""', controller)
        self.assertNotIn('pidof linkease-full >/dev/null', controller)
        self.assertNotIn("desktop_running", controller)
        self.assertNotIn("apptunnel_running", controller)

        self.assertNotIn("desktop_port", helper)
        self.assertNotIn("desktop_base_path", helper)
        self.assertNotIn("desktop_url", helper)
        self.assertIn("ensure_linkease_config()", helper)
        self.assertNotIn("sync_linkeasefull_local_home()", helper)
        self.assertIn("uci -q set linkease.@linkease[0].enabled='0'", helper)
        self.assertIn("uci -q set linkease.@linkease[0].port='8897'", helper)
        self.assertIn("uci -q set linkease.@linkease[0].allowPublic='0'", helper)
        self.assertNotIn("linkeasefull.@linkeasefull[0].data_root_parent", helper)
        self.assertIn('uci set "linkease.@linkease[0].local_home=$2"', helper)
        self.assertIn("uci -q set quickstart.main=main", helper)
        self.assertIn('uci set "quickstart.main.main_dir=$ROOT_DIR"', helper)
        self.assertIn("uci commit linkease", helper)

    def test_luci_split_has_a_versioned_legacy_ownership_handoff(self):
        app = self.read_app("linkease", "luci-app-linkease/Makefile")
        library = self.read_app(
            "linkeasefile", "luci-lib-linkeasefile/Makefile"
        )

        self.assertIn("PKG_VERSION:=2.1.70-r4", app)
        self.assertIn(
            "LUCI_EXTRA_DEPENDS:=luci-lib-linkeasefile (>=2.1.70-r4)", app
        )
        self.assertIn("PKG_VERSION:=2.1.70-r4", library)
        self.assertIn(
            "Replaces: luci-app-linkease (<< 2.1.70-r4)", library
        )
        self.assertNotIn("Conflicts: luci-app-linkease", library)

    def test_legacy_luci_file_proxy_uses_shared_unix_socket_only(self):
        backend = self.read_app(
            "linkeasefile", "luci-lib-linkeasefile/luasrc/controller/linkease_file.lua"
        )
        controller = self.read_app(
            "linkease", "luci-app-linkease/luasrc/controller/linkease.lua"
        )
        status = self.read_app(
            "linkease", "luci-app-linkease/luasrc/view/linkease_status.htm"
        )
        entry_init = self.read_app(
            "linkeasefull", "linkease-app-entry/files/linkease-app-entry.init"
        )

        self.assertIn('local LINKEASE_UNIX = "/var/run/linkease.sock"', backend)
        self.assertNotIn("LINKEASE_FULL_LEGACY_HOST", backend)
        self.assertNotIn("LINKEASE_FULL_LEGACY_PORT", backend)
        self.assertNotIn("connect_linkease_backend()", backend)
        self.assertIn('nixio.socket("unix", "stream")', backend)
        self.assertNotIn('nixio.socket("inet", "stream")', backend)
        self.assertIn("sock:connect(LINKEASE_UNIX)", backend)
        self.assertNotIn("sock:connect(LINKEASE_FULL_LEGACY_HOST, LINKEASE_FULL_LEGACY_PORT)", backend)
        self.assertNotIn('return sock, "tcp"', backend)
        self.assertNotIn("backend_request_uri(backend_kind)", backend)
        self.assertNotIn('local prefix = "/cgi-bin/luci/linkease"', backend)
        self.assertIn('entry({"linkease"}, call("linkease_backend")).leaf=true', backend)
        self.assertIn('entry({"admin", "services", "linkease", "file"}, call("linkease_file_template"))', backend)
        self.assertNotIn("linkease_file_template", controller)
        self.assertNotIn('{"admin", "services", "linkease", "file"}', controller)
        self.assertIn('running = (sys.call("pidof linkease >/dev/null") == 0)', controller)
        self.assertIn("Click to open Files", status)
        self.assertIn("rm -f /var/run/linkease.sock", entry_init)
        self.assertIn("append_primary_arg --localApi", entry_init)
        self.assertIn("append_primary_arg /var/run/linkease.sock", entry_init)

    def test_linkeasefull_is_dependent_full_runtime_package(self):
        makefile = self.read_app("linkeasefull", "linkeasefull/Makefile")
        compat_init = self.read_app("linkeasefull", "linkeasefull/files/linkeasefull.init")
        entry_init = self.read_app(
            "linkeasefull", "linkease-app-entry/files/linkease-app-entry.init"
        )
        config = self.read_app("linkeasefull", "linkeasefull/files/linkeasefull.config")
        cbi = self.read_app("linkeasefull", "luci-app-linkeasefull/luasrc/model/cbi/linkeasefull.lua")
        controller = self.read_app(
            "linkeasefull", "luci-app-linkeasefull/luasrc/controller/linkeasefull.lua"
        )
        status = self.read_app(
            "linkeasefull", "luci-app-linkeasefull/luasrc/view/linkeasefull_status.htm"
        )
        meta = self.read_app("linkeasefull", "app-meta-linkeasefull/Makefile")
        defaults = self.read_app("linkeasefull", "linkeasefull/files/linkeasefull.uci-default")
        meta_config = self.read_app("linkeasefull", "app-meta-linkeasefull/config.sh")

        self.assertIn("PKG_NAME:=linkeasefull", makefile)
        self.assertIn("PKG_ARCH_LINKEASE:=$(ARCH)", makefile)
        self.assertNotIn("PKG_VERSION:=3.0.9", makefile)
        self.assertIn("PKG_SOURCE_DATE:=3.0.34", makefile)
        self.assertIn("PKG_RELEASE:=1", makefile)
        self.assertIn("ARCH_HEXCODE=8664", makefile)
        self.assertIn("ARCH_HEXCODE=aa64", makefile)
        self.assertIn("PKG_SOURCE_VERSION:=$(ARCH_HEXCODE)", makefile)
        self.assertIn("LINKEASE_RUNTIME_ARCH:=amd64", makefile)
        self.assertIn("LINKEASE_RUNTIME_ARCH:=arm64", makefile)
        self.assertIn("PKG_SOURCE:=linkease-runtime-$(PKG_SOURCE_DATE)-linux-$(LINKEASE_RUNTIME_ARCH).tar.gz", makefile)
        self.assertIn("PKG_SOURCE_URL:=https://github.com/istoreos/istoreos-app-hub/releases/download/linkeasefull-runtime-v$(PKG_SOURCE_DATE)/", makefile)
        self.assertIn("PKG_BUILD_DIR:=$(BUILD_DIR)/linkease-runtime-$(PKG_SOURCE_DATE)-linux-$(LINKEASE_RUNTIME_ARCH)", makefile)
        self.assertNotIn("linkease-desktop", makefile)
        self.assertIn("b2241eb4c4f941d835a20599df1640c6f08684a6ad6d278e930c9b2bd5b7c4fb", makefile)
        self.assertIn("7b0db4bc3ed3bf2723f5ac108a6056322315ff01d9eb9ea04aacd30cee862a00", makefile)
        self.assertNotIn("TAR_CMD=", makefile)
        self.assertIn("$(INSTALL_BIN) $(PKG_BUILD_DIR)/bin/linkease-full $(1)/usr/bin/linkease-full", makefile)
        self.assertIn("$(INSTALL_BIN) $(PKG_BUILD_DIR)/bin/linkremote-agent $(1)/usr/bin/linkremote-agent", makefile)
        self.assertIn("$(INSTALL_BIN) $(PKG_BUILD_DIR)/bin/hostlink $(1)/usr/bin/hostlink", makefile)
        self.assertIn("$(INSTALL_BIN) $(PKG_BUILD_DIR)/linkmount_bin/linkmount_bin $(1)/usr/libexec/linkeasefull/linkmount_bin/linkmount_bin", makefile)
        self.assertIn("$(CP) $(PKG_BUILD_DIR)/linkmount_bin/lib $(1)/usr/libexec/linkeasefull/linkmount_bin/lib", makefile)
        self.assertNotIn("$(PKG_BUILD_DIR)/scripts", makefile)
        self.assertNotIn("/usr/libexec/linkeasefull/scripts", makefile)
        self.assertIn("DEPENDS:=@(x86_64||aarch64) +linkease-app-entry +linkeasefull-web +linkease-common-bin +ca-bundle +cifsmount +kmod-fs-cifs", makefile)
        self.assertIn("EXTRA_DEPENDS:=linkease-common-bin (>=1.7.6~0)", makefile)
        self.assertNotIn("+linkease +luci-app-linkease", makefile)
        self.assertNotIn("$(INSTALL_BIN) $(PKG_BUILD_DIR)/bin/heif-converter $(1)/usr/bin/heif-converter", makefile)
        self.assertNotIn("/etc/config/linkease\n", makefile)
        self.assertNotIn("/etc/init.d/linkease\n", makefile)
        self.assertNotIn("$(PKG_BUILD_DIR)/bin/linkease $(1)/usr/sbin/linkease", makefile)
        self.assertNotIn("apptunnel-client", makefile)
        self.assertIn("PKGARCH:=all", makefile)

        self.assertIn("ENTRY_INIT=/etc/init.d/linkease-app-entry", compat_init)
        self.assertIn('"$ENTRY_INIT" restart', compat_init)
        self.assertIn('"active":"linkeasefull"', compat_init)
        self.assertNotIn("procd_open_instance", compat_init)

        self.assertIn("ENTRY=/usr/sbin/linkease-app-entry", entry_init)
        self.assertIn('procd_set_param command "$ENTRY" supervisor', entry_init)
        self.assertIn('--fallback "$ENTRY"', entry_init)
        self.assertIn('--fallback-arg gateway', entry_init)
        self.assertNotIn("linkease-app-entryd", entry_init)
        self.assertNotIn("linkease-app-gateway", entry_init)
        self.assertIn("PRIMARY=/usr/bin/linkease-full", entry_init)
        self.assertIn("config_load linkease_app_entry", entry_init)
        self.assertIn("primary_enabled()", entry_init)
        self.assertIn('--primary "$PRIMARY"', entry_init)
        self.assertIn('--primary-enabled="$primary"', entry_init)
        self.assertIn("append_primary_arg 127.0.0.1", entry_init)
        self.assertIn("append_primary_arg 19290", entry_init)
        self.assertIn("append_primary_arg /apps/", entry_init)
        self.assertIn("append_primary_arg 0.0.0.0:8897", entry_init)
        self.assertIn("append_primary_arg /var/run/linkease.sock", entry_init)
        self.assertIn('"LINKEASE_AUTH_PROVIDER=openwrt"', entry_init)
        self.assertIn("prepare_linkeasefull_runtime()", entry_init)
        self.assertIn("ensure_linkease_config()", entry_init)
        self.assertIn('uci -q get linkease.@linkease[0].local_home', entry_init)

        self.assertIn("option enabled '1'", config)
        self.assertNotIn("option port", config)
        self.assertNotIn("option base_path", config)
        self.assertNotIn("option data_root_parent", config)
        self.assertIn('Map("linkeasefull"', cbi)
        self.assertIn("ListValue, \"_local_home\"", cbi)
        self.assertIn('get_first("linkease", "linkease", "local_home")', cbi)
        self.assertIn("Choose a mounted persistent disk", cbi)
        self.assertIn("/tmp and system paths cannot be used", cbi)
        self.assertNotIn("\"base_path\"", cbi)
        self.assertNotIn("translate(\"Port\")", cbi)
        self.assertIn('/etc/config/linkeasefull', controller)
        self.assertIn('pidof linkease-full >/dev/null', controller)
        self.assertIn('conflict = false', controller)
        self.assertIn('conflict_service = ""', controller)
        self.assertNotIn('local linkease_enabled', controller)
        self.assertNotIn('uci:get_first("linkease", "linkease", "enabled")', controller)
        self.assertIn("full_port = 19290", controller)
        self.assertIn("legacy_port = 8897", controller)
        self.assertIn('base_path = "/apps/"', controller)
        self.assertIn('uci:get("network", "lan", "ipaddr")', controller)
        self.assertIn('proxy_prefix_supported = uhttpd_supports_proxy_prefix()', controller)
        self.assertIn('proxy_prefix_enabled = uhttpd_apps_proxy_available()', controller)
        self.assertIn('uci:get_list("uhttpd", "main", "proxy_prefix")', controller)
        self.assertIn('mapping == "/apps=http://127.0.0.1:19290"', controller)
        luci_makefile = self.read_app("linkeasefull", "luci-app-linkeasefull/Makefile")
        auth_controller = self.read_app(
            "linkeasefull", "luci-lib-linkeaseauth/luasrc/controller/linkease_auth.lua"
        )
        auth_model = self.read_app(
            "linkeasefull", "luci-lib-linkeaseauth/luasrc/model/linkease/auth.lua"
        )

        self.assertIn("LUCI_DEPENDS:=+linkeasefull +luci-lib-linkeaseauth +luci-lib-linkeasefile", luci_makefile)
        auth_entry = 'local auth = entry({"admin", "services", "linkeasefull", "auth"}, call("linkeasefull_auth"))'
        auth_start = controller.index(auth_entry)
        auth_finish = controller.index('local auth_finish = entry({"admin", "services", "linkeasefull", "auth_finish"}')
        auth_block = controller[auth_start:auth_finish]
        self.assertIn(auth_entry, controller)
        self.assertIn('auth.leaf = true', auth_block)
        self.assertIn('auth.dependent = false', auth_block)
        self.assertIn('auth.sysauth = "root"', auth_block)
        self.assertIn('auth.sysauth_authenticator = "htmlauth"', auth_block)
        self.assertIn('entry({"admin", "services", "linkeasefull", "auth_finish"}, call("linkeasefull_auth_finish"))', controller)
        self.assertIn('auth_finish.sysauth = "root"', controller)
        self.assertIn('auth_finish.sysauth_authenticator = "htmlauth"', controller)
        self.assertLess(
            auth_start,
            controller.index('if not nixio.fs.access("/etc/config/linkeasefull") then'),
        )
        self.assertIn('return dispatcher.build_url("admin", "services", "linkease_auth", name)', controller)
        self.assertIn('http.redirect(linkease_auth_url("auth") .. "?return=" .. cookie_encode(target))', controller)
        self.assertIn('http.redirect(linkease_auth_url("auth_finish"))', controller)
        self.assertNotIn('util.ubus("session", "get", { ubus_rpc_session = sid })', controller)
        self.assertNotIn('local pending_return_cookie = "linkease_openwrt_pending_return"', controller)
        self.assertIn('entry({"admin", "services", "linkease_auth", "auth"}, call("linkease_auth"))', auth_controller)
        self.assertIn('entry({"admin", "services", "linkease_auth", "auth_finish"}, call("linkease_auth_finish"))', auth_controller)
        self.assertIn('http.getcookie(key)', auth_model)
        self.assertIn('"sysauth_https", "sysauth_http", "sysauth"', auth_model)
        self.assertIn('self.dependencies.ubus("session", "get", { ubus_rpc_session = sid })', auth_model)
        self.assertIn('"linkease_openwrt_sid=" .. sid .. "; Path=/apps; HttpOnly; SameSite=Lax"', auth_model)
        self.assertIn("valid_apps_return(value)", auth_model)
        self.assertIn('path == "/apps"', auth_model)
        self.assertIn('prefix == "/apps/" or prefix == "/apps?" or prefix == "/apps#"', auth_model)
        self.assertIn('value:match("^(https?://)([^/]+)(/.*)$")', auth_model)
        self.assertIn("authority_host(authority)", auth_model)
        self.assertIn("authority_host(self:request_authority())", auth_model)
        self.assertNotIn('request_host .. ":19290"', auth_model)
        self.assertNotIn('lan_host .. ":19290"', auth_model)
        self.assertIn("valid_cookie_value(sid)", auth_model)
        self.assertIn('local pending_return_cookie = "linkease_openwrt_pending_return"', auth_model)
        self.assertIn('pending_return_cookie .. "=" .. cookie_encode(target)', auth_model)
        self.assertIn('self.dependencies.build_url("admin", "services", "linkease_auth", "auth_finish", state)', auth_model)
        self.assertIn('function Bridge:auth_finish(state)', auth_model)
        self.assertIn('target = self:pending_return_target()', auth_model)
        self.assertNotIn("get_first(\"linkeasefull\", \"linkeasefull\", \"port\")", controller)
        self.assertNotIn("get_first(\"linkeasefull\", \"linkeasefull\", \"base_path\")", controller)
        self.assertNotIn("linkease_file_template", controller)
        self.assertNotIn('{"admin", "services", "linkease", "file"}', controller)
        self.assertIn("Open Full Entry", status)
        self.assertIn("Open Standard Entry", status)
        self.assertIn("st.proxy_prefix_enabled", status)
        self.assertNotIn("Please disable LinkEase before starting LinkEase Full", status)
        self.assertIn('window.location.protocol + "//" + window.location.host + "/apps/"', status)
        self.assertIn('st.lan_ip || window.location.hostname', status)
        self.assertIn("st.full_port || 19290", status)
        self.assertIn("st.legacy_port || 8897", status)
        self.assertIn('"/apps/"', status)
        self.assertNotIn("basePath", status)
        self.assertIn("PKG_VERSION:=3.0.34", meta)
        self.assertIn("PKG_RELEASE:=12", meta)
        self.assertIn("META_DEPENDS:=+linkease-runtime-transition +linkease +linkeasefull +luci-app-linkeasefull +luci-app-linkeasefull-embed +luci-lib-linkeasefile +luci-i18n-linkeasefull-zh-cn", meta)
        self.assertNotIn("META_EXTRA_DEPENDS", meta)
        self.assertNotIn("META_DEPENDS:=+linkease-common-bin", meta)
        self.assertNotIn("+luci-app-linkease +luci-app-linkeasefull", meta)
        self.assertIn("复用独立的易有云文件管理入口", meta)
        self.assertIn("META_LUCI_ENTRY:=/cgi-bin/luci/admin/services/linkeasefull", meta)
        self.assertFalse((REPO / "apps/linkeasefull/luci-app-linkeasefull/htdocs/luci-static/linkeasefile").exists())
        self.assertFalse((REPO / "apps/linkease/luci-app-linkease/htdocs/luci-static/linkeasefile").exists())
        self.assertFalse((REPO / "apps/linkease/luci-app-linkease/luasrc/controller/linkease_backend.lua").exists())
        self.assertTrue((REPO / "apps/linkeasefile/luci-lib-linkeasefile/htdocs/luci-static/linkeasefile").exists())
        self.assertTrue((REPO / "apps/linkeasefile/luci-lib-linkeasefile/luasrc/controller/linkease_file.lua").exists())
        self.assertNotIn("set_default port", defaults)
        self.assertNotIn("set_default base_path", defaults)
        self.assertIn("/etc/init.d/linkeasefull disable", defaults)
        self.assertIn("/etc/init.d/linkease-app-entry enable", defaults)
        self.assertNotIn("/etc/init.d/linkease-app-entry restart", defaults)
        self.assertIn("/etc/init.d/linkease-app-entry restart", makefile)
        self.assertNotIn("/etc/init.d/linkease enable", defaults)
        self.assertNotIn("/etc/init.d/linkease restart", defaults)
        self.assertNotIn("set linkease.@linkease[0].enabled", meta_config)
        self.assertNotIn("commit linkease\n", meta_config)
        self.assertNotIn("/etc/init.d/linkease restart", meta_config)

    def test_linkease_packages_do_not_install_overlapping_paths(self):
        packages = {
            "linkease": (
                self.makefile_installed_files("apps/linkease/linkease/Makefile")
                | self.luci_installed_files("apps/linkease/luci-app-linkease")
            ),
            "linkease-common-bin": self.makefile_installed_files(
                "apps/linkease-common-bin/linkease-common-bin/Makefile"
            ),
            "linkeasefile": self.luci_installed_files(
                "apps/linkeasefile/luci-lib-linkeasefile"
            ),
            "linkeaseauth": self.luci_installed_files(
                "apps/linkeasefull/luci-lib-linkeaseauth"
            ),
            "linkease-app-entry": self.makefile_installed_files(
                "apps/linkeasefull/linkease-app-entry/Makefile"
            ),
            "linkeasefull": (
                self.makefile_installed_files("apps/linkeasefull/linkeasefull/Makefile")
                | self.luci_installed_files("apps/linkeasefull/luci-app-linkeasefull")
            ),
        }

        names = sorted(packages)
        for index, left_name in enumerate(names):
            for right_name in names[index + 1 :]:
                with self.subTest(left=left_name, right=right_name):
                    self.assertEqual(
                        set(),
                        packages[left_name] & packages[right_name],
                    )

    def test_syncapps_maps_linkeasefull_slots(self):
        text = (REPO / "syncapps.yaml").read_text(encoding="utf-8")

        self.assertIn("    linkeasefull:", text)
        self.assertIn("local: apps/linkeasefull/linkeasefull", text)
        self.assertIn("remote: nas-packages/network/services/linkeasefull", text)
        self.assertIn("local: apps/linkeasefull/linkease-app-entry", text)
        self.assertIn("remote: nas-packages/network/services/linkease-app-entry", text)
        self.assertIn("local: apps/linkeasefull/luci-app-linkeasefull", text)
        self.assertIn("remote: nas-packages-luci/luci/luci-app-linkeasefull", text)
        self.assertIn("local: apps/linkeasefull/luci-lib-linkeaseauth", text)
        self.assertIn("remote: nas-packages-luci/luci/luci-lib-linkeaseauth", text)
        self.assertIn("local: apps/linkeasefull/app-meta-linkeasefull", text)
        self.assertIn("remote: openwrt-app-meta/applications/app-meta-linkeasefull", text)
        self.assertIn("    linkease-common-bin:", text)
        self.assertIn("local: apps/linkease-common-bin/linkease-common-bin", text)
        self.assertIn("remote: nas-packages/network/services/linkease-common-bin", text)
        self.assertIn("    linkeasefile:", text)
        self.assertIn("local: apps/linkeasefile/luci-lib-linkeasefile", text)
        self.assertIn("remote: nas-packages-luci/luci/luci-lib-linkeasefile", text)
        self.assertNotIn("    linkeaseauth:", text)

    def test_apps_catalog_contains_linkeasefull(self):
        text = (REPO / "docs/apps-catalog.min.md").read_text(encoding="utf-8")
        data = json.loads((REPO / "docs/apps-catalog.json").read_text(encoding="utf-8"))
        ids = {item["id"] for item in data}

        self.assertIn("- linkeasefull — 易有云完整版 —", text)
        self.assertIn("linkeasefull", ids)


if __name__ == "__main__":
    unittest.main()
