#!/usr/bin/env python3
"""Inert tests for package hooks and ownership guards; no real mounts/services."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1]
INIT = APP / "quarkopen/files/quarkopen.init"


def run(args, **kwargs):
    return subprocess.run(args, text=True, capture_output=True, timeout=30, **kwargs)


class PackageTests(unittest.TestCase):
    def test_hooks_in_ipk_and_both_apk_orders(self):
        """A successful package hook must not exit its concatenating wrapper."""
        for package in ("quarkopen", "luci-app-quarkopen"):
            text = (APP / package / "Makefile").read_text()
            for name, body in re.findall(
                r"^define Package/[^/]+/(postinst|postrm)\n(.*?)^endef", text, re.M | re.S
            ):
                with self.subTest(package=package, hook=name), tempfile.TemporaryDirectory() as td:
                    td = Path(td)
                    body = body.replace("$$", "$")
                    for tool in ("mkdir", "chmod", "rm", "rpcd", "quarkopen"):
                        p = td / tool
                        p.write_text('#!/bin/sh\nprintf "%s %s\\n" "${0##*/}" "$*" >> "$TRACE"\n')
                        p.chmod(0o755)
                    body = body.replace("/etc/init.d/rpcd", str(td / "rpcd"))
                    body = body.replace("/etc/init.d/quarkopen", str(td / "quarkopen"))
                    # Test the actual hook text with inert side effects.
                    env = dict(os.environ, PATH=str(td) + ":" + os.environ["PATH"], TRACE=str(td / "trace"))
                    for offline in ("", str(td / "offline")):
                        for prefix in ("", 'printf "default-before\\n"\n'):
                            code = prefix + body + '\nprintf "default-after\\n"\n'
                            result = run(["sh", "-c", code], env=dict(env, IPKG_INSTROOT=offline))
                            self.assertEqual(result.returncode, 0, result.stderr)
                            self.assertIn("default-after", result.stdout)
                        # IPK executes the hook inside default_postinst's subshell.
                        hook = td / "hook"
                        hook.write_text(body)
                        result = run(["sh", "-c", "( . " + shlex.quote(str(hook)) + ' ); printf "ipk-default-after\\n"'], env=dict(env, IPKG_INSTROOT=offline))
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertIn("ipk-default-after", result.stdout)
                    # Offline hooks must not touch live LuCI caches or rpcd.
                    (td / "trace").unlink(missing_ok=True)
                    result = run(["sh", "-c", body], env=dict(env, IPKG_INSTROOT=str(td / "offline")))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    trace = (td / "trace").read_text() if (td / "trace").exists() else ""
                    self.assertNotIn("rm ", trace)
                    self.assertNotIn("rpcd ", trace)
                    if package == "quarkopen" and name == "postinst":
                        self.assertIn(str(td / "offline/etc/quarkopen"), trace)

    def test_service_lifecycle_is_owned_by_framework(self):
        text = (APP / "quarkopen/Makefile").read_text()
        self.assertNotIn("define Package/quarkopen/prerm", text)
        self.assertNotIn('1:-', text)
        self.assertNotIn(' start ', text)

    def test_shell_and_lua_syntax(self):
        self.assertEqual(run(["sh", "-n", str(INIT)]).returncode, 0)
        for path in (APP / "luci-app-quarkopen/luasrc").rglob("*.lua"):
            result = run(["luac", "-p", str(path)])
            self.assertEqual(result.returncode, 0, result.stderr)

class OwnershipTests(unittest.TestCase):
    def shell(self, commands, mounts=""):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "mounts").write_text(mounts)
            for pid, target in ((42, "/usr/bin/quarkopen"), (43, "/usr/bin/python3"), (44, "/usr/bin/quarkopen (deleted)")):
                directory = td / "proc" / str(pid)
                directory.mkdir(parents=True)
                (directory / "exe").symlink_to(target)
                (directory / "cmdline").write_text("unrelated quarkopen argument")
            init = INIT.read_text().replace("/proc/mounts", str(td / "mounts"))
            init = init.replace("/proc/$1", str(td / "proc") + "/$1")
            (td / "init").write_text(init)
            code = "logger() { :; }\n. " + shlex.quote(str(td / "init")) + "\n"
            code += "MOUNTS=" + shlex.quote(str(td / "mounts")) + "\n" + commands
            return run(["sh", "-c", code])

    def test_mount_ownership(self):
        for mounts, owned in (
            ("", False),
            ("quark-open /mnt/quark fuse rw 0 0\n", True),
            ("quark-open /mnt/quark fuse.quarkopen rw 0 0\n", True),
            ("/dev/sda1 /mnt/quark ext4 rw 0 0\n", False),
            ("other /mnt/quark fuse rw 0 0\n", False),
            ("quark-open /mnt/quark fuse rw 0 0\n/dev/sda1 /mnt/quark ext4 rw 0 0\n", False),
        ):
            with self.subTest(mounts=mounts):
                result = self.shell("is_our_mount /mnt/quark", mounts)
                self.assertEqual(result.returncode == 0, owned, result.stderr)

    def test_start_and_stop_never_touch_foreign_filesystems(self):
        for action in ("start_service", "stop_service"):
            for source, filesystem in (("/dev/sda1", "ext4"), ("other", "fuse")):
                with self.subTest(action=action, filesystem=filesystem):
                    result = self.shell('\nmountpoint_path() { echo /mnt/quark; }\numount() { echo unexpected-unmount; }\nkill() { echo unexpected-kill; }\nrm() { echo unexpected-remove; }\nread_pid() { echo 42; }\npid_alive() { return 0; }\n' + action, f"{source} /mnt/quark {filesystem} rw 0 0\n")
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, "")

    def test_owned_mount_can_still_stop(self):
        result = self.shell('\nmountpoint_path() { echo /mnt/quark; }\numount() { echo "umount $*"; : > "$MOUNTS"; }\nread_pid() { return 1; }\nrm() { :; }\nstop_service\n', "quark-open /mnt/quark fuse rw 0 0\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "umount /mnt/quark")

    def test_pid_identity_uses_executable_not_command_arguments(self):
        for pid, valid in ((42, True), (43, False), (44, True), (9999, False)):
            with self.subTest(pid=pid):
                result = self.shell(f"pid_alive {pid}")
                self.assertEqual(result.returncode == 0, valid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
