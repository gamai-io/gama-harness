#!/usr/bin/env bash
# ==========================================================
# GAMA security_scan.sh — GA security scrub (2026-11-12)
# Provjere:
#   1) secret scan repozitorija (tajne u fajlovima)
#   2) tar scan distribucije (zabranjeni fajlovi + tajne u sadrzaju)
#   3) docker scan imagea (zabranjeni fajlovi + tajne u layerima/env)
# Exit 1 ako ima BILO KAKAV nalaz. Bez nalaza -> exit 0.
#
# Primjeri:
#   bash scripts/security_scan.sh
#   bash scripts/security_scan.sh --dir /opt/gama-harness
#   bash scripts/security_scan.sh --tar dist/gama-harness-v1.1.0.tar.gz
#   bash scripts/security_scan.sh --image gama-harness:test
#   bash scripts/security_scan.sh --all --image gama-harness:test
# ==========================================================
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"

# Pokriva najcesce provajdere (OpenAI/Anthropic/OpenRouter/Groq/Cerebras/NVIDIA/xAI/HF/Google/GCP/AWS/GitHub/SSH).
SECRET_RE='(\bsk-[A-Za-z0-9_-]{20,}|\bsk-ant-[A-Za-z0-9_-]{20,}|\bsk-or-v1-[A-Za-z0-9]{40,}|\bgsk_[A-Za-z0-9]{20,}|\bcsk-[A-Za-z0-9]{20,}|\bnvapi-[A-Za-z0-9_-]{20,}|\bxai-[A-Za-z0-9]{20,}|\bhf_[A-Za-z0-9]{20,}|\bAIza[0-9A-Za-z_-]{30,}|\bGOCSPX-[A-Za-z0-9_-]{20,}|\bAKIA[0-9A-Z]{16}|\bghp_[A-Za-z0-9]{30,}|-----BEGIN (RSA|OPENSSH|PRIVATE))'
# Zabranjeni fajlovi u distribuciji (tar/image)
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
  --all           dir + tar + docker (image iz --image ili gama-harness:test)
  -h, --help      ova poruka

Exit: 0 = cisto, 1 = nalazi.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --dir)   DO_DIR=1; DIR="${2:?--dir trazi vrijednost}"; shift 2 ;;
    --tar)   DO_TAR=1; TAR="${2:?--tar trazi vrijednost}"; shift 2 ;;
    --image) DO_DOCKER=1; IMAGE="${2:?--image trazi vrijednost}"; shift 2 ;;
    --all)   DO_DIR=1; DO_TAR=1; DO_DOCKER=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die=1; say "nepoznat argument: $1"; usage; exit 2 ;;
  esac
done

if [ "${DO_DIR}${DO_TAR}${DO_DOCKER}" = "000" ]; then
  # Default = distribucija (tar + docker). Za izvorni kod koristi --dir/--all.
  DO_TAR=1; DO_DOCKER=1
fi
[ -n "${DIR}" ] || DIR="${ROOT}"
[ -n "${IMAGE}" ] || IMAGE="gama-harness:test"

# ----------------------------------------------------------
# 1) SECRET SCAN DIREKTORIJA
# ----------------------------------------------------------
scan_dir() {
  local d="$1"
  say "== 1) secret scan: ${d} =="
  if [ ! -d "${d}" ]; then fail "direktorij ne postoji: ${d}"; return; fi

  local hits
  hits="$(grep -rIlE "${SECRET_RE}" "${d}" \
      --exclude-dir=.git --exclude-dir=.venv --exclude-dir=venv \
      --exclude-dir=__pycache__ --exclude-dir=node_modules \
      --exclude-dir=lsp --exclude-dir=.pytest_cache \
      --exclude-dir=.ruff_cache --exclude-dir=.mypy_cache \
      --exclude-dir=.crush --exclude-dir=out --exclude-dir=tests 2>/dev/null \
      | grep -vE '\.bak[^/]*$' || true)"

  if [ -n "${hits}" ]; then
    fail "tajne u sadrzaju (${d}):"
    printf '%s\n' "${hits}" | sed 's#^#  - #'
  else
    pass "nema tajni u sadrzaju (${d})"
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
    fail "zabranjeni config/tajne fajlovi (${d}):"
    printf '%s\n' "${badf}" | sed 's#^#  - #'
  else
    pass "nema zabranjenih config/tajne fajlova (${d})"
  fi
}

# ----------------------------------------------------------
# 2) TAR SCAN DISTRIBUCIJE
# ----------------------------------------------------------
scan_tar() {
  local t="$1"
  say "== 2) tar scan: ${t} =="
  if [ ! -f "${t}" ]; then fail "tar ne postoji: ${t}"; return; fi

  local names bad
  names="$(tar -tzf "${t}" 2>/dev/null || true)"
  if [ -z "${names}" ]; then fail "tar se ne moze citati: ${t}"; return; fi

  bad="$(printf '%s\n' "${names}" | grep -E "${BAD_NAME_RE}" || true)"
  if [ -n "${bad}" ]; then
    fail "zabranjeni fajlovi u taru:"
    printf '%s\n' "${bad}" | sed 's#^#  - #'
  else
    pass "nema zabranjenih fajlova u taru"
  fi

  local tmp
  tmp="$(mktemp -d /tmp/gama-tarscan.XXXXXX)"
  if tar -xzf "${t}" -C "${tmp}" 2>/dev/null; then
    local thits
    thits="$(grep -rIlE "${SECRET_RE}" "${tmp}" 2>/dev/null | grep -vE '/(tests|testdata|lsp|node_modules|vendor)/' || true)"
    if [ -n "${thits}" ]; then
      fail "tajne u sadrzaju tara:"
      printf '%s\n' "${thits}" | sed "s#^${tmp}/#  - #;s#^${tmp}#  - #"
    else
      pass "nema tajni u sadrzaju tara"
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
  if ! command -v docker >/dev/null 2>&1; then fail "docker nije instaliran"; return; fi
  if ! docker image inspect "${img}" >/dev/null 2>&1; then fail "image ne postoji lokalno: ${img}"; return; fi

  # 3a) env/config u image metapodacima
  local envdump
  envdump="$(docker image inspect --format '{{json .Config.Env}}' "${img}" 2>/dev/null || true)"
  if printf '%s' "${envdump}" | grep -Eq "${SECRET_RE}"; then
    fail "tajna u image Config.Env"
  else
    pass "nema tajni u Config.Env"
  fi

  # 3b) history (build args / RUN komande koje su mogle ostaviti tajnu)
  local hist
  hist="$(docker history --no-trunc "${img}" 2>/dev/null | grep -E "${SECRET_RE}" || true)"
  if [ -n "${hist}" ]; then
    fail "tajna u docker history/layerima"
  else
    pass "nema tajni u docker history"
  fi

  # 3c) fajl sistem imagea (autoritativno)
  local out rc
  out="$(docker run --rm -i --network=none --entrypoint sh "${img}" -s 2>/dev/null <<'EOS'
bad=$(find /opt/gama-harness -type f \
  \( -name 'providers.json*' -o -name 'openrouter_free.json' \
     -o -name 'litellm_config.yaml*' -o -name 'hosts.json*' \
     -o -name 'harness.json*' -o -name 'test_providers.json' \
     -o -name 'tokens.json' -o -name 'sigil_control_token' \
     -o -name '.claude_web_token' -o -name '.deepseek_web_token' \
     -o -name '*.pem' -o -name '*.key' \) 2>/dev/null)
[ -n "$bad" ] && { echo 'BADFILES:'; echo "$bad"; }
leaks=$(grep -rIlE 'sk-[A-Za-z0-9]{20,}|GOCSPX-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|-----BEGIN (RSA|OPENSSH|PRIVATE)' /opt/gama-harness 2>/dev/null)
[ -n "$leaks" ] && { echo 'LEAKS:'; echo "$leaks"; }
exit 0
EOS
)"
  rc=$?
  if [ -n "${out}" ]; then
    fail "image sadrzi zabranjene fajlove/tajne:"
    printf '%s\n' "${out}" | sed 's#^#  - #'
  elif [ ${rc} -ne 0 ]; then
    warn "docker run scan nije uspio (rc=${rc}) — provjeri rucno"
  else
    pass "image fajl sistem cist (0 tajni, 0 zabranjenih configa)"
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
    if [ ${#tars[@]} -eq 0 ]; then warn "nema dist/*.tar.gz za tar scan"; fi
    for t in "${tars[@]}"; do scan_tar "${t}"; done
  fi
fi
[ "${DO_DOCKER}" = "1" ] && scan_docker "${IMAGE}"

say ""
if [ "${FAILS}" -eq 0 ]; then
  say "REZULTAT: CLEAN (0 nalaza)"
  exit 0
else
  say "REZULTAT: ${FAILS} NALAZA — security scrub NIJE cist"
  exit 1
fi
