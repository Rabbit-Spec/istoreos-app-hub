#!/usr/bin/env bash
set -euo pipefail

root_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp_dir="$(mktemp -d)"
trap 'rm -rf "${tmp_dir}"' EXIT

origin="${tmp_dir}/origin.git"
repo="${tmp_dir}/repo"
other="${tmp_dir}/other"
source_dir="${tmp_dir}/artifacts"
run_id=12345

git init -q --bare "${origin}"
git init -q -b main "${repo}"
git -C "${repo}" config user.name test
git -C "${repo}" config user.email test@example.com
git -C "${repo}" remote add origin "${origin}"
printf 'initial\n' >"${repo}/README"
git -C "${repo}" add README
git -C "${repo}" commit -q -m initial
git -C "${repo}" push -q -u origin main

git clone -q -b main "${origin}" "${other}"
git -C "${other}" config user.name test
git -C "${other}" config user.email test@example.com
git -C "${other}" commit -q --allow-empty -m remote-main
git -C "${other}" push -q origin main
git -C "${repo}" fetch -q origin main
git -C "${other}" reset -q --hard HEAD^
git -C "${other}" commit -q --allow-empty -m rewritten-remote-main
git -C "${other}" push -q --force origin main
git -C "${repo}" commit -q --allow-empty -m local-main
local_main="$(git -C "${repo}" rev-parse main)"
remote_main="$(git -C "${other}" rev-parse main)"

mkdir -p "${source_dir}/package/ipk/nas" "${source_dir}/package/apk/nas"
printf 'package\n' >"${source_dir}/package/ipk/nas/example_1.0_x86_64.ipk"
printf 'package\n' >"${source_dir}/package/apk/nas/example-1.0-r1.apk"
(cd "${source_dir}/package" && zip -q -r "${source_dir}/x64.zip" .)
printf 'OPENWRT_ACTIONS_RUN_ID=%s\n' "${run_id}" >"${source_dir}/urls.env"
printf '{"schema_version":1,"apps":{"other":{"arch":["other"],"noarch":[]}}}\n' >"${tmp_dir}/contract.json"

mkdir -p "${tmp_dir}/fake-bin"
cat >"${tmp_dir}/fake-bin/git" <<'EOF'
#!/usr/bin/env bash
if [[ "${1:-}" == add ]]; then
    echo 'simulated interruption before commit' >&2
    exit 1
fi
exec "${REAL_GIT}" "$@"
EOF
chmod +x "${tmp_dir}/fake-bin/git"
if PATH="${tmp_dir}/fake-bin:${PATH}" REAL_GIT="$(command -v git)" \
    "${root_dir}/tools/import-tmp-packages.sh" \
    --source-dir "${source_dir}" \
    --urls-env "${source_dir}/urls.env" \
    --repo-root "${repo}" \
    --linkease-bins-contract "${tmp_dir}/contract.json" \
    --skip-download \
    --no-push >"${tmp_dir}/interrupted-output" 2>&1; then
    echo 'failed: simulated interruption was accepted' >&2
    exit 1
fi
[ "$(git -C "${repo}" branch --show-current)" = "zip-${run_id}" ]
[ "$(git -C "${repo}" rev-parse HEAD)" = "${remote_main}" ]

printf 'unrelated change\n' >"${repo}/README"
if "${root_dir}/tools/import-tmp-packages.sh" \
    --source-dir "${source_dir}" \
    --urls-env "${source_dir}/urls.env" \
    --repo-root "${repo}" \
    --linkease-bins-contract "${tmp_dir}/contract.json" \
    --skip-download \
    --no-push >"${tmp_dir}/unsafe-resume-output" 2>&1; then
    echo 'failed: unrelated tracked change was accepted during resume' >&2
    exit 1
fi
grep -F 'repo has tracked changes outside package directories' \
    "${tmp_dir}/unsafe-resume-output" >/dev/null
git -C "${repo}" restore README

"${root_dir}/tools/import-tmp-packages.sh" \
    --source-dir "${source_dir}" \
    --urls-env "${source_dir}/urls.env" \
    --repo-root "${repo}" \
    --linkease-bins-contract "${tmp_dir}/contract.json" \
    --skip-download \
    --no-push >"${tmp_dir}/import-output"

grep -F "resume interrupted import on zip-${run_id}" "${tmp_dir}/import-output" >/dev/null
[ "$(git -C "${repo}" rev-parse main)" = "${local_main}" ]
[ "$(git -C "${repo}" rev-parse "refs/remotes/origin/main")" = "${remote_main}" ]
[ "$(git -C "${repo}" rev-parse "zip-${run_id}^")" = "${remote_main}" ]
[ "$(git -C "${repo}" branch --show-current)" = "zip-${run_id}" ]
git -C "${repo}" ls-tree -r --name-only "zip-${run_id}" | \
    grep -Fx 'bin/packages/x86_64/nas/example_1.0_x86_64.ipk' >/dev/null

git clone -q -b main "${origin}" "${tmp_dir}/sparse-repo"
git -C "${tmp_dir}/sparse-repo" sparse-checkout set keep
if "${root_dir}/tools/import-tmp-packages.sh" \
    --source-dir "${source_dir}" \
    --urls-env "${source_dir}/urls.env" \
    --repo-root "${tmp_dir}/sparse-repo" \
    --linkease-bins-contract "${tmp_dir}/contract.json" \
    --run-id 54321 \
    --skip-download \
    --no-push >"${tmp_dir}/sparse-output" 2>&1; then
    echo 'failed: sparse checkout was accepted' >&2
    exit 1
fi
grep -F 'repo uses sparse checkout' "${tmp_dir}/sparse-output" >/dev/null
[ "$(git -C "${tmp_dir}/sparse-repo" branch --show-current)" = main ]

echo 'ok: full-checkout import resumes after interruption on a diverged main'
