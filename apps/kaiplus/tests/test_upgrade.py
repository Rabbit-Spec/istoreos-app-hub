import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


APP = Path(__file__).resolve().parents[1]


class ServiceUpgrade(unittest.TestCase):
    def run_postinst(self, root, *, online=False, running=False):
        recipe = (APP / "kaiplus/Makefile").read_text()
        body = re.search(
            r"^define Package/\$\(PKG_NAME\)/postinst\n(.*?)^endef$",
            recipe, re.MULTILINE | re.DOTALL,
        ).group(1).replace("$$", "$")
        env = {**os.environ, "IPKG_INSTROOT": str(root)}
        if online:
            # Redirect only filesystem roots, retaining the real live-install branch.
            body = body.replace('root="${IPKG_INSTROOT:-}"', 'root="$TEST_ROOT"')
            body = body.replace('/etc/init.d/kaiplus restart', '"$service" restart')
            bin_dir = root / "bin"
            bin_dir.mkdir(exist_ok=True)
            for name, script in {
                "pidof": f"#!/bin/sh\nexit {0 if running else 1}\n",
                "uci": '#!/bin/sh\nprintf "uci %s\\n" "$*" >> "$TEST_EVENTS"\n',
            }.items():
                stub = bin_dir / name
                stub.write_text(script)
                stub.chmod(0o755)
            env.update(IPKG_INSTROOT="", TEST_ROOT=str(root),
                       TEST_EVENTS=str(root / "events"),
                       PATH=str(bin_dir) + ":" + os.environ["PATH"])
        return subprocess.run(
            ["sh", "-s"], input=body, text=True, capture_output=True,
            env=env,
        )

    def fixture(self, root):
        init = root / "etc/init.d/kaiplus"
        init.parent.mkdir(parents=True)
        init.write_text("#!/bin/sh\n# old TCP service, retained by APK\n")
        init.chmod(0o755)
        managed = root / "usr/share/kaiplus/kaiplus.init"
        managed.parent.mkdir(parents=True)
        managed.write_bytes((APP / "kaiplus/files/kaiplus.init").read_bytes())
        config = root / "etc/config/kaiplus"
        config.parent.mkdir()
        config.write_text("config kaiplus\n option data_dir '/mnt/custom/KAIPlus'\n option enabled '0'\n")
        return init, managed, config

    def test_retained_tcp_init_is_replaced_and_backed_up_idempotently(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            init, managed, config = self.fixture(root)
            old, user_config = init.read_bytes(), config.read_bytes()
            pending = init.with_name("kaiplus.apk-new")
            pending.write_bytes(managed.read_bytes())
            result = self.run_postinst(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(init.read_bytes(), managed.read_bytes())
            self.assertEqual(init.stat().st_mode & 0o777, 0o755)
            self.assertFalse(pending.exists())
            backups = list((root / "etc/kaiplus/init-backups").iterdir())
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), old)
            self.assertEqual(config.read_bytes(), user_config)
            result = self.run_postinst(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(backups[0].parent.iterdir()), backups)

    def test_fresh_init_needs_no_backup_and_preserves_unrelated_apk_new(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            init, managed, _ = self.fixture(root)
            init.write_bytes(managed.read_bytes())
            pending = init.with_name("kaiplus.apk-new")
            pending.write_text("unrelated administrator content\n")
            result = self.run_postinst(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((root / "etc/kaiplus/init-backups").exists())
            self.assertEqual(pending.read_text(), "unrelated administrator content\n")

    def test_missing_packaged_init_fails_without_touching_existing_init(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            init, managed, _ = self.fixture(root)
            old = init.read_bytes()
            managed.unlink()
            result = self.run_postinst(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(init.read_bytes(), old)

    def test_live_upgrade_restarts_only_active_service_using_new_script(self):
        for running, restart_status in ((False, 0), (True, 0), (True, 7)):
            with self.subTest(running=running, restart_status=restart_status), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                init, managed, _ = self.fixture(root)
                managed.write_text('#!/bin/sh\nprintf "new-service %s\\n" "$*" >> "$TEST_EVENTS"\n' + f'exit {restart_status}\n')
                result = self.run_postinst(root, online=True, running=running)
                self.assertEqual(result.returncode, restart_status if running else 0, result.stderr)
                self.assertEqual(init.read_bytes(), managed.read_bytes())
                events = (root / "events").read_text()
                self.assertEqual("new-service restart\n" in events, running)
                self.assertIn("uci -q commit kaiplus\n", events)

    def test_backup_failure_prevents_replacement_and_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            init, _, _ = self.fixture(root)
            old = init.read_bytes()
            (root / "etc/kaiplus").write_text("blocks backup directory creation\n")
            result = self.run_postinst(root, online=True, running=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(init.read_bytes(), old)
            self.assertFalse((root / "events").exists())


if __name__ == "__main__":
    unittest.main()
