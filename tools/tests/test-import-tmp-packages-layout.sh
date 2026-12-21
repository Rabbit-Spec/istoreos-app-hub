#!/bin/sh
set -eu

importer="${1:-tools/import-tmp-packages.sh}"
case "$importer" in
    /*) ;;
    *) importer="$(pwd)/${importer#./}" ;;
esac

for command_name in zip unzip rsync; do
    command -v "$command_name" >/dev/null 2>&1 || {
        echo "skip: ${command_name} is required" >&2
        exit 0
    }
done

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT HUP INT TERM

make_fixture() {
    arch="$1"
    runtime_arch="$2"
    tree="$tmp/fixture-$arch"

    mkdir -p "$tree/ipk/apps" "$tree/ipk/nas" "$tree/ipk/nas_luci"
    mkdir -p "$tree/apk/apps" "$tree/apk/nas" "$tree/apk/nas_luci"

    runtime_version=1.0-1
    apk_version=1.0-r1
    if [ "$arch" = x64 ]; then
        runtime_version=2030.2-77
        apk_version=2030.2-r77
    fi
    printf '%s runtime ipk\n' "$arch" >"$tree/ipk/apps/agentflow_${runtime_version}_${runtime_arch}.ipk"
    printf '%s v-prefixed runtime ipk\n' "$arch" >"$tree/ipk/apps/agentflow_v3.2_${runtime_arch}.ipk"
    printf 'shared luci ipk\n' >"$tree/ipk/apps/luci-app-agentflow_1.0_all.ipk"
    printf '%s runtime apk\n' "$arch" >"$tree/apk/apps/agentflow-${apk_version}.apk"
    printf '%s v-prefixed runtime apk\n' "$arch" >"$tree/apk/apps/agentflow-v3.2.apk"
    printf 'shared luci apk\n' >"$tree/apk/apps/luci-app-agentflow-1.0-r1.apk"

    printf '%s normal ipk\n' "$arch" >"$tree/ipk/apps/normal-tool_1.0-1_${runtime_arch}.ipk"
    printf 'shared normal luci ipk\n' >"$tree/ipk/apps/luci-app-normal_1.0_all.ipk"
    printf '%s normal apk\n' "$arch" >"$tree/apk/apps/normal-tool-1.0-r1.apk"
    printf 'shared normal luci apk\n' >"$tree/apk/apps/luci-app-normal-1.0-r1.apk"

    printf '%s legacy runtime ipk\n' "$arch" >"$tree/ipk/nas/legacy-runtime_1.0-1_all.ipk"
    printf 'shared legacy luci ipk\n' >"$tree/ipk/nas_luci/luci-app-legacy_1.0_all.ipk"
    printf '%s legacy runtime apk\n' "$arch" >"$tree/apk/nas/legacy-runtime-1.0-r1.apk"
    printf 'shared legacy luci apk\n' >"$tree/apk/nas_luci/luci-app-legacy-1.0-r1.apk"
    printf 'stale index listing direct packages\n' >"$tree/ipk/nas/Packages"
    printf 'stale index listing direct packages\n' >"$tree/apk/nas/packages.adb"
    printf '%s direct legacy ipk\n' "$arch" >"$tree/ipk/nas/sunpanel_1.0-1_${runtime_arch}.ipk"
    printf 'shared direct legacy luci ipk\n' >"$tree/ipk/nas_luci/luci-app-sunpanel_1.0_all.ipk"
    printf '%s direct legacy apk\n' "$arch" >"$tree/apk/nas/sunpanel-1.0-r1.apk"
    printf 'shared direct legacy luci apk\n' >"$tree/apk/nas_luci/luci-app-sunpanel-1.0-r1.apk"
    printf 'shared git-version i18n ipk\n' >"$tree/ipk/nas_luci/luci-i18n-agentflow-zh-cn_git-26.334.11181-4b5cec7_all.ipk"
    printf 'shared i18n apk\n' >"$tree/apk/nas_luci/luci-i18n-agentflow-zh-cn-26.334.11181~4b5cec7.apk"

    mkdir -p "$tree/ipk/istore" "$tree/apk/istore"
    printf 'ignored\n' >"$tree/ipk/istore/taskd_1.0_all.ipk"
    printf 'ignored\n' >"$tree/apk/istore/taskd-1.0-r1.apk"

    (cd "$tree" && zip -qr "$tmp/$arch.zip" .)
}

make_fixture arm64 aarch64_cortex-a53
make_fixture x64 x86_64

mkdir -p "$tmp/repo" "$tmp/fake-bin"
cat >"$tmp/contract.json" <<'EOF'
{"schema_version":1,"apps":{"agentflow":{"arch":["agentflow"],"noarch":["luci-app-agentflow","luci-i18n-agentflow-zh-cn"]},"sunpanel":{"arch":["sunpanel"],"noarch":["luci-app-sunpanel"]}}}
EOF
cat >"$tmp/fake-bin/git" <<'EOF'
#!/bin/sh
case " $* " in
    *' ls-remote '*) exit 2 ;;
esac
exit 0
EOF
chmod +x "$tmp/fake-bin/git"
printf 'export OPENWRT_ACTIONS_RUN_ID=1\n' >"$tmp/urls.env"

output="$(
    PATH="$tmp/fake-bin:$PATH" "$importer" \
        --source-dir "$tmp" \
        --urls-env "$tmp/urls.env" \
        --repo-root "$tmp/repo" \
        --linkease-bins-contract "$tmp/contract.json" \
        --skip-download \
        --dry-run
)"

assert_output() {
    expected="$1"
    printf '%s\n' "$output" | grep -F -- "$expected" >/dev/null || {
        printf 'failed: missing output: %s\n' "$expected" >&2
        printf '%s\n' "$output" >&2
        exit 1
    }
}

assert_absent() {
    unexpected="$1"
    if printf '%s\n' "$output" | grep -F -- "$unexpected" >/dev/null; then
        printf 'failed: unexpected output: %s\n' "$unexpected" >&2
        printf '%s\n' "$output" >&2
        exit 1
    fi
}

assert_output 'skip direct-feed package: arm64/ipk/apps/agentflow_1.0-1_aarch64_cortex-a53.ipk (agentflow)'
assert_output 'skip direct-feed package: x64/apk/apps/luci-app-agentflow-1.0-r1.apk (luci-app-agentflow)'
assert_output 'skip direct-feed package: x64/ipk/apps/agentflow_2030.2-77_x86_64.ipk (agentflow)'
assert_output 'skip direct-feed package: x64/apk/apps/agentflow-2030.2-r77.apk (agentflow)'
assert_output 'skip direct-feed package: x64/ipk/apps/agentflow_v3.2_x86_64.ipk (agentflow)'
assert_output 'skip direct-feed package: arm64/apk/apps/agentflow-v3.2.apk (agentflow)'
assert_output 'skip direct-feed package: arm64/ipk/nas_luci/luci-i18n-agentflow-zh-cn_git-26.334.11181-4b5cec7_all.ipk (luci-i18n-agentflow-zh-cn)'
assert_output 'skip direct-feed package: arm64/ipk/nas/sunpanel_1.0-1_aarch64_cortex-a53.ipk (sunpanel)'
assert_output 'skip direct-feed package: x64/apk/nas_luci/luci-app-sunpanel-1.0-r1.apk (luci-app-sunpanel)'
assert_output 'route arm64 ipk apps: luci-app-normal_1.0_all.ipk -> all/nas_luci'
assert_output 'route x64 ipk apps: normal-tool_1.0-1_x86_64.ipk -> x86_64/nas'
assert_output 'route arm64 apk apps: luci-app-normal-1.0-r1.apk -> all/nas_luci'
assert_output 'route x64 apk apps: normal-tool-1.0-r1.apk -> x86_64/nas'
assert_output 'sync arm64 nas:'
assert_output 'sync x64 nas:'
assert_output 'sync luci all:'
assert_output 'sync apk luci all:'
assert_absent '/istore/'
assert_absent 'route arm64 ipk apps: agentflow_'
assert_absent 'route x64 apk apps: agentflow-'

legacy_source="$tmp/legacy-source"
mkdir -p "$legacy_source"
for arch in arm64 x64; do
    legacy_tree="$tmp/legacy-$arch"
    mkdir -p "$legacy_tree/ipk" "$legacy_tree/apk"
    cp -R "$tmp/fixture-$arch/ipk/nas" "$tmp/fixture-$arch/ipk/nas_luci" "$legacy_tree/ipk/"
    cp -R "$tmp/fixture-$arch/apk/nas" "$tmp/fixture-$arch/apk/nas_luci" "$legacy_tree/apk/"
    (cd "$legacy_tree" && zip -qr "$legacy_source/$arch.zip" .)
done
printf 'export OPENWRT_ACTIONS_RUN_ID=2\n' >"$legacy_source/urls.env"

output="$(
    PATH="$tmp/fake-bin:$PATH" "$importer" \
        --source-dir "$legacy_source" \
        --urls-env "$legacy_source/urls.env" \
        --repo-root "$tmp/repo" \
        --linkease-bins-contract "$tmp/contract.json" \
        --skip-download \
        --dry-run
)"

assert_output 'sync arm64 nas:'
assert_output 'sync x64 nas:'
assert_output 'sync luci all:'
assert_output 'sync apk luci all:'
assert_absent 'route arm64 ipk apps:'
assert_absent 'route arm64 apk apps:'

direct_only="$tmp/direct-only"
mkdir -p "$direct_only"
for arch in arm64 x64; do
    tree="$tmp/direct-$arch"
    mkdir -p "$tree/ipk/apps" "$tree/apk/apps"
    cp "$tmp/fixture-$arch/ipk/apps/agentflow_"*.ipk "$tree/ipk/apps/"
    cp "$tmp/fixture-$arch/apk/apps/agentflow-"*.apk "$tree/apk/apps/"
    (cd "$tree" && zip -qr "$direct_only/$arch.zip" .)
done
printf 'export OPENWRT_ACTIONS_RUN_ID=3\n' >"$direct_only/urls.env"
output="$(
    PATH="$tmp/fake-bin:$PATH" "$importer" \
        --source-dir "$direct_only" \
        --urls-env "$direct_only/urls.env" \
        --repo-root "$tmp/repo" \
        --linkease-bins-contract "$tmp/contract.json" \
        --skip-download \
        --dry-run
)"
assert_output 'no packages eligible for istore-repo; skip branch zip-3'
assert_absent 'prepare branch zip-3'

if PATH="$tmp/fake-bin:$PATH" "$importer" \
    --source-dir "$direct_only" \
    --urls-env "$direct_only/urls.env" \
    --repo-root "$tmp/repo" \
    --linkease-bins-contract "$tmp/missing-contract.json" \
    --skip-download \
    --dry-run >"$tmp/missing-output" 2>&1; then
    echo 'failed: missing contract was accepted' >&2
    exit 1
fi
grep -F 'LinkEase whitelist not readable' "$tmp/missing-output" >/dev/null

symlink_source="$tmp/symlink-source"
mkdir -p "$symlink_source" "$tmp/symlink-tree/ipk/nas"
ln -s /tmp/untrusted "$tmp/symlink-tree/ipk/nas/agentflow_1.0-1_x86_64.ipk"
(cd "$tmp/symlink-tree" && zip -qry "$symlink_source/x64.zip" .)
printf 'export OPENWRT_ACTIONS_RUN_ID=4\n' >"$symlink_source/urls.env"
if PATH="$tmp/fake-bin:$PATH" "$importer" \
    --source-dir "$symlink_source" \
    --urls-env "$symlink_source/urls.env" \
    --repo-root "$tmp/repo" \
    --linkease-bins-contract "$tmp/contract.json" \
    --skip-download \
    --dry-run >"$tmp/symlink-output" 2>&1; then
    echo 'failed: package symlink was accepted' >&2
    exit 1
fi
grep -F 'package symlink is not allowed' "$tmp/symlink-output" >/dev/null

unknown_version="$tmp/unknown-version"
mkdir -p "$unknown_version" "$tmp/unknown-tree/ipk/apps"
printf 'unknown version\n' >"$tmp/unknown-tree/ipk/apps/agentflow_snapshot-1_x86_64.ipk"
(cd "$tmp/unknown-tree" && zip -qr "$unknown_version/x64.zip" .)
printf 'export OPENWRT_ACTIONS_RUN_ID=5\n' >"$unknown_version/urls.env"
if PATH="$tmp/fake-bin:$PATH" "$importer" \
    --source-dir "$unknown_version" \
    --urls-env "$unknown_version/urls.env" \
    --repo-root "$tmp/repo" \
    --linkease-bins-contract "$tmp/contract.json" \
    --skip-download \
    --dry-run >"$tmp/unknown-output" 2>&1; then
    echo 'failed: unknown direct-feed version was accepted' >&2
    exit 1
fi
grep -F 'ambiguous version for direct-feed package agentflow' "$tmp/unknown-output" >/dev/null

git init -q --bare "$tmp/origin.git"
git init -q -b main "$tmp/real-repo"
git -C "$tmp/real-repo" config user.name test
git -C "$tmp/real-repo" config user.email test@example.com
git -C "$tmp/real-repo" remote add origin "$tmp/origin.git"
git -C "$tmp/real-repo" commit -q --allow-empty -m initial
git -C "$tmp/real-repo" push -q -u origin main

"$importer" --source-dir "$tmp" --urls-env "$tmp/urls.env" \
    --repo-root "$tmp/real-repo" --linkease-bins-contract "$tmp/contract.json" \
    --skip-download --no-push >"$tmp/real-output"
git -C "$tmp/real-repo" ls-tree -r --name-only HEAD >"$tmp/committed-files"
grep -F 'bin/packages/x86_64/nas/normal-tool_1.0-1_x86_64.ipk' "$tmp/committed-files" >/dev/null
grep -F 'bin/apks/all/nas_luci/luci-app-normal-1.0-r1.apk' "$tmp/committed-files" >/dev/null
grep -F 'bin/packages/x86_64/nas/legacy-runtime_1.0-1_all.ipk' "$tmp/committed-files" >/dev/null
if grep -E '(^|/)(agentflow|luci-app-agentflow|luci-i18n-agentflow-zh-cn|sunpanel|luci-app-sunpanel)[_-]' "$tmp/committed-files"; then
    echo 'failed: direct-feed package was committed to istore-repo' >&2
    exit 1
fi
if grep -E '(^|/)(Packages|packages\.adb)$' "$tmp/committed-files"; then
    echo 'failed: stale package index was committed to istore-repo' >&2
    exit 1
fi

git -C "$tmp/real-repo" switch -q main
"$importer" --source-dir "$direct_only" --urls-env "$direct_only/urls.env" \
    --repo-root "$tmp/real-repo" --linkease-bins-contract "$tmp/contract.json" \
    --skip-download --no-push >"$tmp/direct-only-output"
[ "$(git -C "$tmp/real-repo" branch --show-current)" = main ]
if git -C "$tmp/real-repo" show-ref --verify --quiet refs/heads/zip-3; then
    echo 'failed: direct-only artifact created a branch' >&2
    exit 1
fi

echo 'ok: OpenWrt artifact routing excludes direct-feed packages in all layouts'
