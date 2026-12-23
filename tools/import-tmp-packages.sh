#!/usr/bin/env bash
set -euo pipefail

source_dir="${TARGET_TMP:-}"
source_dir_set=0
repo_root="${ISTORE_REPO:-}"
linkease_bins_contract="${LINKEASE_BINS_CONTRACT:-}"
urls_env=""
download_env="${OPENWRT_ARTIFACT_ENV:-}"
run_id="${OPENWRT_ACTIONS_RUN_ID:-}"
branch_name=""
dry_run=0
skip_download=0
push_branch=1

usage() {
    cat <<'USAGE'
Usage: import-tmp-packages.sh [options] [SOURCE_DIR]

Download available arm64.zip and x64.zip archives from urls.env, import their ipk/apk packages
into an istore-repo branch, commit the changes, and push the branch.

If SOURCE_DIR is omitted, TARGET_TMP is required.

Required environment or options:
  TARGET_TMP     Directory containing urls.env and receiving downloaded zips
  ISTORE_REPO    istore-repo checkout
  OPENWRT_ARTIFACT_ENV  Optional environment file loaded before downloads

urls.env variables:
  OPENWRT_ACTIONS_RUN_ID
  ARM64_DOWNLOAD_URL  Optional
  X64_DOWNLOAD_URL    Optional

Options:
  --source-dir DIR   Directory containing urls.env and downloaded zips.
  --urls-env FILE    Env file to source. Defaults to SOURCE_DIR/urls.env.
  --download-env FILE  Environment file to source before downloads.
  --repo-root DIR    Repository root to receive bin/packages and bin/apks.
  --linkease-bins-contract FILE  Whitelist from linkease-bins-git; defaults to
                     the sibling of the istore-repo checkout.
  --run-id ID        Override OPENWRT_ACTIONS_RUN_ID.
  --branch NAME      Override branch name. Defaults to zip-RUN_ID.
  --skip-download    Use existing arm64.zip and/or x64.zip.
  --no-push          Commit locally but do not push.
  --dry-run          Print actions without downloading, writing, committing, or pushing.
  -h, --help         Show this help.
USAGE
}

die() {
    echo "error: $*" >&2
    exit 1
}

require_cmd() {
    command -v "$1" >/dev/null 2>&1 || die "required command not found: $1"
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --source-dir)
            [ "$#" -ge 2 ] || die "missing value for --source-dir"
            [ "${source_dir_set}" -eq 0 ] || die "source directory specified more than once"
            source_dir="$2"
            source_dir_set=1
            shift 2
            ;;
        --urls-env)
            [ "$#" -ge 2 ] || die "missing value for --urls-env"
            urls_env="$2"
            shift 2
            ;;
        --download-env)
            [ "$#" -ge 2 ] || die "missing value for --download-env"
            download_env="$2"
            shift 2
            ;;
        --repo-root)
            [ "$#" -ge 2 ] || die "missing value for --repo-root"
            repo_root="$2"
            shift 2
            ;;
        --linkease-bins-contract)
            [ "$#" -ge 2 ] || die "missing value for --linkease-bins-contract"
            linkease_bins_contract="$2"
            shift 2
            ;;
        --run-id)
            [ "$#" -ge 2 ] || die "missing value for --run-id"
            run_id="$2"
            shift 2
            ;;
        --branch)
            [ "$#" -ge 2 ] || die "missing value for --branch"
            branch_name="$2"
            shift 2
            ;;
        --skip-download)
            skip_download=1
            shift
            ;;
        --no-push)
            push_branch=0
            shift
            ;;
        --dry-run)
            dry_run=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            while [ "$#" -gt 0 ]; do
                [ "${source_dir_set}" -eq 0 ] || die "source directory specified more than once"
                source_dir="$1"
                source_dir_set=1
                shift
            done
            ;;
        -*)
            echo "unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
        *)
            [ "${source_dir_set}" -eq 0 ] || die "source directory specified more than once"
            source_dir="$1"
            source_dir_set=1
            shift
            ;;
    esac
done

require_cmd unzip
require_cmd rsync
require_cmd mktemp
require_cmd git
require_cmd python3

[ -n "${repo_root}" ] || repo_root="$(git rev-parse --show-toplevel)"
[ -n "${source_dir}" ] || die "TARGET_TMP or --source-dir is required"
[ -d "${source_dir}" ] || die "source directory not found: ${source_dir}"
[ -d "${repo_root}" ] || die "repo root not found: ${repo_root}"

source_dir="$(cd "${source_dir}" && pwd)"
repo_root="$(cd "${repo_root}" && pwd)"
[ -n "${linkease_bins_contract}" ] || \
    linkease_bins_contract="$(dirname "${repo_root}")/linkease-bins-git/contract.json"

if [ -n "${download_env}" ]; then
    [ -f "${download_env}" ] || die "download environment not found: ${download_env}"
    set +u
    # shellcheck source=/dev/null
    source "${download_env}"
    set -u
    echo "download environment: ${download_env}"
fi

[ -n "${urls_env}" ] || urls_env="${source_dir}/urls.env"
[ -f "${urls_env}" ] || die "urls env file not found: ${urls_env}"

set +u
# shellcheck source=/dev/null
source "${urls_env}"
set -u

[ -n "${run_id}" ] || run_id="${OPENWRT_ACTIONS_RUN_ID:-}"
[ -n "${run_id}" ] || die "OPENWRT_ACTIONS_RUN_ID is required"
case "${run_id}" in
    *[!0-9]*) die "run id must be numeric: ${run_id}" ;;
esac

[ -n "${branch_name}" ] || branch_name="zip-${run_id}"
case "${branch_name}" in
    *[!A-Za-z0-9._/-]*) die "invalid branch name: ${branch_name}" ;;
esac

completed_commit_subject="chore: import OpenWrt artifacts ${run_id}"

ensure_branch_fetch_refspec() {
    local branch_refspec="refs/heads/${branch_name}:refs/remotes/origin/${branch_name}"
    local refspec

    while IFS= read -r refspec; do
        case "${refspec#+}" in
            "${branch_refspec}"|'refs/heads/*:refs/remotes/origin/*')
                return
                ;;
        esac
    done < <(git -C "${repo_root}" config --get-all remote.origin.fetch || true)

    git -C "${repo_root}" config --add remote.origin.fetch "+${branch_refspec}" || \
        die "failed to configure fetching for origin/${branch_name}"
}

check_completed_import() {
    local local_ref="refs/heads/${branch_name}"
    local remote_ref="refs/remotes/origin/${branch_name}"
    local local_oid
    local remote_oid
    local remote_status
    local remote_subject

    if git -C "${repo_root}" ls-remote --exit-code --heads origin "refs/heads/${branch_name}" >/dev/null; then
        ensure_branch_fetch_refspec
        git -C "${repo_root}" fetch --quiet origin "+refs/heads/${branch_name}:${remote_ref}" || \
            die "failed to fetch remote branch: ${branch_name}"
        remote_subject="$(git -C "${repo_root}" log -1 --format=%s "${remote_ref}")" || \
            die "failed to inspect remote branch: ${branch_name}"
        if [ "${remote_subject}" != "${completed_commit_subject}" ]; then
            die "remote branch ${branch_name} exists but does not belong to artifact run ${run_id}"
        fi

        remote_oid="$(git -C "${repo_root}" rev-parse "${remote_ref}")" || \
            die "failed to resolve remote branch: ${branch_name}"
        if git -C "${repo_root}" show-ref --verify --quiet "${local_ref}"; then
            local_oid="$(git -C "${repo_root}" rev-parse "${local_ref}")" || \
                die "failed to resolve local branch: ${branch_name}"
            if [ "${local_oid}" != "${remote_oid}" ]; then
                die "local branch ${branch_name} differs from origin/${branch_name}; refusing to overwrite it"
            fi
            git -C "${repo_root}" branch --set-upstream-to="origin/${branch_name}" "${branch_name}" >/dev/null || \
                die "failed to configure tracking for local branch: ${branch_name}"
        else
            git -C "${repo_root}" branch --track "${branch_name}" "origin/${branch_name}" >/dev/null || \
                die "failed to create local tracking branch: ${branch_name}"
            echo "created local branch ${branch_name} tracking origin/${branch_name}"
        fi

        echo "artifact run ${run_id} is already imported on remote branch ${branch_name}"
        return 0
    else
        remote_status=$?
        [ "${remote_status}" -eq 2 ] || die "failed to query remote branch: ${branch_name}"
    fi

    return 1
}

if check_completed_import; then
    exit 0
fi

[ -r "${linkease_bins_contract}" ] || die "LinkEase whitelist not readable: ${linkease_bins_contract}"
contract_names="$(python3 - "${linkease_bins_contract}" <<'PY'
import json
import re
import sys

with open(sys.argv[1], encoding="utf-8") as source:
    contract = json.load(source)
if contract.get("schema_version") != 1 or not isinstance(contract.get("apps"), dict):
    raise ValueError("invalid LinkEase contract schema")
names = set()
for routes in contract["apps"].values():
    if not isinstance(routes, dict):
        raise ValueError("invalid LinkEase contract routes")
    for route in ("arch", "noarch"):
        packages = routes.get(route)
        if not isinstance(packages, list):
            raise ValueError("invalid LinkEase contract package list")
        for name in packages:
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+_.-]*", name):
                raise ValueError("invalid LinkEase package name")
            if name in names:
                raise ValueError("duplicate LinkEase package name: " + name)
            names.add(name)
if not names:
    raise ValueError("empty LinkEase package whitelist")
print("\n".join(sorted(names)))
PY
)" || die "failed to load LinkEase whitelist: ${linkease_bins_contract}"
mapfile -t direct_package_names <<< "${contract_names}"
echo "exclude ${#direct_package_names[@]} direct-feed package names from ${linkease_bins_contract}"

direct_package_name() {
    local basename="$1"
    local kind="$2"
    local name

    for name in "${direct_package_names[@]}"; do
        if { [ "${kind}" = ipk ] && \
             { [[ "${basename}" == "${name}"_[0-9]*_*.ipk ]] ||
               [[ "${basename}" == "${name}"_git-[0-9]*_*.ipk ]] ||
               [[ "${basename}" == "${name}"_v[0-9]*_*.ipk ]]; }; } || \
           { [ "${kind}" = apk ] && \
             { [[ "${basename}" == "${name}"-[0-9]*.apk ]] ||
               [[ "${basename}" == "${name}"-git-[0-9]*.apk ]] ||
               [[ "${basename}" == "${name}"-v[0-9]*.apk ]]; }; }; then
            printf '%s\n' "${name}"
            return 0
        fi
    done
    return 1
}

ambiguous_direct_package_name() {
    local basename="$1"
    local kind="$2"
    local name

    for name in "${direct_package_names[@]}"; do
        if { [ "${kind}" = ipk ] && [[ "${basename}" == "${name}"_*_*.ipk ]]; } || \
           { [ "${kind}" = apk ] && [[ "${basename}" == "${name}"-*.apk ]]; }; then
            printf '%s\n' "${name}"
            return 0
        fi
    done
    return 1
}

arm_zip="${source_dir}/arm64.zip"
x64_zip="${source_dir}/x64.zip"

download_archive() {
    local url="$1"
    local dest="$2"
    local label="$3"

    if [ -z "${url}" ]; then
        echo "skip ${label}: download URL not set"
        rm -f "${dest}" "${dest}.tmp"
        return
    fi

    if [ "${dry_run}" -eq 1 ]; then
        echo "download ${label}: ${#url} byte URL -> ${dest}"
        return
    fi

    echo "download ${label}: ${dest}"
    curl --fail --location --retry 3 --retry-delay 2 --output "${dest}.tmp" "${url}"
    mv -f "${dest}.tmp" "${dest}"
}

if [ "${skip_download}" -eq 0 ]; then
    require_cmd curl
    download_archive "${ARM64_DOWNLOAD_URL:-}" "${arm_zip}" "arm64"
    download_archive "${X64_DOWNLOAD_URL:-}" "${x64_zip}" "x64"
fi

have_arm64=0
have_x64=0
if [ "${dry_run}" -eq 0 ]; then
    if [ -f "${arm_zip}" ]; then
        have_arm64=1
    fi
    if [ -f "${x64_zip}" ]; then
        have_x64=1
    fi
    [ "${have_arm64}" -eq 1 ] || [ "${have_x64}" -eq 1 ] || die "no archives available to import"
else
    if [ -n "${ARM64_DOWNLOAD_URL:-}" ] || { [ "${skip_download}" -eq 1 ] && [ -f "${arm_zip}" ]; }; then
        have_arm64=1
    fi
    if [ -n "${X64_DOWNLOAD_URL:-}" ] || { [ "${skip_download}" -eq 1 ] && [ -f "${x64_zip}" ]; }; then
        have_x64=1
    fi
    [ "${have_arm64}" -eq 1 ] || [ "${have_x64}" -eq 1 ] || die "no archives available to import"
fi

tmpdir="$(mktemp -d)"
trap 'rm -rf "${tmpdir}"' EXIT

extract_archive() {
    local archive="$1"
    local target="$2"

    mkdir -p "${target}"
    if [ "${dry_run}" -eq 1 ]; then
        echo "extract ${archive} -> ${target}"
    fi
    unzip -q "${archive}" -d "${target}"
}

sync_dir() {
    local src="$1"
    local dest="$2"
    local label="$3"
    local -a rsync_args=(-a --ignore-existing --itemize-changes
        --include='*/' --include='*.ipk' --include='*.apk' --exclude='*')

    if [ "${dry_run}" -eq 1 ]; then
        rsync_args+=(--dry-run)
    fi

    if [ ! -d "${src}" ]; then
        echo "skip ${label}: source directory not found: ${src}"
        return
    fi

    mkdir -p "${dest}"
    echo "sync ${label}: ${src}/ -> ${dest}/"
    rsync "${rsync_args[@]}" "${src}/" "${dest}/"
}

merge_luci_dir() {
    local src="$1"
    local dest="$2"
    local label="$3"

    if [ ! -d "${src}" ]; then
        echo "skip ${label}: source directory not found: ${src}"
        return
    fi

    mkdir -p "${dest}"
    while IFS= read -r -d '' file; do
        local rel="${file#"${src}/"}"
        local target="${dest}/${rel}"

        if [ -e "${target}" ]; then
            if ! cmp -s "${file}" "${target}"; then
                echo "conflicting luci package content: ${rel}" >&2
                echo "  existing: ${target}" >&2
                echo "  incoming: ${file}" >&2
                exit 1
            fi
            continue
        fi

        mkdir -p "$(dirname "${target}")"
        cp -p "${file}" "${target}"
    done < <(find "${src}" -type f -print0)
}

copy_package_file() {
    local file="$1"
    local dest="$2"
    local target="${dest}/$(basename "${file}")"

    mkdir -p "${dest}"
    if [ -e "${target}" ]; then
        if ! cmp -s "${file}" "${target}"; then
            echo "conflicting package content: $(basename "${file}")" >&2
            echo "  existing: ${target}" >&2
            echo "  incoming: ${file}" >&2
            exit 1
        fi
        return
    fi

    cp -p "${file}" "${target}"
}

route_ipk_apps() {
    local src="$1"
    local all_dest="$2"
    local arch_dest="$3"
    local label="$4"
    local arch_label="$5"
    local file
    local basename

    [ -d "${src}" ] || return 0

    while IFS= read -r -d '' file; do
        basename="$(basename "${file}")"
        case "${basename}" in
            *_all.ipk)
                echo "route ${label}: ${basename} -> all/nas_luci"
                copy_package_file "${file}" "${all_dest}"
                ;;
            *)
                echo "route ${label}: ${basename} -> ${arch_label}/nas"
                copy_package_file "${file}" "${arch_dest}"
                ;;
        esac
    done < <(find "${src}" -maxdepth 1 -type f -name '*.ipk' -print0)
}

apk_class_from_ipks() {
    local apk_basename="$1"
    local ipk_src="$2"
    local file
    local ipk_basename
    local package_name
    local best_length=0
    local best_class=""

    [ -d "${ipk_src}" ] || return 0

    while IFS= read -r -d '' file; do
        ipk_basename="$(basename "${file}")"
        package_name="${ipk_basename%%_*}"
        case "${apk_basename}" in
            "${package_name}"-*.apk)
                if [ "${#package_name}" -gt "${best_length}" ]; then
                    best_length="${#package_name}"
                    case "${ipk_basename}" in
                        *_all.ipk) best_class="all" ;;
                        *) best_class="arch" ;;
                    esac
                fi
                ;;
        esac
    done < <(find "${ipk_src}" -maxdepth 1 -type f -name '*.ipk' -print0)

    if [ -n "${best_class}" ]; then
        printf '%s\n' "${best_class}"
    fi
    return 0
}

route_apk_apps() {
    local src="$1"
    local other_src="$2"
    local ipk_src="$3"
    local all_dest="$4"
    local arch_dest="$5"
    local label="$6"
    local arch_label="$7"
    local file
    local basename
    local package_class
    local counterpart

    [ -d "${src}" ] || return 0

    while IFS= read -r -d '' file; do
        basename="$(basename "${file}")"
        package_class="$(apk_class_from_ipks "${basename}" "${ipk_src}")"

        if [ -z "${package_class}" ] && [ -n "${other_src}" ]; then
            counterpart="${other_src}/${basename}"
            if [ -f "${counterpart}" ] && cmp -s "${file}" "${counterpart}"; then
                package_class="all"
            fi
        fi

        if [ "${package_class}" = "all" ]; then
            echo "route ${label}: ${basename} -> all/nas_luci"
            copy_package_file "${file}" "${all_dest}"
        else
            if [ -z "${package_class}" ]; then
                echo "warning: cannot determine architecture for ${label}: ${basename}; keep in ${arch_label}/nas" >&2
            fi
            echo "route ${label}: ${basename} -> ${arch_label}/nas"
            copy_package_file "${file}" "${arch_dest}"
        fi
    done < <(find "${src}" -maxdepth 1 -type f -name '*.apk' -print0)
}

prepare_branch() {
    cd "${repo_root}"

    [ "$(git config --bool core.sparseCheckout || true)" != true ] || \
        die "repo uses sparse checkout; run git sparse-checkout disable before importing"

    echo "prepare branch ${branch_name} from origin/main"
    if git ls-remote --exit-code --heads origin "refs/heads/${branch_name}" >/dev/null 2>&1; then
        die "remote branch already exists: ${branch_name}"
    fi

    if git show-ref --verify --quiet "refs/heads/${branch_name}"; then
        [ "$(git branch --show-current)" = "${branch_name}" ] || \
            die "local branch already exists: ${branch_name}"
        [ -z "$(git status --short --untracked-files=no -- . ':(exclude)bin/packages' ':(exclude)bin/apks')" ] || \
            die "repo has tracked changes outside package directories"
        git fetch origin main
        [ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || \
            die "local branch ${branch_name} is not at origin/main; refusing to resume"
        echo "resume interrupted import on ${branch_name}"
        return
    fi

    [ -z "$(git status --short --untracked-files=no)" ] || die "repo has tracked changes"
    [ -z "$(git status --short --untracked-files=all -- bin/packages bin/apks)" ] || die "package directories have uncommitted changes"

    git fetch origin main
    git switch -c "${branch_name}" origin/main
}

finish_branch() {
    cd "${repo_root}"

    git add bin/packages bin/apks
    if git diff --cached --quiet; then
        echo "no package changes to commit"
        return
    fi

    git commit -m "${completed_commit_subject}"
    if [ "${push_branch}" -eq 1 ]; then
        git push -u origin "${branch_name}"
    else
        echo "skip push: --no-push"
    fi
}

arm_dir="${tmpdir}/arm64"
x64_dir="${tmpdir}/x64"

if [ "${have_arm64}" -eq 1 ]; then
    extract_archive "${arm_zip}" "${arm_dir}"
else
    echo "skip arm64: archive not available"
fi
if [ "${have_x64}" -eq 1 ]; then
    extract_archive "${x64_zip}" "${x64_dir}"
else
    echo "skip x64: archive not available"
fi

eligible_packages=0
for archive_dir in "${arm_dir}" "${x64_dir}"; do
    for kind in ipk apk; do
        for layout in apps nas nas_luci; do
            package_dir="${archive_dir}/${kind}/${layout}"
            [ -d "${package_dir}" ] || continue
            while IFS= read -r -d '' file; do
                [ ! -L "${file}" ] || die "package symlink is not allowed: ${file#"${tmpdir}/"}"
                if package_name="$(direct_package_name "$(basename "${file}")" "${kind}")"; then
                    echo "skip direct-feed package: ${file#"${tmpdir}/"} (${package_name})"
                    rm -f -- "${file}"
                elif package_name="$(ambiguous_direct_package_name "$(basename "${file}")" "${kind}")"; then
                    die "ambiguous version for direct-feed package ${package_name}: ${file#"${tmpdir}/"}"
                else
                    eligible_packages=$((eligible_packages + 1))
                fi
            done < <(find "${package_dir}" \( -type f -o -type l \) -name "*.${kind}" -print0)
        done
    done
done

if [ "${eligible_packages}" -eq 0 ]; then
    echo "no packages eligible for istore-repo; skip branch ${branch_name}"
    exit 0
fi

if [ "${dry_run}" -eq 0 ]; then
    prepare_branch
else
    echo "dry-run: skip git branch creation for ${branch_name}"
fi

all_luci_dir="${tmpdir}/all_nas_luci"
merge_luci_dir "${arm_dir}/ipk/nas_luci" "${all_luci_dir}" "arm64 luci all"
merge_luci_dir "${x64_dir}/ipk/nas_luci" "${all_luci_dir}" "x64 luci all"

arm_apps_ipk_dir="${tmpdir}/arm_apps_ipk_nas"
x64_apps_ipk_dir="${tmpdir}/x64_apps_ipk_nas"
route_ipk_apps "${arm_dir}/ipk/apps" "${all_luci_dir}" "${arm_apps_ipk_dir}" \
    "arm64 ipk apps" "aarch64_cortex-a53"
route_ipk_apps "${x64_dir}/ipk/apps" "${all_luci_dir}" "${x64_apps_ipk_dir}" \
    "x64 ipk apps" "x86_64"

all_apk_luci_dir="${tmpdir}/all_apk_nas_luci"
merge_luci_dir "${arm_dir}/apk/nas_luci" "${all_apk_luci_dir}" "arm64 apk luci all"
merge_luci_dir "${x64_dir}/apk/nas_luci" "${all_apk_luci_dir}" "x64 apk luci all"

arm_apps_apk_dir="${tmpdir}/arm_apps_apk_nas"
x64_apps_apk_dir="${tmpdir}/x64_apps_apk_nas"
route_apk_apps "${arm_dir}/apk/apps" "${x64_dir}/apk/apps" "${arm_dir}/ipk/apps" \
    "${all_apk_luci_dir}" "${arm_apps_apk_dir}" "arm64 apk apps" "aarch64_generic"
route_apk_apps "${x64_dir}/apk/apps" "${arm_dir}/apk/apps" "${x64_dir}/ipk/apps" \
    "${all_apk_luci_dir}" "${x64_apps_apk_dir}" "x64 apk apps" "x86_64"

sync_dir "${all_luci_dir}" "${repo_root}/bin/packages/all/nas_luci" "luci all"
sync_dir "${arm_apps_ipk_dir}" "${repo_root}/bin/packages/aarch64_cortex-a53/nas" "arm64 apps nas"
sync_dir "${x64_apps_ipk_dir}" "${repo_root}/bin/packages/x86_64/nas" "x64 apps nas"
sync_dir "${arm_dir}/ipk/nas" "${repo_root}/bin/packages/aarch64_cortex-a53/nas" "arm64 nas"
sync_dir "${x64_dir}/ipk/nas" "${repo_root}/bin/packages/x86_64/nas" "x64 nas"

sync_dir "${all_apk_luci_dir}" "${repo_root}/bin/apks/all/nas_luci" "apk luci all"
sync_dir "${arm_apps_apk_dir}" "${repo_root}/bin/apks/aarch64_generic/nas" "arm64 apk apps nas"
sync_dir "${x64_apps_apk_dir}" "${repo_root}/bin/apks/x86_64/nas" "x64 apk apps nas"
sync_dir "${arm_dir}/apk/nas" "${repo_root}/bin/apks/aarch64_generic/nas" "arm64 apk nas"
sync_dir "${x64_dir}/apk/nas" "${repo_root}/bin/apks/x86_64/nas" "x64 apk nas"

if [ "${dry_run}" -eq 0 ]; then
    finish_branch
else
    echo "dry-run: skip git commit and push"
fi
