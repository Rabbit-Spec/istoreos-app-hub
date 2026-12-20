from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
EMBED = ROOT / "luci-app-linkeasefull-embed"


class LinkEaseFullEmbedPackageContractTest(unittest.TestCase):
    def read(self, relative):
        return (ROOT / relative).read_text(encoding="utf-8")

    def test_full_product_meta_installs_embed_without_coupling_core_runtime(self):
        meta = self.read("app-meta-linkeasefull/Makefile")
        runtime = self.read("linkeasefull/Makefile")
        embed = self.read("luci-app-linkeasefull-embed/Makefile")

        self.assertIn("PKG_VERSION:=3.1.0", meta)
        self.assertIn("PKG_RELEASE:=13", meta)
        self.assertIn("PKG_SOURCE_DATE:=3.1.0", runtime)
        self.assertIn(
            "f3e057d2f5fb50f7fe59e494f458809133eaf21115eac5fdaf37d55ab41f9ba2",
            runtime,
        )
        self.assertIn(
            "8c4a4e785e743d15946b1450cbc9fcfcbede652297367e9ccaa3452d7a53beda",
            runtime,
        )
        self.assertIn("+luci-app-linkeasefull-embed", meta)
        self.assertIn("DEPENDS:=+linkeasefull", embed)
        self.assertNotIn("luci-app-linkeasefull-embed", runtime)

    def test_embed_does_not_own_firmware_protocol_compatibility(self):
        makefile = self.read("luci-app-linkeasefull-embed/Makefile")
        readme = self.read("luci-app-linkeasefull-embed/README.md")

        self.assertIn("PKG_VERSION:=1.2.0-r3", makefile)
        self.assertRegex(makefile, r"(?m)^PKG_RELEASE:=$")
        self.assertNotIn("+luci-proto-bonding", makefile)
        self.assertNotIn("protocol-fallbacks", makefile)
        self.assertNotIn("openwrt-luci-maintain", makefile)
        self.assertNotIn("files/protocol", makefile)
        self.assertEqual(list((EMBED / "files/protocol").glob("*.js")), [])
        self.assertFalse((EMBED / "files/openwrt-luci-maintain.sh").exists())
        self.assertIn("does not install LuCI network protocol handlers", readme)

    def test_embed_is_in_the_downstream_sync_map(self):
        syncapps = (REPO / "syncapps.yaml").read_text(encoding="utf-8")
        self.assertIn(
            "local: apps/linkeasefull/luci-app-linkeasefull-embed", syncapps
        )
        self.assertIn(
            "remote: nas-packages-luci/luci/luci-app-linkeasefull-embed", syncapps
        )


if __name__ == "__main__":
    unittest.main()
