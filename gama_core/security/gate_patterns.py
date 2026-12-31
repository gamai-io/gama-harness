# -*- coding: utf-8 -*-
"""GATE_PATTERNS_EXTRACT_V1: pure regex/tuple gate constants extracted from gama_harness.py.

No harness globals/locks; re-exported by gama_harness for existing callers.
"""
import re as _re

_GATE_CODE_RE = _re.compile(r'(napisi|napi\u0161i|napravi|kreiraj|generisi|generi\u0161i|popravi|refactor|refaktor|'
                            r'funkcij\w*|skript\w*|\bkod\b|\bcode\b|python|\bbug\b|test\w*|implementir\w*)', _re.I)
_GATE_EXT_RE = _re.compile(r'\.(py|js|sh)\b', _re.I)
_GATE_TEST_CHK_RE = _re.compile(r'(py_compile|node\s+(?:--check|-c)\b|(?:ba)?sh\s+-n\b)', _re.I)
_GATE_TEST_RE = _re.compile(r'(py_compile|pytest|unittest|node\s+(?:--check|-c)\b|(?:ba)?sh\s+-n\b|'
                            r'python3?\s+[^\s|&;]+\.py|node\s+[^\s|&;]+\.(?:js|mjs|cjs)|'
                            r'(?:ba)?sh\s+[^\s|&;]+\.sh)', _re.I)
_GATE_SKIP_RE = _re.compile(r'(\bselect\b|\bsql\b|\bkupc\w*|\bkonto\b|\bzaliho?\w*|\bpromet\b|\bfaktur\w*|'
                            r'\botvori\b|\bklikni\b|\bukucaj\b|\bscreenshot\b|\bekran\w*|'
                            r'\bword\b|\bexcel\b|\bxlsx\b|\bdocx\b|\bpdf\b|\bizvje\u0161taj\w*|\bizvjestaj\w*|\btabela\b|'
                            r'\bslik\w*|\bvideo\b|\bglas\w*|\bmuzik\w*|\bzdravo\b|\bcao\b|\bhej\b)', _re.I)

_GATE_PATH_RE = _re.compile(r"(/[^\s\"'|&;]+?\.(?:py|js|sh))", _re.I)

_GATE_INSPECT_TOOLS = ("multi_file_edit", "fs_write", "fs_edit", "file_put", "write_file", "file_copy")
_GATE_CMD_TOOLS = ("shell", "ssh", "run", "bash", "gama_script", "sandbox", "hands", "fanout", "fanout_smart",
                   "code", "sister", "opencode")


_GATE_SEND = _re.compile(r"(posalji|pošalji|poslji|pošlji|poslaj|šalji|salji|send|proslijedi|prosljedi)", _re.I)
_GATE_DESTR = _re.compile(r"(obrisi|izbrisi|obriši|rm\s+-|mkfs|drop\s+(table|database)|shutdown|reboot|format\s+[a-z]:|truncate\s+table|wipefs|shred|systemctl\s+(restart|stop|disable|mask)|service\s+\S+\s+(restart|stop)|pkill\b|kill\s+-9|userdel|dd\s+if=)", _re.I)
# CATASTROPHIC_CMD_V2 (2026-11-16): V1 let "rm -rf /etc/passwd", /var/lib, /home/x through
_CATASTROPHIC_RE = _re.compile(
    r"(\brm\b[^|;&]*\s(?:/(?:\s|$)|/\*|~(?:/\S*)?(?=\s|$|[|;&])"
    r"|/(?:etc|usr|var|boot|dev|root|home|bin|sbin|lib|lib64|srv|run|sys|proc)(?:/|\s|$)|/opt(?!/gama-harness)(?:/|\s|$))"
    r"|\brm\b[^|;&]*--no-preserve-root"
    r"|\bmkfs(?:\.\w+)?\s|\bdd\s+if=|>\s*/dev/(?:sd|nvme|hd|disk)"
    r"|\bshutdown\b|\breboot\b|\bpoweroff\b|:\(\)\s*\{"
    r"|\bchmod\s+-[a-zA-Z]*R[a-zA-Z]*\s+\S*\s+/(?:etc|usr|var|boot|dev|root|home|bin|sbin|lib|lib64|opt|srv|run|sys)?(?:/|\s|$)"
    r"|\bdrop\s+(?:database|table)\b|\btruncate\s+table\b)", _re.I)

_GATE_EXPLAIN = _re.compile(r"(objasni|objasni mi|kako\s+(se|da)|za[sš]to|sto\s+znaci|šta\s+znači|primjer|primjer|nau[cć]i|tutorijal|explain|what\s+is|what\s+does|znacenje|značenje|razlika|uporedi|pored)", _re.I)


def _cata_floor_policy(is_superadmin, allow_value=None):
    """CATA_FLOOR_POLICY_V1: pure catastrophic-command floor policy.

    Catastrophic commands remain blocked even for superadmin unless
    GAMA_ALLOW_CATASTROPHIC is explicitly enabled. Harness keeps the
    _superadmin()/os.environ wrapper so session state and env are read at call time.
    """
    try:
        if not is_superadmin:
            return False
        return str(allow_value or "").strip().lower() not in ("1", "true", "on", "yes")
    except Exception:
        return False
