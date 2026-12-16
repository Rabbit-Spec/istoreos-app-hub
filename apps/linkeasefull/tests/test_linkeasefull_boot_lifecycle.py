from pathlib import Path
import os
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class LinkEaseFullBootLifecycleTest(unittest.TestCase):
    def test_boot_defaults_do_not_start_the_entry_before_network(self):
        for package in ("linkeasefull", "linkease-app-entry"):
            with self.subTest(package=package), tempfile.TemporaryDirectory() as directory:
                stage = Path(directory)
                init = stage / "etc/init.d"
                init.mkdir(parents=True)
                calls = stage / "calls"
                for name in ("linkeasefull", "linkease-app-entry"):
                    script = init / name
                    script.write_text(f'#!/bin/sh\nprintf "{name} %s\\n" "$*" >> "$TEST_CALLS"\n')
                    script.chmod(0o755)
                source = (ROOT / f"{package}/files/{package}.uci-default").read_text()
                source = source.replace(". /lib/functions.sh", ":").replace(
                    "/etc/", str(stage / "etc") + "/"
                ).replace("/var/run/linkease-app-entry", str(stage / "run"))
                harness = '''
config_load() { :; }
config_list_foreach() { :; }
grep() { return 1; }
uci() {
    case "$2" in
        get) printf '1' ;;
        batch) cat >/dev/null ;;
    esac
    return 0
}
''' + source
                subprocess.run(
                    ["sh", "-eu", "-c", harness], check=True, capture_output=True,
                    env=dict(os.environ, TEST_CALLS=str(calls)), text=True,
                )
                entry_calls = [line for line in calls.read_text().splitlines() if line.startswith("linkease-app-entry ")]
                self.assertEqual(entry_calls, ["linkease-app-entry enable"])

    def test_live_postinst_restarts_entry_but_image_staging_does_not(self):
        for package in ("linkeasefull", "linkease-app-entry"):
            for staged in (False, True):
                with self.subTest(package=package, staged=staged), tempfile.TemporaryDirectory() as directory:
                    stage = Path(directory)
                    init = stage / "etc/init.d"
                    defaults_dir = stage / "etc/uci-defaults"
                    init.mkdir(parents=True)
                    defaults_dir.mkdir()
                    calls = stage / "calls"
                    defaults = defaults_dir / package
                    defaults.write_text('#!/bin/sh\nprintf "defaults\\n" >> "$TEST_CALLS"\n')
                    defaults.chmod(0o755)
                    entry = init / "linkease-app-entry"
                    entry.write_text('#!/bin/sh\nprintf "entry %s\\n" "$*" >> "$TEST_CALLS"\n')
                    entry.chmod(0o755)
                    makefile = (ROOT / f"{package}/Makefile").read_text()
                    hook = makefile.split("define Package/$(PKG_NAME)/postinst\n", 1)[1].split("\nendef", 1)[0]
                    hook = hook.replace("$$", "$").replace("/etc/", str(stage / "etc") + "/")
                    subprocess.run(
                        ["sh", "-eu", "-c", hook], check=True, capture_output=True, text=True,
                        env=dict(os.environ, TEST_CALLS=str(calls), IPKG_INSTROOT=str(stage) if staged else ""),
                    )
                    self.assertEqual(calls.read_text() if calls.exists() else "", "" if staged else "defaults\nentry restart\n")
                    self.assertEqual(defaults.exists(), staged)

    def test_compatibility_boot_and_shutdown_do_not_control_the_entry(self):
        source = (ROOT / "linkeasefull/files/linkeasefull.init").read_text()
        for action in ("boot", "shutdown"):
            for enabled in ("0", "1"):
                with self.subTest(action=action, enabled=enabled), tempfile.TemporaryDirectory() as directory:
                    stage = Path(directory)
                    calls = stage / "calls"
                    entry = stage / "entry"
                    entry.write_text('#!/bin/sh\nprintf "entry %s\\n" "$*" >> "$TEST_CALLS"\n')
                    entry.chmod(0o755)
                    script = source.replace("/etc/init.d/linkease-app-entry", str(entry)).replace(
                        "/var/run/linkease-app-entry", str(stage / "run")
                    )
                    # rc.common supplies these defaults before sourcing the init.
                    harness = '''
start() { :; }
stop() { :; }
boot() { start; }
shutdown() { stop; }
uci() {
    case "$*" in
        '-q get linkeasefull.@linkeasefull[0].enabled') printf '%s' "$TEST_ENABLED" ;;
        *) printf 'uci %s\\n' "$*" >> "$TEST_CALLS" ;;
    esac
}
''' + script + "\n" + action + "\n"
                    subprocess.run(
                        ["sh", "-eu", "-c", harness],
                        env=dict(os.environ, TEST_CALLS=str(calls), TEST_ENABLED=enabled),
                        check=True, capture_output=True, text=True,
                    )
                    self.assertEqual(calls.read_text() if calls.exists() else "", "")

    def test_compatibility_priority_cannot_sort_before_system_boot(self):
        source = (ROOT / "linkeasefull/files/linkeasefull.init").read_text()
        priority = next(line.split("=", 1)[1] for line in source.splitlines() if line.startswith("START="))
        queue = sorted(("S10boot", "S11fstab", "S20network", "S99linkease-app-entry", f"S{priority}linkeasefull"))
        self.assertGreater(queue.index(f"S{priority}linkeasefull"), queue.index("S20network"))
        self.assertEqual(len(priority), 2)

    def test_install_cleans_legacy_three_digit_link_even_when_disable_misses_it(self):
        source = (ROOT / "linkeasefull/files/linkeasefull.uci-default").read_text()
        for target in ("../init.d/linkeasefull", "../init.d/custom-service"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as directory:
                stage = Path(directory)
                init = stage / "etc/init.d"
                rc = stage / "etc/rc.d"
                init.mkdir(parents=True)
                rc.mkdir()
                legacy = rc / "S100linkeasefull"
                legacy.symlink_to(target)
                (rc / "S99linkeasefull").symlink_to("../init.d/linkeasefull")
                full = init / "linkeasefull"
                # Match the two-digit globs in the device's rc.common disable.
                full.write_text(f'#!/bin/sh\nrm -f "{rc}"/S??linkeasefull "{rc}"/K??linkeasefull\n')
                full.chmod(0o755)
                entry = init / "linkease-app-entry"
                entry.write_text('#!/bin/sh\nexit 0\n')
                entry.chmod(0o755)
                harness = '''
uci() {
    case "$2" in
        get) printf '1' ;;
        batch) cat >/dev/null ;;
    esac
    return 0
}
''' + source.replace("/etc/", str(stage / "etc") + "/").replace(
                    "/var/run/linkease-app-entry", str(stage / "run")
                )
                subprocess.run(["sh", "-eu", "-c", harness], check=True, capture_output=True, text=True)
                self.assertEqual(legacy.is_symlink(), target != "../init.d/linkeasefull")
                self.assertFalse((rc / "S99linkeasefull").is_symlink())


if __name__ == "__main__":
    unittest.main()
