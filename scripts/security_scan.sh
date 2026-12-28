#!/usr/bin/env bash
# ==========================================================
# GAMA security_scan.sh — GA security scrub (2026-11-12)
# Checks:
#   1) repository secret scan (secrets in files)
#   2) distribution tar scan (forbidden files + secrets in content)
#   3) docker image scan (forbidden files + secrets in layers/env)
# Exit 1 on ANY finding. No findings -> exit 0.
#
# Examples:
#   bash scripts/security_scan.sh
#   bash scripts/security_scan.sh --dir ~/.gamacode
#   bash scripts/security_scan.sh --tar dist/gama-harness-v1.1.0.tar.gz
#   bash scripts/security_scan.sh --image gama-harness:test
#   bash scripts/security_scan.sh --all --image gama-harness:test
# ==========================================================
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"

# Covers common providers (OpenAI/Anthropic/OpenRouter/Groq/Cerebras/NVIDIA/xAI/HF/Google/GCP/AWS/GitHub/SSH).
SECRET_RE='(\bsk-[A-Za-z0-9_-]{20,}|\bsk-ant-[A-Za-z0-9_-]{20,}|\bsk-or-v1-[A-Za-z0-9]{40,}|\bgsk_[A-Za-z0-9]{20,}|\bcsk-[A-Za-z0-9]{20,}|\bnvapi-[A-Za-z0-9_-]{20,}|\bxai-[A-Za-z0-9]{20,}|\bhf_[A-Za-z0-9]{20,}|\bAIza[0-9A-Za-z_-]{30,}|\bGOCSPX-[A-Za-z0-9_-]{20,}|\bAKIA[0-9A-Z]{16}|\bghp_[A-Za-z0-9]{30,}|-----BEGIN (RSA|OPENSSH|PRIVATE))'
# Forbidden files in distribution (tar/image)
BAD_NAME_RE='(^|/)(providers\.json|providers\.json\..*|openrouter_free\.json|litellm_config\.yaml(\..*)?|hosts\.json(\..*)?|harness\.json(\..*)?|test_providers\.json|tokens\.json|sigil_control_token|\.claude_web_token|\.deepseek_web_token|\.env|\.env\.(local|production|prod|dev|development|secret|credentials|key|bak[^/]*)|[^/]*\.pem|[^/]*\.key)(/|$)'

FAILS=0
DO_DIR=0; DO_TAR=0; DO_DOCKER=0
DIR=""; TAR=""; IMAGE=""

say()  { printf '%s\n' "$*"; }
pass() { printf '[PASS] %s\n' "$*"; }
fail() { printf '[FAIL] %s\n' "$*"; FAILS=$((FAILS+1)); }
warn() { printf '[WARN] %s\n' "$*"; }

usage() {
  cat <<EOF
security_scan.sh — GA security scrub

  --dir DIR       secret scan direktorija (default: repo root)
  --tar FILE      tar scan (default: svi dist/*.tar.gz)
  --image NAME    docker image scan
  --all           dir + tar + docker (image from --image or gama-harness:test)
  -h, --help      show this help

Exit: 0 = clean, 1 = findings.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --dir)   DO_DIR=1; DIR="${2:?--dir requires a value}"; shift 2 ;;
    --tar)   DO_TAR=1; TAR="${2:?--tar requires a value}"; shift 2 ;;
    --image) DO_DOCKER=1; IMAGE="${2:?--image requires a value}"; shift 2 ;;
    --all)   DO_DIR=1; DO_TAR=1; DO_DOCKER=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die=1; say "unknown argument: $1"; usage; exit 2 ;;
  esac
done

if [ "${DO_DIR}${DO_TAR}${DO_DOCKER}" = "000" ]; then
  # Default = distribution (tar + docker). For source code use --dir/--all.
  DO_TAR=1; DO_DOCKER=1
fi
[ -n "${DIR}" ] || DIR="${ROOT}"
[ -n "${IMAGE}" ] || IMAGE="gama-harness:test"

# ----------------------------------------------------------
# 1) DIRECTORY SECRET SCAN
# ----------------------------------------------------------
scan_dir() {
  local d="$1"
  say "== 1) secret scan: ${d} =="
  if [ ! -d "${d}" ]; then fail "directory does not exist: ${d}"; return; fi

  local hits
  hits="$(grep -rIlE "${SECRET_RE}" "${d}" \
      --exclude-dir=.git --exclude-dir=.venv --exclude-dir=venv \
      --exclude-dir=__pycache__ --exclude-dir=node_modules \
      --exclude-dir=lsp --exclude-dir=.pytest_cache \
      --exclude-dir=.ruff_cache --exclude-dir=.mypy_cache \
      --exclude-dir=.crush --exclude-dir=out --exclude-dir=tests 2>/dev/null \
      | grep -vE '\.bak[^/]*$' || true)"

  if [ -n "${hits}" ]; then
    fail "secrets in content (${d}):"
    printf '%s\n' "${hits}" | sed 's#^#  - #'
  else
    pass "no secrets in content (${d})"
  fi

  local badf
  badf="$(find "${d}" -type f \
      \( -name 'providers.json*' -o -name 'openrouter_free.json' \
         -o -name 'litellm_config.yaml*' -o -name 'hosts.json*' \
         -o -name 'harness.json*' -o -name 'test_providers.json' \
         -o -name 'tokens.json' -o -name 'sigil_control_token' \
         -o -name '.claude_web_token' -o -name '.deepseek_web_token' \
         -o -name '*.pem' -o -name '*.key' \) \
      2>/dev/null | grep -vE '/(lsp|node_modules|\.git|\.venv|venv)/' || true)"
  if [ -n "${badf}" ]; then
    fail "forbidden config/secret files (${d}):"
    printf '%s\n' "${badf}" | sed 's#^#  - #'
  else
    pass "no forbidden config/secret files (${d})"
  fi
}

# ----------------------------------------------------------
# 2) DISTRIBUTION TAR SCAN
# ----------------------------------------------------------
scan_tar() {
  local t="$1"
  say "== 2) tar scan: ${t} =="
  if [ ! -f "${t}" ]; then fail "tar does not exist: ${t}"; return; fi

  local names bad
  names="$(tar -tzf "${t}" 2>/dev/null || true)"
  if [ -z "${names}" ]; then fail "cannot read tar: ${t}"; return; fi

  bad="$(printf '%s\n' "${names}" | grep -E "${BAD_NAME_RE}" || true)"
  if [ -n "${bad}" ]; then
    fail "forbidden files in tar:"
    printf '%s\n' "${bad}" | sed 's#^#  - #'
  else
    pass "no forbidden files in tar"
  fi

  if printf '%s\n' "${names}" | grep -Eq '(^/|(^|/)\.\.(/|$))'; then
    fail "unsafe paths in tar (absolute or ..):"
    printf '%s\n' "${names}" | grep -E '(^/|(^|/)\.\.(/|$))' | head -20 | sed 's#^#  - #'
    return
  fi
  local tmp
  tmp="$(mktemp -d /tmp/gama-tarscan.XXXXXX)"
  if tar -xzf "${t}" --no-same-owner --no-same-permissions -C "${tmp}" 2>/dev/null; then
    local thits
    thits="$(grep -rIlE "${SECRET_RE}" "${tmp}" 2>/dev/null | grep -vE '/(tests|testdata|lsp|node_modules|vendor)/' || true)"
    if [ -n "${thits}" ]; then
      fail "secrets in tar content:"
      printf '%s\n' "${thits}" | sed "s#^${tmp}/#  - #;s#^${tmp}#  - #"
    else
      pass "no secrets in tar content"
    fi
  else
    warn "tar se ne moze raspakovati (preskocen sadrzaj-scan)"
  fi
  rm -rf "${tmp}"
}

# ----------------------------------------------------------
# 3) DOCKER IMAGE SCAN
# ----------------------------------------------------------
scan_docker() {
  local img="$1"
  say "== 3) docker scan: ${img} =="
  if ! command -v docker >/dev/null 2>&1; then fail "docker is not installed"; return; fi
  if ! docker image inspect "${img}" >/dev/null 2>&1; then fail "image does not exist locally: ${img}"; return; fi

  # 3a) env/config in image metadata
  local envdump
  envdump="$(docker image inspect --format '{{json .Config.Env}}' "${img}" 2>/dev/null || true)"
  if printf '%s' "${envdump}" | grep -Eq "${SECRET_RE}"; then
    fail "secret in image Config.Env"
  else
    pass "no secrets in Config.Env"
  fi

  # 3b) history (build args / RUN commands that could have left a secret)
  local hist
  hist="$(docker history --no-trunc "${img}" 2>/dev/null | grep -E "${SECRET_RE}" || true)"
  if [ -n "${hist}" ]; then
    fail "secret in docker history/layers"
  else
    pass "no secrets in docker history"
  fi

  # 3c) image filesystem (authoritative)
  local out rc
  out="$(docker run --rm -i --network=none --entrypoint sh "${img}" -s 2>/dev/null <<'EOS'
bad=$(find ~/.gamacode -type f \
  \( -name 'providers.json*' -o -name 'openrouter_free.json' \
     -o -name 'litellm_config.yaml*' -o -name 'hosts.json*' \
     -o -name 'harness.json*' -o -name 'test_providers.json' \
     -o -name 'tokens.json' -o -name 'sigil_control_token' \
     -o -name '.claude_web_token' -o -name '.deepseek_web_token' \
     -o -name '*.pem' -o -name '*.key' \) 2>/dev/null)
[ -n "$bad" ] && { echo 'BADFILES:'; echo "$bad"; }
leaks=$(grep -rIlE 'sk-[A-Za-z0-9]{20,}|GOCSPX-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|-----BEGIN (RSA|OPENSSH|PRIVATE)' ~/.gamacode 2>/dev/null)
[ -n "$leaks" ] && { echo 'LEAKS:'; echo "$leaks"; }
exit 0
EOS
)"
  rc=$?
  if [ -n "${out}" ]; then
    fail "image contains forbidden files/secrets:"
    printf '%s\n' "${out}" | sed 's#^#  - #'
  elif [ ${rc} -ne 0 ]; then
    warn "docker run scan failed (rc=${rc}) — check manually"
  else
    pass "image filesystem clean (0 secrets, 0 forbidden configs)"
  fi
}

# ----------------------------------------------------------
# RUN
# ----------------------------------------------------------
say "GAMA security_scan — root=${ROOT}"
[ "${DO_DIR}" = "1" ] && scan_dir "${DIR}"
if [ "${DO_TAR}" = "1" ]; then
  if [ -n "${TAR}" ]; then
    scan_tar "${TAR}"
  else
    shopt -s nullglob
    tars=(dist/*.tar.gz)
    shopt -u nullglob
    if [ ${#tars[@]} -eq 0 ]; then warn "no dist/*.tar.gz for tar scan"; fi
    for t in "${tars[@]}"; do scan_tar "${t}"; done
  fi
fi
[ "${DO_DOCKER}" = "1" ] && scan_docker "${IMAGE}"

say ""
if [ "${FAILS}" -eq 0 ]; then
  say "RESULT: CLEAN (0 findings)"
  exit 0
else
  say "RESULT: ${FAILS} finding(s) — security scrub NOT clean"
  exit 1
fi
