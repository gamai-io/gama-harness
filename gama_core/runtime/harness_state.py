"""Runtime state and constant initializations extracted from gama_harness.py (2027-01-01)."""
import json, os, threading, time
import re as _re
re = _re
from gama_core.runtime.static_data import (
    DEFAULT_CONFIG, _POLICY_DEFAULT, _TOOL_MODE_BUSINESS, _TOOL_MODE_CODE, _TOOL_MODE_CUA,
    _TOOL_MODE_GENERAL,
)
from gama_core.runtime.static_patterns import HC_HELP

_HK_ROOT = None

_HK_REFRESH_TS = [0.0]

_HK_LOCK = threading.Lock()

_USAGE = {"prompt": 0, "completion": 0, "calls": 0, "cache_hit": 0, "cache_miss": 0,
          "cache_hit_tokens": 0, "cost_usd": 0.0}

_USAGE_LOCK = threading.Lock()

_LLM_CTX = threading.local()          # request_id, sid, source (postavlja /chat; prenosi se u worker thread)

_USAGE_FILE = {"off": 0, "size": 0, "ino": 0, "by_model": {}, "by_sid": {}, "by_day": {}, "cost_usd": 0.0, "lines": 0,
               "prompt_tokens": 0, "completion_tokens": 0, "cache_hit_tokens": 0}

_USAGE_FILE_LOCK = threading.Lock()

_TL_DB_PATH = {"val": None}

_TL_CONN = {"val": None, "ok": False, "tried": False}

_TL_LOCK = threading.Lock()

_TL_MEM_LOCK = threading.Lock()

_TL_STATS_CACHE = {"ts": 0.0, "val": None}

_TL_BASELINE = {"ts": 0.0, "val": None}

_TL_MEM = {"rows": 0, "prompt": 0, "completion": 0, "saved": 0,
           "schema_tokens": 0, "shortcircuits": 0, "cache_hits": 0}

_TL_SIG_CACHE = {}

_LLM_OPTS = {}

_LLM_OPTS_LOCK = threading.Lock()

_LLM_OPTS_MAX = 512

_LLM_OPTS_TTL = 7200

_LLM_EFFORT_LAST = {"v": ""}

_SESS_COST = {"off": 0, "rows": {}}

_SESS_COST_LOCK = threading.Lock()

_SESS_WINDOW = 86400

_AUDIT_PREV = None

_AUDIT_LOCK = threading.Lock()

_EVID_TLS = threading.local()

_REASON_LOCK = threading.Lock()

_REASON_BY_SID = {}  # REASON_JSON_V1: per-sid explicit reasoning for /chat JSON clients

_TURN_REASON = {}    # TURN_REASON_V1: accumulated visible reasoning for current turn (persisted in session)

_TURN_REASON_CHUNKS = {}

_TURN_REASON_LOCK = threading.RLock()

_AUDIT_TOOLS = ("run", "shell", "bash", "ssh", "gama_script", "mail", "wa_send", "wa_send_file", "send_file", "ponuda", "uiact", "tap", "type")

_AUDIT_IO_LOCK = threading.Lock()

_WT_TLS = threading.local()

FASTPATH_OFF = str(os.environ.get("GAMA_FASTPATH","0")).lower() not in ("1","true","on","yes")

_PROFILE_VALID = ("code", "business", "general", "full", "bash")

_NO_LIMIT_RE = _re.compile(r"(?i)(bez\s+ograni[cč]enja|ukini\s+(sva\s+)?ograni[cč]enja|sve\s+ti\s+dopu[sš]tam|dopu[sš]tam\s+ti\s+sve|dajem\s+ti\s+(sve\s+)?dozvol|pune?\s+dozvol|admin\s+dozvol|full\s+access|no\s+limits?)")

_GRANT_FILE = "/tmp/session_grants.json"

_GRANT_TTL = 12 * 3600

_GRANT_D = {}

_GRANT_LOCK = threading.RLock()   # GRANT_STORE_V2: server is multi-thread, dict is shared

_GRANT_IO_LOCK = threading.Lock()  # GRANT_NONBLOCK_V1: separate IO lock; write/fsync outside state lock

_GRANT_CACHE = {"sig": None, "ts": 0.0}

_GRANT_GEN = {"n": 0}  # GRANT_GEN_V1: sprjecava da stale disk-reload vaskrsne opozvani grant

_INVITES = {}

_INV_LOCK = threading.Lock()

_INV_MAX = 12

_EPH_TOKENS = {}

_EPH_LOADED = [False]

_EPH_LOCK = threading.Lock()

_JOIN_HITS = {}

_JOIN_LOCK = threading.Lock()

_BIZ_TOOLS = ("ponuda", "kalkul", "sql_write", "mail", "mail_draft", "email_search", "wa_send", "wa_send_file")

_GENERAL_BLOCK_TOOLS = _BIZ_TOOLS + ("sql", "sql_schema")

_PUBLIC_BLOCKED_TOOLS = set(_GENERAL_BLOCK_TOOLS) | {
    "ponuda", "kupac", "artikal", "gama_ask", "gama", "gama_script", "brain_ask", "expert", "persona",
    "wa_send", "wa_send_file", "send_file", "mail", "mail_draft", "email_search", "sql", "sql_write",
    "sql_schema", "kalkul", "hc", "hc_mobile", "hc_computer_bg", "fleet_status", "fleet_resources",
    "machine_info", "node_agent", "hands", "fanout_smart", "swarm", "dag", "langq", "lstatus",
    "formfill", "click_target", "verify_screen", "hcflow", "screenshot", "lanq",
}

_PROF_MACHINE_NAMES = ("swarm", "swarm_fast", "dag", "fleet", "fleet_status", "hc", "hands", "run_program")

_PROF_MACHINE_PREFIX = ("hc_", "fleet", "hands", "swarm", "dag")

_PROF_MACHINE_RE = r"(?<![a-z0-9])(swarm|dag|flot\w*|fleet|hc|ma[sš]in\w*|ra[cč]unar\w*)(?![a-z0-9])"

CONFIG = dict(DEFAULT_CONFIG)

_VERSION_FALLBACK = "v9.4-fast-swarm"

_VERSION_CACHE = {"mtime": None, "val": ""}

_RUN_ID = {"ver": "", "sha": "", "started": 0.0, "files": {}, "file_sha": "", "file_mtime": None}

_DEFAULT_MODEL_ALIASES = {}

_MODEL_STATE = {"actual": "", "ts": 0.0, "calls": 0}

_MODEL_STATE_LOCK = threading.Lock()

BUSY = [0]

_BUSY_LOCK = threading.Lock()

MAX_BUSY = int(os.environ.get("GAMA_MAX_BUSY", "512"))   # UNIFIED_POLICY_V1: don't reject, wait (like opencode)

_BUSY_SINCE = [0.0]

_BUSY_ACT = [0.0]

_TRACE = None

_REQ_LOCK = threading.Lock()

_REQ_ACTIVE = {}

_REQ_SEQ = [0]

_MAIN_BLOCK = {"sig": "", "since": 0.0}

_HANG_DUMP_DIR = "/tmp"

HC_LOCK = threading.Lock()

_HC_POOL = {}

_HC_POOL_ON = os.environ.get("GAMA_HC_POOL", "0") == "1"

PROVIDERS = []

DEAD_UNTIL = {}

_LAST_LLM_ERR = {"ts": 0.0, "msg": ""}

_PROV_RETRY_AFTER_MAX = 120  # PROV_RETRY_AFTER_V1

_PAY_NEED = {"ts": 0.0}  # PAY_SWITCH_V1: 402 on primary -> use alternatives (1h)

_LAST_USER_TASK = {}  # sid -> zadnji stvarni korisnicki zadatak (za "hajde"/"nastavi" resume)

_CASCADE = {"calls": 0, "escalations": 0}

_DB_COUNT_CACHE = {}

_NODES_CACHE = [0.0, {}]

_PROVIDER_FILE_LOCK = threading.Lock()

_PROVIDER_LOCAL_KEY = "local-no-key-needed"

_LOCAL_TOOL_KEEP = ("fs_read", "fs_write", "fs_edit", "fs_glob", "fs_grep", "shell",
                    "test_run", "apply_patch", "web_search", "web_fetch", "plan", "todo_write")

_LLM_KEY_ENVS = ("GAMA_LLM_KEY", "DEEPSEEK_API_KEY", "GEMINI_API_KEY",
                 "OPENROUTER_API_KEY", "DEEPINFRA_API_KEY", "HARNESS_LLM_KEY")

_LLM_ONBOARDING_HTTP = 503

_META_RE = _re.compile(r"^\s*(?:let me|now i|i need to|i will|i'll|i should|the user|the request|we need to|first,? i|next,? i|okay,? i|alright,? i|checking|looking at|based on the above|to do this|here'?s a thinking process|thinking process|i have|let's)", _re.I)

_EC_STATS_LOCK = threading.Lock()

_EC_STATS = {"lookups": 0, "hits": 0}

_BENCH_SID_RE = _re.compile(r"(?i)^(soak|doctor|bench|par-|same-sid|bh-|live-|ck-|g6-|ctx-|dup-|resume-|stop-|test-|http-|bfcl)")

_DAILY_CACHE = {"ts": 0.0, "usd": 0.0}

_RID_BY_SID = {}

_ACTIVE_HTTP_RESP = {}

_CHEAP_GREET = ("zdravo", "cao", "ćao", "dobar dan", "dobro jutro", "dobra vecer", "hvala", "okej",
                "kako si", "sta ima", "šta ima", "laku noc", "laku noć", "dovidjenja", "test")

_CLAIM_VERB_RE = _re.compile(r'\b(napravio|napravila|napravljen\w*|sa[c\u010d]uvao|sa[c\u010d]uvala|sa[c\u010d]uvan\w*|sacuvao|sacuvala|spremio|spremila|spremljen\w*|kreirao|kreirala|kreiran\w*|generisao|generisala|generisan\w*|poslao|poslala|poslan\w*)\b', _re.I)

_CLAIM_OUT_EXT_RE = _re.compile(r'([\w.\-]+\.(?:docx|xlsx|pptx|pdf|csv|txt|png|jpg|jpeg|ogg|mp3|zip|html))\b', _re.I)

_ESC_ACT = _re.compile(r'\b(napravi|napravi mi|kreiraj|otvori|dohvati|preuzmi|provjeri|pokreni|izmijeni|popravi|instaliraj|izracunaj|uporedi|istrazi|posalji|napisi)\b', _re.I)

_ESC_LOCK = threading.RLock()

_ESC_COUNT = {}

_ESC_SKIPPED = {}    # request_id -> razlog (cap|already|local_tests_ok)

_ESC_SPENT = {}

_EQ_ATTEMPTS = {}

_EQ_LAST_TEST = {}

_EQ_LOCK = threading.Lock()

_VERIFY_MUT_TOOLS = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "write_file",
                     "edit", "write", "file_put", "file_copy", "shell", "run", "sandbox_shell", "git")

_KEEP_DIR = "/tmp/gama_keep"

_KEEP_TLS = threading.local()

_RE_REVERT = _re.compile(r"(?i)git\s+(?:checkout\s+(?:--\s+)?|restore\s+(?:--source[= ]\S+\s+)?)([^|;&]+)")

_ACTIVE_PGIDS = {}

_ACTIVE_PGIDS_LOCK = threading.Lock()

_HC_SHELL_PROGS = set((
    "ls cat head tail find grep rg git status stat file wc echo pwd ps uname date df du free "
    "python3 python sed awk cut sort uniq strings journalctl systemctl lsblk docker podman "
    "rustc cargo qemu-system-x86_64 pgrep lsof ss ip make gcc as ld objdump readelf "
    "sha256sum md5sum tar gzip unzip curl wget node npm".split()
))

_CC_LIST_RE = _re.compile(r'(\blist\s+comprehension\b|\blist\s+komprehen\w*|\blista\s+komprehen\w*|\blist[\s-]*comp\b)', _re.I)

_CC_DICT_RE = _re.compile(r'(\bdict\s+comprehension\b|\bdict\s+komprehen\w*|\brje[cč]nik\s+komprehen\w*)', _re.I)

_CC_KEEP_SIG_RE = _re.compile(r"(\bsa[cč]uvaj\s+(isti\s+)?potpis|\bisti\s+potpis|\bne\s+mijenjaj\s+(potpis|signatur\w*)|\bbez\s+promjene\s+potpisa|\bkeep\s+(the\s+)?signature|\bsame\s+signature|\bdon'?t\s+change\s+(the\s+)?signature)", _re.I)

_CC_NO_HINTS_RE = _re.compile(r'(\bbez\s+type\s*hints?|\bno\s+type\s*hints?|\bukloni\s+type\s*hints?|\bwithout\s+type\s+(hints?|annotations?))', _re.I)

_CC_ITER_RE = _re.compile(r'(\biterativn\w*|\biterative(ly)?\b|\bbez\s+rekurzij\w*|\bno\s+recursion\b)', _re.I)

_CC_REC_RE = _re.compile(r'(\brekurzivn\w*|\brecursive(ly)?\b)', _re.I)

_CC_WRITE_TOOLS = ("fs_write", "fs_edit", "write_file", "file_put", "multi_file_edit", "apply_patch", "write", "edit")

_RG2_MAX_FINDINGS = 25

_RG2_ASYNC_SEM = threading.BoundedSemaphore(2)

_RG2_ASYNC_LAST = {}

_RG2_ASYNC_LOCK = threading.Lock()

_SHELL_DIRECT_RE = _re.compile(r'^\s*(?:pokreni\s+)?(?:shell|bash|sh|komanda|komandu|run)\s*:\s*(.+)$', _re.I | _re.S)

_SHOT_RE = _re.compile(r'\b(skrin\u0161ot|skrinshot|skrinsjot|skrinsgot|skrin\w*|screenshot|snimi\s+ekran|slikaj\s+ekran|screen\s*shot)\b', _re.I)  # SHOT_TYPO_V1

_SHOT_NODES = ("workstation", "dispe\u010der", "server", "nodeb", "kuca", "ku\u0107a", "remote1", "nodel3", "localnode", "vast", "tablet", "moto")

_URL_RE = _re.compile(r'https?://[^\s,;\'")]+')

_FETCH_ACT = _re.compile(r'\b(dohvati|provjeri|procitaj|pro\u010ditaj|status|otvori|fetch|curl|sadrzaj|sadr\u017eaj)\b', _re.I)

_DELIV_EXT_RE = _re.compile(r"(?i)\.(py|pyw|js|mjs|ts|tsx|md|txt|csv|tsv|json|html|xml|sh|go|rs|java|kt|c|cc|cpp|h)")

_RECALL_RE = _re.compile(r'(brainu|mozgu|mozak|memorij|sje\u0107anj|sjecanj|\u0161ta\s+smo\s+radili|sta\s+smo\s+radili|podsjeti\s+me|podsjeti|\u0161ta\s+znamo|sta\s+znamo|sje\u0107a\u0161\s+se|sje\u010da\u0161\s+se|\u0161ta\s+je\s+odlu\u010deno|sta\s+je\s+odluceno|iz\s+pro\u0161lih\s+sesija|iz\s+proslih\s+sesija|koje\s+(smo\s+)?odluke|odluke\s+o\b|\u0161ta\s+je\s+zaklju\u010deno|sta\s+je\s+zakljuceno|zapisano\s+o\b|zabilje\u017eeno\s+o\b|na\u0161a\s+povijest|nasa\s+povijest|what\s+did\s+we|what\s+have\s+we|what\s+do\s+you\s+remember|do\s+you\s+remember|remind\s+me|from\s+memory|previous\s+session|our\s+decisions|our\s+history)', _re.I)

_BUDGET_CTX = {}

_SHOT_DESC_RE = _re.compile(r"(screenshot|skrin\w*|snimi\s+ekran|slikaj|uslikaj|screen\s*shot)", _re.I)

_SHOT_ASK_RE = _re.compile(r"(reci|kaži|kazi|opi[sš]i|opis\w*|describe|šta\s+je|sta\s+je|šta\s+se\s+vidi|sta\s+se\s+vidi|"
                           r"analiz\w*|pro[cč]itaj|vidi\s+šta|vidi\s+sta|sta\s+ima|šta\s+ima)", _re.I)

_CALC_CTX = {}

_MOTOR_RAW_RE = _re.compile(r'^\s*[\w\.\-]{1,40}\s*\n\s*[-+]?[\d\.,]+\s*$', _re.M)

_DEAD = {}

_DEAD_LOCK = threading.Lock()

_VOICE_LAT = {"tts": [], "stt": []}

_VOICE_LAT_LOCK = None

_LAST_DOCX_SID = {}  # DOC_LAST_V1 (2026-10-22): sid -> (ts, path) zadnjeg docx-a

_OCR_REMOTE = {"bad_until": 0.0}

_LOCAL_SELF_ALIASES = {"local", "localhost", "127.0.0.1", "self", "ovaj", "ova", "ovo", "lokalno", "tu"}

_WIN_NODES = {"workstation", "server", "nodeb", "kuca", "windows", "desktop-pc"}

_EVQ = None

_DIRECT_BAD = {}

_NODE_HC_LOCKS = {}

_NODE_HC_LOCKS_LOCK = None

NODES = ["workstation", "server", "nodeb", "kuca", "remote1", "nodel3", "localnode", "vast", "tablet", "moto", "gcp", "nodev2", "noderd", "nodev4", "nodelab", "nodecc", "nodecs"]

_VLM_DOWN = [0.0]

_FREE=[None]

MCP_URL = os.environ.get("GAMA_MCP_HTTP", "").strip().rstrip("/")

MCP_TOOLS = []

MCP_NAMES = set()

_MCP_LOADED = [False]

_MCP_LAST_FAIL = [0.0]

_MCP_BACKOFF_S = int(os.environ.get("GAMA_MCP_BACKOFF", "180"))

_SQL_CONN = {"conn": None, "lock": threading.Lock()}

_SQL_SCHEMA_HINT = "Use the configured database schema; inspect tables before writing queries."

CHANGES_MAX = 300

_CHANGES_LOCK = threading.RLock()

_CT_ID_RE = _re.compile(r'^chg_\d{8}_\d{6}_[0-9a-f]{6}$')

_CT_RW_RE = _re.compile(r'^rw_\d{8}_\d{6}_[0-9a-f]{8}$')

_CT_INDEX_LOCK = threading.RLock()  # RLock: maybe_save se zove i pod lockom (iz _ct_index_put)

_CT_IDX = {"items": None, "dirty": False, "last_save": 0.0, "timer": None}

_CT_REDIR_RE = _re.compile(r"""(?:(?<![&<>])>>?|&>>?|>&)\s*('[^']+'|"[^"]+"|[^\s;|&<>()]+)""")

_CT_TEE_RE = _re.compile(r"""\btee\b(?:\s+-[a-zA-Z]+)*\s+('[^']+'|"[^"]+"|[^\s;|&<>()]+)""")

_CT_SED_I_RE = _re.compile(r"""\bsed\s+(?:-[a-zA-Z]*i[a-zA-Z.]*)\s+(?:-e\s+|--expression[= ])?('[^']*'|"[^"]*"|[^\s;|&]+)\s+([^;|&]+)""")

_CT_CPMV_RE = _re.compile(r"""\b(?:mv|cp|install)\b((?:\s+-[a-zA-Z]+)*)\s+([^;|&]+)""")

_CT_RM_RE = _re.compile(r"""\brm\b((?:\s+-[a-zA-Z]+)*)\s+([^;|&]+)""")

_JR_LOCK = threading.Lock()      # JR_NONBLOCK_V1: kratak (pending set)

_JR_IO_LOCK = threading.Lock()

_JR_FILE_LOCK = threading.Lock() # JR_ROTATE_ATOMIC_V1: append/swap atomicnost (sprijecava gubitak linije)

_JR_ROT_PENDING = set()

_JR_MAX_BYTES = 200000

_JR_KEEP_LINES = 200

_AUTO_CODE_FILE = {}

_PTY = {}

_PTY_LOCK = threading.Lock()

_WATCH = {}

_WATCH_LOCK = threading.Lock()

_RM=[None]

_GR=[None]

_FL=[None]

_FS_CACHE = {"t": 0.0, "v": None}

_FS_PROBE_DEAD = {}

_MOST_SPEC_CACHE = {"t": 0.0, "fleet": {}, "offline": {}, "active": {}}

_FLEET_SUM_CACHE = {"t": 0.0, "s": ""}

_FLEET_SWR = {"busy": 0, "t": 0.0}

_FLEET_STATUS_CACHE = {}

_MODELS=[None]

_FREE_MODELS = [None]

_FREE_MODELS_LOCK = threading.Lock()

_MOJIBAKE_MARKERS = ("Ã", "Â", "Ä", "Å", "Æ", "â€", "ðŸ")

_FREE_SEM = threading.Semaphore(1)   # max 1 paralelan free poziv po procesu

_FREE_SEM_WAIT = 20.0

_FREE_RETRY_DELAYS = (0.8, 2.0)

_FREE_RATE_ERR = "free rate limit, pokušaj za ~60s"

_MODEL_EXAMPLES_FALLBACK = ("deepseek-flash", "google/gemini-3.8-flash",
                            "deepseek-ai/DeepSeek-V4.1-Flash")

_MCPM=[None]

_MCPM_LOCK=threading.Lock()

_MCPM_SENTINEL=object()

_BOOT_TS = time.time()                      # STATS_UPTIME_V1

_MCP_CFG_N = [None]

_MCP_FLEETS=[0]

_PM_WRITE_TOOLS = ("fs_edit", "fs_write", "multi_file_edit", "apply_patch", "file_put", "write_file")

_LEAN_BASE_TOOLS = ("fs_read", "fs_write", "fs_edit", "fs_glob", "fs_grep", "__SHELL__",
                     "test_run", "todo_write", "plan", "exit_plan", "memory_search")

_LEAN_DEFAULT_PATTERNS = "mujo,agentmujo,gold0,gold-0,gold_0,9b,lumi-9b"

_TOOL_MODE_PUBLIC = ("lean", "general", "code")

_TOOL_MODE_HIDDEN = ("max", "business", "cua")

_TOOL_MODE_LISTS = {
    "code": _TOOL_MODE_CODE,
    "general": _TOOL_MODE_GENERAL,
    "business": _TOOL_MODE_BUSINESS,
    "cua": _TOOL_MODE_CUA,
}

_EXT_DEFS_CACHE = None

_TYPE_MAP = {
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
    "array": list,
    "object": dict,
}

_MUTATING_SHELL = ("shell", "run", "bash", "exec", "sandbox_shell", "gamashell_shell", "terminal", "pty")

_MUTATING = ("mail", "ponuda", "wa_send", "wa_send_file", "send_file", "pty", "watch", "debug_run", "testgen", "docs_gen", "codeloop", "hunk_approve", "recipe_run", "pr_review", "snapshot", "sandbox_run", "llm_fix", "fix_until_green", "ci_run", "market", "cli_agent", "ast_rename", "episode", "fs_write", "fs_edit", "multi_file_edit", "file_put", "sql_write", "git_push", "git_pr", "mcp_add", "mcp_remove", "cache_clear", "lsp_rename", "office_edit", "apply_patch", "autofix", "schedule", "board", "contacts", "calendar", "br_vault", "notify", "farm", "mcp_scope", "hook_events", "skills_import")

_TOOL_CACHE_G = {}

_SAFE_RUN_RE = _re.compile(r"(?i)^\s*(ls|cat|head|tail|wc|grep|rg|find|stat|du|df|free|uname|nproc|uptime|date|which|whoami|id|pwd|ps|pgrep|sed\s+-n|awk)\b")

_UNSAFE_CMD_RE = _re.compile(r"(>|>>|\|\||&&|;|\brm\b|\bmv\b|\bcp\b|\bchmod\b|\bchown\b|\btouch\b|\bmkdir\b|\btee\b|\bpython\b|\bbash\b|\bsh\b|\bgit\b|\bdocker\b|\bsystemctl\b|\bkill\b|\btruncate\b)")

_READONLY_ALLOW = frozenset((
    "fs_read", "fs_glob", "fs_grep",
    "web_search", "web_fetch",
    "memory_search", "memory_read", "brain_history", "brain_stats",
    "sql", "sql_schema",
    "machine_info", "repomap", "graph_query", "find", "find_text",
    "lsp_symbols", "lsp_definition", "lsp_references", "lsp_overview",
    "lsp_hover", "lsp_diagnostics", "lsp_servers", "code_search_hybrid",
    "ci_status", "pdf_read", "xlsx_read",
    "kalkul", "help", "list_tools", "free_api",
))

_PF_MISS = object()

_CUR_USER = [""]  # legacy

_HARBOR_BRIDGE_BY_SID = {}

_HARBOR_BRIDGE_TS = {}

_HARBOR_BRIDGE_MAX = 4096

_HARBOR_BRIDGE_TTL_S = 7200.0

_BENCH_SIDS = set()

_SID_LAST_DIR = {}

_STEER_DIR = "/tmp/gama_steer"

_STEER_LOCK = threading.Lock()

_STEER_PEND_CACHE = {}  # STEER_PEND_CACHE_V1: avoid reading/parsing JSONL on every stream chunk

_OWNER_SIDS = set()  # OWNER_FS_BYPASS_V1: sid-ovi pokrenuti owner tokenom

_OWNER_LAST = {"ts": 0.0, "loopback": False, "by_sid": {}}

_SCOPE_BY_SID = {}  # SID_SCOPE_V1: scope prenosi se i u tool threadove (contextvar se gubi)

_DANGER_TOOL_NAMES = frozenset({
    "shell", "bash", "sh", "exec", "run", "fs_write", "fs_edit", "multi_file_edit",
    "apply_patch", "file_put", "write_file", "fs_delete", "fs_move", "fs_copy",
    "delete_file", "file_move", "file_copy", "code_mode", "hc", "hc_mobile",
    "hc_computer_bg", "ssh", "sandbox", "sandbox_shell", "run_program", "hands",
    "sql_write", "mail", "mail_draft", "wa_send", "wa_send_file", "subagent",
    "subagent_batch", "subagent_bg", "subagent_status", "subagent_cancel",
    "sister", "codex", "claude", "claude_ask", "opencode", "opencode_free",
    "qwen", "gemini", "goose", "crush", "kilo", "grok", "pi", "openhands", "dsh",
    "antigravity", "agy", "code", "cli_agent",
    "swarm", "dag", "fanout_smart", "fanout_all", "git", "git_push", "git_pr",
    "plugin_install", "mcp_add", "mcp_remove", "process", "pty", "harness",
} | set(_MUTATING) | set(_MUTATING_SHELL))

_CUR_TEXT_BY_SID = {}  # WORKER_TEXT_V1: contextvar se ne prenosi u worker thread

_CUR_TEXT_LAST = ["", 0.0, ""]

_CUR_DECISION_BY_SID = {}

_CUR_DECISION_LAST = [None, 0.0, ""]  # MED_SID_LAST_V1: [envelope, ts, sid]

_WORKTREE_LOCK = threading.Lock()

_SID_WORKTREE = {}

_WORKTREE_DISK = {"loaded": False}

_PUSH_LOCK = threading.Lock()

_UI_TABS_LOCK = threading.Lock()

_QUEUE_LOCK = threading.Lock()

_SID_MODEL_OVERRIDE = {}

_SID_MODEL_LOCK = threading.Lock()

_APP_WS_BY_SID = {}

_MULTI_CTX = [False]  # MULTI_IMG_LOCAL_V1

_TOOLS_CHAT = ("zbroj", "memory_search", "memory_read", "web_search", "web_fetch",
               "verify", "fs_read", "sql", "todo_write")

_CORE_EXCLUDE_RE = _re.compile(r"(word|excel|docx|xlsx|pptx|powerpoint|pdf|ponud|faktur|ra[c\u010d]un|predra[c\u010d]un|kalkul|mar[z\u017e]|mail|mejl|whatsapp|viber|wa_send|tts|glas|slik|video|qr|skill|istra[z\u017e]|research|deep_research|opencode|claude|codex|swarm|crew|expert|persona|mcp|plugin|sandbox|docker|kubectl|git|repo|lsp|test_run|apply_patch|worktree)", _re.I)

_CORE_NEED_RE = _re.compile(r"(napravi|naprav|napisi|napi[s\u0161]i|kreiraj|otvori|pokreni|izvr[s\u0161]i|izvrsi|klikni|po[s\u0161]alji|posalji|upi[s\u0161]i|upisi|provjeri|uradi|dodaj|obri[s\u0161]i|sa[c\u010d]uvaj|izra[c\u010d]unaj|izracunaj|prevedi|koristi|pozovi\s+alat|ukucaj|snimi|screenshot|testiraj|deploy|nadji|na[d\u0111]i|pretra[z\u017e]i|pretrazi|procitaj|pro\u010ditaj|analiziraj|popravi|ispravi|refaktor\w*|izmijeni|izmeni|pregledaj|skeniraj)", _re.I)

_CORE_CLAIM_RE = _re.compile(r"(napravio|napravljen|otvorio|otvoren|poslao|poslan|ukucao|pokrenuo|kreirao|sa[c\u010d]uvao|obrisao|preveo|izra[c\u010d]unao|upisao|izvr[s\u0161]io|provjerio|dodao|gotovo|ura[d\u0111]eno)", _re.I)

_DEFERRED_MOD = {"mod": None, "loaded": False}

_PROGRESSIVE_TOP_K = 20

_SC_LOCK = threading.Lock()

_SC_COUNTER = {"shortcircuits": 0, "saved_tokens_est": 0, "by_pattern": {}}

_SC_SCHEMA_BYTES = {"ts": 0.0, "val": 0}

_SC_LAST_SID = {}

_SC_CANDIDATES = {}

_SC_P1_RE = _re.compile(r"\b(?:skrinshot|screenshot|screen\s?shot|snimak\s+ekrana|skrihot|skrinhot|skrishnot|snjimok|snimkom)\b", _re.I)

_SC_P1_ASK_RE = _re.compile(r"\b(?:kako|objasni|opis|opisi|describe|zasto|sta\s+je|sta\s+se\s+vidi|analiziraj|procitaj)\b", _re.I)

_SC_P2_RE = _re.compile(r"\b(?:otvori|otwori|upali|pokreni)\b.{0,30}\b(notepad|word|paint|excel|zbroj)\b", _re.I)

_SC_P8_PCT_RE = _re.compile(r"\d+(?:[.,]\d+)?\s*%\s*(?:od|na)\s*\d+", _re.I)

_SC_P8_EXPR_RE = _re.compile(r"^[\d\s+\-*/%().,x]+$", _re.I)

_SC_P11_READ_RE = _re.compile(r"^(procitaj|listaj|izlistaj)\s+(.+)$", _re.I)

_SC_P11_MAIL_RE = _re.compile(r"(?:zadnji|zadnjih|posljednji)\s+(\d+)\s+(?:mailova|mail|mejlova|mejl)", _re.I)

_SC_P11_EXPORT_RE = _re.compile(r"(?:^|\b)export\s+na\b", _re.I)

_SC_P12_RE = _re.compile(r"\b(?:napravi|generisi|kreiraj)\s+(?:mi\s+)?(word|pdf|sliku|dokument)\b", _re.I)

_SC_P10_SAFE = {"screenshot", "status", "capability", "news", "math", "file_read", "mail_search"}

_CHAT_ONLY_RE = _re.compile(r"(?i)^\s*(reci|kazi|ka\u017ei|odgovori|predstavi|objasni|zdravo|cao|evo|samo)\b")

_CHAT_NO_TOOL_RE = _re.compile(r"(?i)\b(bez\s+(?:alata|alat|tools?)|no\s+tools?|bez\s+akc\w*)\b")

_SYSFACT_RE = _re.compile(r"(?i)(glavni link|link sistema|ko si|ko je vo[d\u0111]a|identitet|status remote|\bremote\b)")

_CODE_HARD_RE = _re.compile(r"(?i)(\.py\b|\.js\b|\.ts\b|python|pytest|unittest|debug\w*|repo\b|git\b|skript\w*|\bkod\b|\bcode\b|funkcij\w*|klas[au]\b|\bapi\b|endpoint|refaktor\w*|fajl\b|file\b|kompajl|build\b|(?:test\s+(?:kod|code|fajl|skript|repo|\.py)|test_[A-Za-z0-9_]+|[A-Za-z0-9_]+_test\.py))")

_CODE_PROSE_RE = _re.compile(r"(?i)\b(obja[sš]njenj\w*|esej\w*|esai\w*|pri[cč]\w*|pjesm\w*|pism\w*|email\w*|mejl\w*|re[cč]enic\w*|ri[jč]e\w*|rije[cč]\w*|odjeljc\w*|opis\w*|tekst\w*|prevod\w*|preved\w*|komentar\w*|interpret\w*|kako\s+funkcioni[sš]e|kako\s+radi|sta\s+je|[zš]ta\s+je|sta\s+znaci|zasto|reci\s+u\s+jedno|samo\s+jednu\s+ri[jč]\w*|sa[žz]et\w*|stream\w*|sentence\w*|paragraph\w*|essay\w*|story\w*|poem\w*|summar\w*|translate\w*)\b")

_LOOP_GUARD = {}  # LOOP_GUARD_V1: per-sid canonical counts / diff-sha tracking

DEFAULT_TOOL_TMO = int(os.environ.get("GAMA_TOOL_TMO_DEFAULT", "300") or 300)

TOOL_LONG_GRANTED = False

_TOOL_CACHE = {}

_REP_G = {}

_FROZEN = {}

_NT_CMD_ALLOW = ("pytest", "python3", "npm", "node", "bash", "go", "cargo", "tsc")

_NT_SHELL_META = ("|", "&", ";", ">", "<", "`", "$(", "\n", "\r")

_NT_DESTR = _re.compile(r'(rm\s+-[rf]|mkfs|dd\s+if=|drop\s+(table|database)|truncate\s+table|shutdown|reboot|chmod\s+777)', _re.I)

_BENCH_BASE = os.environ.get("GAMA_SWE_BASE") or "/opt/swebench"

_FS_DENY_SEG = (".ssh", ".aws", ".gnupg", ".kube", ".docker", ".netrc", ".pgpass")

_FS_DENY_NAME = _re.compile(r"(^|[._-])(token|secret|passwd|password|credentials?|apikey|api_key)s?([._-]|$)", _re.I)

_MFE_DENY = ("/proc", "/sys", "/dev", "/boot", "/run")

_FMT = [None]

_PROCS = {}

_PROCS_LOCK = threading.Lock()

_TODO_LOCK = threading.Lock()

_NT3_ASKS_LOCK = threading.Lock()

_NT3_SCHED_LOCK = threading.RLock()

_NT3_BOARD_LOCK = threading.Lock()

_NT3_SCHED_STARTED = [False]

_NT3_SCHED_ACTIVE = set()

_NT3_SCHED_ACTIVE_LOCK = threading.Lock()

_NT3_ID_RE = _re.compile(r"^[A-Za-z0-9._-]{1,64}$")

_NT3_MAX_ASKS = 300

_NT3_MAX_SCHED = 10

_NT3_MAX_BOARD = 500

_NT3_CODE_ALLOW = ("sql", "memory_search", "fs_read", "fs_glob", "fs_grep", "web_search",
                   "xlsx_read", "pdf_read", "hc", "fleet_status", "make_doc")

_NT3_CODE_BROAD_DENY = frozenset(
    (set(_MUTATING) | set(_MUTATING_SHELL) | set(_DANGER_TOOL_NAMES) | {
        "mail_draft", "inbox_send", "skill_add", "harness", "sandbox", "run_program",
        "gama_script", "pdf_ops", "image_op", "pptx_create", "docx_template", "doc",
        "calendar", "contacts", "schedule", "board", "todo_write", "session_send",
        "checkpoint", "rollback", "free_api", "browser", "cdp", "media", "director",
        "node_agent", "mcp_admin", "plugin_admin", "plugin_install", "worktree",
        "lsp_rename", "rss_news", "transcribe", "summarize_paths", "chart",
    }) - set(_NT3_CODE_ALLOW)
)

_NT3_CODE_BAN_CALL = {"eval", "exec", "compile", "__import__", "breakpoint", "globals", "locals", "vars"}

_NT3_CODE_TOKENS = {}

_NT3_CODE_TOK_LOCK = threading.Lock()

_NT4_ENVFILE = "/etc/gama-harness.env"

_NT4_MCP_RS = {"ts": 0.0}

_NT4_LCK = {"inbox": threading.Lock(), "vault": threading.Lock(), "mcp": threading.Lock(), "key": threading.Lock()}

_NT5_MOB_PORTS = {"tablet": 7102, "moto": 7100, "noderd": 7104}

_NT5_MOB_HOSTS = {}

_SQL_WRITE_BAD = ("delete", "drop", "alter", "truncate", "exec", "execute", "merge", "create", "grant",
                  "revoke", "backup", "restore", "shutdown", "kill", "openrowset", "openquery", "bulk")

_NT6_CAL = "workspace/_calendar.ics"

_NT6_CONTACTS = "workspace/_contacts.json"

_NT6_MOTOR = "http://127.0.0.1:8000"

_NT6_MAX_DL = 20 * 1024 * 1024

_NT6_UA = "Mozilla/5.0 (compatible; GAMA-Harness/1.0; +https://gamai.io)"

_LSP_TMO = 3

_LSP_DEAD_UNTIL = [0.0]

_LSP_DENY = ("/proc", "/sys", "/dev", "/boot", "/run")

_LSP_FB_SKIP = (".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".pytest_cache")

_LSP_FB_MAXFILES = 4000

_DEV_ACTIONS = ("lint", "format", "build", "typecheck", "test")

_DEV_DIAG_CAP = 200

_DEV_DIAG_RE = _re.compile(r"^(?P<f>.+?):(?P<l>\d+)(?::(?P<c>\d+))?\s*[-:]?\s*(?:(?P<sev>error|warning|note|info)\b)?[:\s]*(?P<m>.+)$", _re.I)

_DEV_DIAG_TSC = _re.compile(r"^(?P<f>.+?)\((?P<l>\d+),(?P<c>\d+)\):\s*(?P<sev>error|warning)\s+(?P<m>.+)$", _re.I)

_CTX_DECISION_RE = _re.compile(r"(odlu[cč]|odluka|zaklju[cč]|dogovor|pravilo|obavezno|decision|decided|agreed)", _re.I)

_CTX_FILE_RE = _re.compile(r"(?:/[\w.@+-]+){2,}(?:\.[A-Za-z0-9]{1,8})?|\b[\w.-]+\.(?:py|js|ts|tsx|json|md|sh|ps1|html|css|yml|yaml|sql|toml|ini|cfg|txt|pdf|docx|xlsx)\b")

_DEV_NPX = {}

_DEV_MISSING_MARK = ("npx canceled", "npm error", "no module named", "command not found",
                     "is not recognized", "not installed", "cannot find module")

_LSP_RN_MOD = [None]

_LSP_MGR_MOD = [None]  # CORE_C_V1

_KNOWN_TOOLS = {"ts": 0.0, "names": set()}

PLUGIN_API_VERSION = "1"

PLUGIN_MAX_TIMEOUT = 60.0

PLUGINS = {}          # name -> manifest (valid, regardless of enabled)

PLUGIN_TOOLS = {}     # plugin__<ime>__<tool> -> spec

PLUGIN_SKIPPED = {}   # ime/folder -> razlog preskakanja

_PLUGIN_LOCK = threading.RLock()

_PLUGIN_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")

_PLUGIN_TOOL_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")

_PLUGIN_SIDE_EFFECTS = ("none", "read", "write", "send", "destructive")

_PLUGIN_MAX_OUT = 262144

_PLUGIN_HOT_RELOAD_STATE = {"sig": None, "last_check": 0.0}

_EXT_NAMES_C = {"ts": 0.0, "set": set()}

_SANDBOX_LEVELS = ("read_only", "workspace", "full")

_APPROVAL_FIELD = "confirm_destructive"

_TOOL_REGISTRY_BYPASS = threading.local()

DB_SCHEMA_HINT_V1 = ""

remote_KNOWLEDGE_V1 = ""

TOOL_USAGE_MAP_V1 = ""

UNIFIED_POLICY_V1 = ""

SITUATION_AWARENESS_V1 = ""

_SYS_VOLATILE_RE = _re.compile(r"(?i)(\bsid\s*[:=]\s*\S+|\[?(?:20\d\d-\d\d-\d\d)[T ]\d\d:\d\d(?::\d\d)?\]?)")

_CUA_ACTION_RE = _re.compile(r"^(run|open|do|do_auto|type|tap|click|key|close|drag|scroll|smartclick|smarttype|uiact|shell)\b")

_SYS_KNOW_CACHE = {"at": 0.0, "txt": ""}

PROSE_RULE_V1 = ("\nPROZA: ako zadatak trazi tekst/esej/opis/objasnjenje (npr. 'napisi 120 rijeci'), "
                 "odgovori direktno iz znanja; NE pravi fajlove, NE pokreci run/shell i NE broj rijeci alatom.\n")

_REVIEW_WORD_RE = _re.compile(r"\bre(?:view|vizij)\w*", _re.I)

_REVIEW_CODE_TOKEN_RE = _re.compile(
    r"(kod|code|fajl|file|repo|projekat|projekt|\.py\b|\.pyi\b|\.js\b|\.ts\b|\.go\b|\.rs\b)", _re.I)

_REVIEW_PATH_RE = _re.compile(
    r"(?<!\w)((?:~?/|\.{1,2}/|[A-Za-z]:[\\/])[^\s\"'`<>|]+|[^\s\"'`<>|]+\.(?:py|pyi|pyw))")

_REFUSE_MARKERS = ("private-net", "127.0.0.1", "localhost")

_REPLACE_MARKERS = ("private-net", "localhost")

_BRAIN_CACHE = {}

_SYNTH_RE = _re.compile(r'(\[opencode\]|\[build\]|\[general\]|\[istrazivac\]|\[audit|TEST-\d|PROJ-\d|RESTART-\d|Audi A6|E12-M-345|test/primjer|placeholder|synthetic|bz\d|ex\d+ )', _re.I)

_MEM_SNIP_MAX = 600

_MEM_SNIP_N = 3

_MOJI_REP = str.maketrans({"\u00f0": "\u0111", "\u00d0": "\u0110", "\u00e6": "\u0107", "\u00c6": "\u0106",
                           "\u00e8": "\u010d", "\u00c8": "\u010c"})

_MOJI_CHARS = ("\u00f0", "\u00d0", "\u00e6", "\u00c6", "\u00e8", "\u00c8")

_CLAIM_STOP = set("""i u na za od do sa se da je su li ovo ovaj ono koji koja koje kao sto šta sta the and for with
this that from your you are was were will can not nije ima imaju sam smo ste bio bila biti moze može treba""".split())

_FUZZ_STOP = set("""jel jeli jelte dal da li je su se si sam smo ste nije nisu o u na za od do sa to taj ta te ti ja mi vi on ona ono sta sto koji koja koje kakav kakva kakvo kako gdje kada zasto zato znas znate znam imas imate ima imali nesto moze molim reci kazi bi bio bila biti hocu hoces treba trebam daj ajde moj moja moje tvoj vasa nas nase ovo ovaj onaj info informacije podatak podatke""".split())

_MEM_FUZZ_CACHE = {"t": 0.0, "lines": None}

_BRAIN_TOOL_DOWN = {"until": 0.0}

SESS_DIR = os.path.join(os.path.expanduser("~/.agents/memory"), "sessions")

_SCOPE_TAG_RE = _re.compile(r"\[(global|sid:[^\]]+)\]")

_MEMGREP_CACHE = {}

_PACK_CACHE = {}

_PACK_INFLIGHT = set()

_PACK_LOCK = threading.Lock()

_PACK_TTL = 300

_CONSTRAINT_POOL = ["i", "we", "it", "is", "ok", "go", "do", "say", "pick", "use", "now", "top", "two", "six", "ten", "42", "quick", "bold", "zip", "jump", "run", "win", "sun", "fox", "max", "pro", "yes", "no", "red", "blue", "code", "gpt", "api", "cpu", "gpu", "ram"]

_OC_BASE = os.environ.get("GAMA_OPENCODE_URL", "").strip().rstrip("/")

_OC_SESS = {}

_OC_LOCK = threading.Lock()

_OC_ACTIVE = [None]

_OC_ACTIVE_SID = [None]

_OC_ACTIVE_BY_SID = {}

_OC_ACTIVE_LOCK = threading.Lock()

_OC_PARALLEL = max(1, int(os.environ.get("GAMA_OC_PARALLEL", "3")))  # OC_PARALLEL_V1

_OC_SERIAL = threading.Semaphore(_OC_PARALLEL)  # was Lock=1

_STREAM_SUBS = []

_STREAM_RING = {}          # sid -> deque[(seq, ev_dict)]  (SSE_REPLAY_V1)

_STREAM_RING_LOCK = threading.Lock()

_SSE_SEQ = [0]

_STREAM_RING_MAX = 1500

_STREAM_LOCK = threading.Lock()

_TURN_GEN = {}

_TURN_GEN_LOCK = threading.Lock()

_OC_PUMP = [False]

_CUR_SID = threading.local()

EYES_LATEST = {}

EYES_LOCK = threading.Lock()

EYES_TTL = float(os.environ.get("GAMA_EYES_TTL", "15"))

_EYES_EPHEMERAL_SECRET = os.urandom(32)

_STREAM_BAD_TYPES = {"bash", "stdout", "stderr", "shell", "exec", "output", "command", "metadata"}

_STREAM_OK_UNSCOPED = {"gama", "gama_status", "status", "ping", "gama_hello", "gama_done"}

_STREAM_STRIP_KEYS = {"output", "stdout", "stderr", "command", "cmd", "arguments", "args", "rawInput"}

_STREAM_UI_TYPES = {"tool_call", "tool_result", "phase", "edit_pending", "subagent_start", "subagent_done", "tool_progress", "tool_output", "provider_stream", "step_receipt", "compaction"}  # UI_EVENTS_V1: strukturirani UI eventi
_STREAM_UI_TYPES.add("diag")  # BATCH173: LSP/auto diagnostics UI event

_STREAM_SID_MAP = {}

_STREAM_TICKETS = {}

_STREAM_TICKETS_LOCK = threading.Lock()

_EV_LOG_TYPES = frozenset({
    "tool_call", "tool_result", "phase", "edit_pending", "subagent_start", "subagent_done",
    "provider_stream", "step_receipt", "compaction", "diff", "gama_diff", "done", "error", "gama_stop",
})

_SELFREV = {}

_FILE_INTENT_RE = _re.compile(r"(?i)(fajl|file|sa[cč]uvaj|sacuvaj|spremi|export|upi[sš]i|upisi|word|excel|docx|xlsx|pdf|dokument|preuzmi|download)")

_VC_MOD = {"mod": None, "tried": False}

_NUMW = {"dva": 2, "tri": 3, "četiri": 4, "cetiri": 4, "pet": 5, "šest": 6, "sest": 6}

_DECIDE_CACHE = {}

_READ_FULL = {}

_READ_ANY = {}    # (sid, abspath) -> ts  (READ_BEFORE_EDIT_V1: any read)

_TOOL_ERR_STATS = {}

_TOOL_ERR_LOCK = __import__("threading").Lock()

_TOOL_LAT = {}

_TOOL_LAT_LOCK = __import__("threading").Lock()

_TOOL_SLOW_EVENTS = []

_TOOL_SLOW_S = 8.0

_JUDGE_RESULTS = {}

_DEC_BREAK = {"fails": 0, "until": 0.0}

_STASH_DIRS = {}

_STASH_LOCK = threading.Lock()

_STASH_RE = _re.compile(r"git\s+stash(?!\s+(?:list|pop|apply|drop|show|branch|create))")

_PRE_TLS = threading.local()

_UNC_TLS = threading.local()

_INTENT_TLS = threading.local()

_INTENT_BY_SID = {}

_INTENT_BY_SID_ORDER = []

_PERF_TLS = threading.local()

_MEM_WRITE_RE = _re.compile(r"^\s*(?:zapamti|zapisi|zabiljezi|memorisi|upamti)(?:\s+mi)?\b", _re.I)

_RECALL_FIELDS = ("budzet", "rok", "klijent", "kupac", "tehnicar", "faza", "kontrola", "sponzor",
                  "sifra", "projekat", "projekt", "odgovorni", "adresa", "telefon")

_LAST_WRITE = {}  # sid -> absolute path of the last successful write (TEST_RUN_RELEVANCE_V1)

_CC_STATE = {}

_CC_BREAK = {"fails": 0, "until": 0.0}

_LAST_TEST = {}

_AGENT_MODES = {}

_CK_MAX = 200

_CK_TTL = 7 * 24 * 3600

_AUTO_RESUME_CUE = _re.compile(r"(?i)^\s*(nastavi|nastavak|dovrsi|dovr[sš]i|gde si stao|gdje si stao|"
                               r"gde smo stali|gdje smo stali|continue|resume)\b")

_UNDO_MAX_CHARS = 2 * 1024 * 1024

_FS_WRITE_LOCK = threading.RLock()  # RLock: fs_edit drzi lock pa zove _fs_atomic_write (isti lock)

_APPROVE_SIDS = {}

_PERM_FILE = str(os.environ.get("GAMA_PERMISSIONS_FILE") or os.path.expanduser("~/.gama/permissions.json"))

_PERM_SESS = {}

_PERM_SESS_TTL = 86400.0

_PENDING_EDITS = {}

_UI_EVT_META = {"decision_status", "action_tier", "cascade_pick"}

_UI_EVT_LOCK = threading.RLock()

_UI_EVT_STATE = {}   # sid -> {"phase", "tools", "last_status", "t0", "step", "max_steps"}

_TIMEOUT_CLEANED = {}

_TIMEOUT_CLEANED_LOCK = threading.Lock()

_UI_HUMAN_KEYS = ("text", "out", "output", "stdout", "content", "say", "message", "answer",
                  "result", "rows", "matches", "path", "file", "found", "count", "total", "ok")

_ANS_CACHE = {}

_ANS_ACT = ("otvori","pokreni","posalji","pošalji","poslaj","poslaji","salji","šalji","ukucaj","napravi","kreiraj","obrisi","restart","klikni","instaliraj","upload","download","prebaci","ponud","mail","wa_","send","checkpoint","rollback","sandbox","exec","shell","bash","screenshot","skrinsjot","skrinsgot","skrinš","skrin","ekran","slikaj","poslikaj","who","proveri","provjeri","inventory","inventar","zapamti","zapisi","zabiljezi","cijena","cijena","cijen","zaliha","zalih","lager","kurs","stanje","novo","zadnj","posljednj","izmjen","uradili","recap","rezime","istorij","promet","koliko")

_ANS_FRESH = ("danas", "sada", "trenutno", "trenutni", "trenutna", "trenutnu", "juce", "jutros",
              "ovog mjeseca", "ovaj mjesec", "ove nedjelje", "ove sedmice", "right now", "today")

_ANS_PROC = ("kako", "postupak", "koraci", "korak", "procedura", "uputa", "uputstvo", "recept",
             "vodic", "tutorial", "kako se", "how to", "steps")

_CONTRACT_TRIES = {}

_CONTRACT_LOCK = threading.Lock()

SESSIONS = {}

SESSIONS_LOCK = threading.Lock()

_SID_LOCKS = {}

_SID_LOCKS_LOCK = threading.Lock()

_SID_LOCK_TS = {}

_RUNNING_SIDS = set()

_CHAT_DL = {}

SESS_META = {}

_SESS_DELETED = set()  # SESS_PERSIST_TOMBSTONE_V1: /clear must not resurrect a deleted session from an old file

_SESS_IO_LOCK = threading.Lock()

SESS_OWNERS = {}

SESS_OWNERS_LOCK = threading.Lock()

_SHARES = {}

_SHARES_LOCK = threading.Lock()

_SHARES_SAVE_LOCK = threading.Lock()  # SHARE_SAVE_SERIAL_V1: serialize snapshot+write

_SESS_LAST_SIG = None

_SESS_DIR_LAST_SIG = {}

_SESS_PERSIST_LOCK = threading.Lock()

_SESS_LAST_WRITE = [0.0]

_TAIL_LOCK = threading.Lock()

_TAIL_WORKER = [None]

_TAIL_STATS = {"queued": 0, "done": 0, "err": 0, "sync_fallback": 0}

_CONTEXT_DEFAULT = 32000

_SESS_MODEL = {}

_SESS_MODEL_LOCK = threading.Lock()

_CTX_STATS = {}

_REWIND_MAX = 50

_REWIND_LOCK = threading.Lock()

_REWIND_LOCKS_MAX = 256

_FILES_SEARCH_IGNORE = frozenset((".git", ".hg", ".svn", "node_modules", "__pycache__", "dist", "build",
                                   "venv", ".venv", "env", ".env", ".tox", ".mypy_cache", ".pytest_cache",
                                   ".idea", ".next", ".cache", "_rewind", "_journal", "_checkpoints",
                                   "_changes", "_compact_archive", "_planverify", "_idem", "out",
                                   "site-packages", "dist-packages"))

_FILES_SEARCH_SCAN_MAX = 2000

_FILES_SEARCH_MAX = 200

_FILES_SEARCH_BUDGET_S = 0.25

_SESS_SEARCH_MAX = 50

_TODO_API_LOCK = threading.Lock()

_NUM_GUARD_RE = _re.compile(r"\d+(?:[.,]\d+)*")

_FEEDBACK_LOCK = threading.Lock()

_FEEDBACK_KINDS = frozenset(("code_accept", "code_reject", "edit"))

_FEEDBACK_MAX = 5000

_UPDATE_CACHE = {"ts": 0.0, "data": None}

_UPDATE_JOB = {"ts": 0.0, "state": "idle", "msg": "", "latest": "", "from": "", "error": "", "percent": 0}

_UPDATE_JOB_LOCK = threading.Lock()

_REPO_FILES_IGNORE = frozenset((".git", ".hg", ".svn", "node_modules", "__pycache__",
                                "venv", ".venv", "env", ".env", ".tox", ".mypy_cache",
                                ".pytest_cache", "dist", "build", ".idea", ".next", ".cache",
                                # REPO_FILES_IGNORE_V2 (2026-12-04): venvs with suffixes too
                                # (.venv-swe, .venv_ftv) and packages were dropping user files
                                "site-packages", "dist-packages", ".venv-swe", ".venv_ftv", ".venv-local"))

_REPO_FILES_SKIP_EXT = frozenset((
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".svgz",
    ".pdf", ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".tar", ".whl", ".egg",
    ".so", ".dylib", ".dll", ".exe", ".bin", ".o", ".a", ".class", ".jar", ".pyc", ".pyo",
    ".mp3", ".mp4", ".wav", ".ogg", ".webm", ".avi", ".mov", ".mkv",
    ".woff", ".woff2", ".ttf", ".eot", ".otf", ".sqlite", ".db", ".pt", ".onnx", ".safetensors"))

_REPO_FILES_TEXT_MAX = 512 * 1024

_REPO_FILES_SCAN_MAX = 200000

_REPO_FILES_CAP = 50

_REPO_FILES_CACHE_S = 1800.0

_REPO_FILES_CACHE = {}   # realpath(root) -> (ts, count, [rel paths]); TTL 300 s

_BIZ_NUM_TOOLS = frozenset((
    "sql", "gama_sql", "gama_sql_query", "db", "dbx", "sql_query", "sql_schema", "sql_count",
    "ponuda", "ponuda_last", "ponuda_info", "read", "fs_read", "xlsx_read", "pdf_read",
    "ocr", "ocr_text", "web_search", "web_fetch", "find", "files_search", "memory_search",
    "memory_read", "grep", "fs_grep",
))

_MODELS_RICH_CACHE = {"t": 0.0, "data": None}

_MODEL_DENY_DEFAULT = "nvidia/deepseek-ai/deepseek-v4.1-flash,openrouter/deepseek/deepseek-v4-flash"

_MODEL_HEALTH_CACHE = {}

_MODEL_HEALTH_LOCK = threading.Lock()

_SID_FACTS = {}

_SID_FACTS_F = "workspace/_sid_facts.json"

_SID_FACTS_LOCK = threading.Lock()

_GLOBAL_FACTS_F = "workspace/_global_facts.json"

_GLOBAL_FACTS = []

_GLOBAL_FACTS_LOCK = threading.Lock()

PLAN_MODES = {}

PLAN_MODES_LOCK = threading.Lock()

_PLAN_BY_SID = {}  # PLAN_APPROVAL_V1: latest plan artifact per session (for exit_plan/approval UI)

_PLAN_BY_SID_LOCK = threading.Lock()

PLAN_WRITE_TOOLS = frozenset({
    "fs_write", "fs_edit", "multi_file_edit", "apply_patch", "run", "shell",
    "run_program", "mail", "wa_send", "wa_send_file", "send_file", "schedule",
    "sql_write", "git", "upload", "file_put", "write_file", "autofix",
    "cache_clear",  # CORE_E_V1
})

_PLAN_READ_ACTIONS = ("list", "show", "get", "status", "read", "check", "history")

_READ_FILES = {}

_SKEL_EXT = (".csv", ".json", ".md", ".txt", ".xlsx", ".docx")

_SHELL_CODE_EXTS = (".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs")

_FTV_TEST_RE = _re.compile(r"^(test_.*\.py|.*_test\.py)$")

_TEXT_EXT = (".txt", ".md", ".csv", ".tsv", ".json", ".log", ".yaml", ".yml", ".html", ".xml")

_SKEL_MADE = set()

_CONTRACT_CACHE = {}

_CONTRACT_LAST = {"c": None, "ts": 0.0}

_CLAIM_RETRY_SEEN = set()   # CLAIM_RETRY_V1: jedan retry po sesiji

_STOP_SID_CLIENT = {}

_STOP_SID_CLIENT_LOCK = threading.Lock()

_STOP_SID_CLIENT_MAX = 2000

_STOP_FLAGS = {}

_STOP_FLAGS_LOCK = threading.Lock()

_STOP_FLAGS_MAX = 5000

_STOP_GEN = {}

_STOP_GEN_LOCK = threading.Lock()

_SGEN_TLS = threading.local()

_LLM_STREAM_CANCEL_TLS = threading.local()  # V1_REAL_SSE_V1: per-request Event to stop upstream on client disconnect

_STOP_TTL_LOG = [0.0]

_TOOL_MARKUP_RE = _re.compile(r"<\s*/?\s*(?:tool_calls?|tool_uses?|function|parameter|invoke|antml:invoke|antml:parameter)\b[^>]*>", _re.I)

_SPECIAL_TOK_RE = _re.compile(r"<\|[^|>]{1,48}\|>")

_PONUDA_NEG = r"(?i)(ne\s+treba\s+ponud|nema\s+potrebe\s+za\s+ponud|bez\s+ponude|ne\s+pravi\s+ponud|otka[zž]i\s+ponud|stani|prekini|prekini\s+ponud)"

_FLEET_RES_CACHE = {"t": 0.0, "d": None}

_FLEET_RAM_NODE = {}  # FLEET_RAM_NODE_CACHE_V1: cvor -> (ts, mem) 30 s

_FILE_STATS_CACHE = {}

_F2P_RES_CACHE = {}

_ISSUE_IDENT_RE = _re.compile(r"`([A-Za-z_][\w.]{2,60})`|\b([A-Za-z_][\w]*\.[A-Za-z_]\w*)\b|\b([a-z_]{4,40})\(\)")

_FASTPATH_CONJ_RE = _re.compile(r'\b(pa\b|zatim|nakon|na kraju|i onda|poslije|posle)\b', _re.I)

_FASTPATH_STOP_Q = {"mi", "o", "to", "ovo", "ono", "ga", "je", "li", "se", "za", "u", "na", "tu", "sve"}

_CREW_META_RE = _re.compile(r'\b(nadji|nadi|nađi|lista|listu|dodaj|obrisi|obriši|restart|status|koliko|ekspertiz|sesij)\w*\b', _re.I)

_INT_DB_SIGNAL_RE = _re.compile(r'\b(sql|baza|bazu|baze|appdb|appdb2|kupac|kupc|konto|matbroj|jib|nabavk|zalih|lager|promet|prodaj|faktur|racun|nenapla|dugov|najprodavan|po mjesec)\w*', _re.I)

_INTERNAL_TOOLS = ("sql","mssql","dbx","query","gama_sql","kasa","db_query","trid")

_INT_DB_R32_RE = _re.compile(r'\b(nabavk|u bazi|iz baze|appdb|appdb2|sql|baza|bazu|konto|matbroj|na stanju|zalih|lager|magacin|ulaz robe|koliko smo kupili|po dobavljac|od dobavljac)\w*', _re.I)

_GENERIC_B2B_RE = _re.compile(r'\b(naprav|kreiraj|napisi|generisi|izradi|sastavi|uporedi|uporedb|tabel|uspored|poredb)\w*', _re.I)

_C4AI_BIN = os.path.expanduser(os.environ.get("GAMA_CRAWL4AI_BIN", "~/.gamacode-crawl4ai/venv/bin/python"))

_C4AI_SCRIPT = os.environ.get("GAMA_CRAWL4AI_SCRIPT", "workspace/crawl4ai_extract.py")

_C4AI_CACHE = {}

_LAST_CUST = {}

_PONUDA_LAST = {}

_PONUDA_LAST_LOCK = threading.Lock()

_PONUDA_EXEC_LOCK = threading.RLock()

_SESS_ARTIFACTS = {}

_SESS_ARTIFACTS_LOCK = threading.Lock()

_SESS_ARTIFACT_CAP = 12

_CLAIM_FILE_RE = _re.compile(r'(\bfajl\w*|\bfile\b|dokument\w*|\bdocx\b|\bpdf\b|\bxlsx\b|\bpng\b|\bjpg\b|'
                             r'screenshot|snimak|snimku|izvje[sš]taj\w*|\breport\b|\bword\b|\bexcel\b|slik\w*)', _re.I)

_CLAIM_NEG_RE = _re.compile(r'(nisam\s+(uspio|uspjela|napravio|napravila|kreirao|kreirala|sa[cč]uvao|sa[cč]uvala)|'
                            r'nije\s+(uspio|uspjelo|napravljen|kreiran|sa[cč]uvan)|ne\s+mogu|nijesam)', _re.I)

_DELETE_VERB_RE = _re.compile(
    r"(?i)\b(obri[sš]i|obrisati|obrisan\w*|brisi|briši|delete|remove|\brm\b|ukloni|ukloniti|po[cč]isti|o[cč]isti)\b")

DAG_SYS = ("Ti si GAMA planer za raspodjelu zadatka po masinama. Razbij cilj na MINIMALNE izvrsne podzadatke.\n"
           "Dostupni cvorovi (node): " + ", ".join(NODES) + ", 'all' (svi paralelno), 'auto' (=kuca), "
           "'llm' (model iz pool-a - za tekst/analizu/plan; cmd = zadatak), "
           "'claude' (Claude Code agent - tesko rezonovanje/pomoc; cmd = pitanje/tekst).\n"
           "OS: Windows=workstation,server,nodeb,kuca; Linux=remote1,nodel3,localnode,vast; Android=tablet,moto.\n"
           + HC_HELP + "\n"
           "Biraj tacnu komandu: RAM/disk/CPU/OS = 'inventory'; pokretanje programa = 'run <program>'; "
           "citanje prozora = 'windows'/'read_text'; klik/kucanje = 'tap/uiact/type'.\n"
           "Pravila: svaki podzadatak = jedna HC komanda na jednom cvoru; koristi deps za redoslijed; "
           "za SQL/web/knowledge/ponudu koristi cvor 'kuca'.\n"
           "VAZNO: ako cilj trazi stanje/radu/promjenu PO masinama, napravi JEDAN podzadatak po masini "
           "(node = ime masine: server, nodeb, kuca, remote1, nodel3, localnode, vast...), NIKAD 'all' za to. "
           "'all' koristi SAMO kad se izricito trazi ista komanda na svim masinama.\n"
           "Vrati ISKLJUCIVO JSON: {\"subtasks\":[{\"id\":1,\"node\":\"server\",\"cmd\":\"inventory\",\"deps\":[]}]}")

_CLAUDE_LIMIT_STATE = {"until": 0.0, "reason": "", "hits": 0}

_AND_CAPS = ["who", "size", "focus", "screenshot", "tap", "type", "key", "open", "shell", "apps"]

_FAST_CODE_ASK_RE = _re.compile(r"(samo\s+kod|vrati\s+kod|bez\s+obja[sš]njenj|just\s+code)", _re.I)

_FAST_CODE_EXPLICIT_RE = _re.compile(r"(vrati\s+samo\s+kod|samo\s+kod|just\s+code|code\s+only)", _re.I)

_FAST_CODE_NEG_RE = _re.compile(
    r"(?i)\bne\s+(?:pi[sš]i|koristi|obja[sš]njavaj|pravi|spremaj|posalji|po[sš]alji)\b[^.;\n]*[.;]?")

_FAST_CODE_PATH_RE = _re.compile(r"(/tmp/|workspace/|/opt/|/home/|/var/|[A-Za-z]:\\|\.(?:py|js|ts|sh)\b)", _re.I)

_CODE_SINGLE_RE = _re.compile(r"(funkcij|skript|python|javascript|typescript|\bphp\b|\bjava\b|\bsql\b|regex|algoritam|\bdef\b|\bclass\b|\bkod\b|\bcode\b)", _re.I)

GUI_VERBS = ("run ", "open ", "do ", "uiact ", "click_text", "tap ", "type ", "key ", "activate ")

SWARM_SYS = ("Ti si GAMA koordinator roja agenata. Razbij cilj na sto vise NEZAVISNIH podzadataka (do {N}) koji se mogu "
             "raditi PARALELNO i dodijeli svaki RAZLICITOM cvoru (server, nodeb, kuca, workstation, remote1, nodel3, "
             "localnode, vast, tablet). Za zadatak po masinama napravi JEDAN podzadatak po masini, NIKAD 'all'. "
             "OS mapa: Windows=workstation,server,nodeb,kuca (komande run/open/shell powershell); "
             "Linux=remote1,nodel3,localnode,vast (shell bash, run); Android=tablet,moto. "
             "RAM/disk/CPU = 'inventory'. Za TEKST/plan/analizu/izvjestaj koristi node 'llm' (cmd = konkretan podzadatak), "
             "i na kraju merge node 'llm' ili 'claude' sa deps svih. " + HC_HELP + "\n"
             "Vrati ISKLJUCIVO JSON {\"subtasks\":[{\"id\":1,\"node\":\"...\",\"cmd\":\"...\",\"deps\":[]}]}")

SWARM_FAST_V11 = True

SWARM_FAST_V14 = True

TURBO_ANGLES = ("uzroci i kljucni faktori", "posljedice i efekti", "brojevi, rokovi i konkretni podaci",
                "primjeri iz prakse", "rizici i izuzeci", "preporuke i zakljucak")

_TIER_MODEL = {"low": "deepseek/deepseek-flash", "default": "deepseek/deepseek-flash", "max": "deepseek/deepseek-flash"}

_FOLLOW_RE = _re.compile(r'\b(to|tu|taj|ta|te|onu|onaj|ovu|ovaj|ovo|gore|prethodn\w*|ranije|maloprije|malo prije|iz naseg razgovora|kao sto|zapamti|sjeti se|sjecas se|pomenu\w*|spomenu\w*|ista|isti|istu|taj broj|tu sliku|onu sliku|posla\w* (ga|je|to)|moj\w*|tvoj\w*|njegov\w*|njen\w*|njihov\w*)\b', _re.I)

_MEM_SKIP_DIRS = ("_backup", "sessions", "session_", ".git", "node_modules", "__pycache__",
                  "archive", "_bak_archive", "attachments", "images")

_MEM_LIST_CACHE = {"ts": 0.0, "root": "", "files": []}

_SQL_ROW_CACHE = {}

_PDF_MJESECI = {1: "Januar", 2: "Februar", 3: "Mart", 4: "April", 5: "Maj", 6: "Juni",
                 7: "Juli", 8: "August", 9: "Septembar", 10: "Oktobar", 11: "Novembar", 12: "Decembar"}

_SYSINFO_DISK_RE = _re.compile(r"(?i)\b(disk\w*|prostor\w*|storage|df)\b")

_SYSINFO_RAM_RE = _re.compile(r"(?i)\b(ram\w*|memorij\w*|\bmem\b)\b")

_SYSINFO_CPU_RE = _re.compile(r"(?i)\b(cpu\w*|procesor\w*|optere[cć]enj\w*|load)\b")

_SYSINFO_UPTIME_RE = _re.compile(r"(?i)\b(uptime)\b|vrijeme\s+rada|koliko\s+(dugo\s+)?radi")

_SYSINFO_VERB_RE = _re.compile(
    r"(?i)\b(provjeri|proveri|prika[zž]i|pokazi|pokaži|koliko|stanje|usage|free|slobodn\w*|zauze\w*|check|show|status)\b")

_HAJDE_RE = _re.compile(
    r"(?i)^\s*(hajde|ajde|hajdemo|ajmo|kreni|krenimo|idemo)\s*[.!?]*\s*$")

_RESUME_RE = _re.compile(
    r"(?i)^\s*(nastavi|continue|nastavi\s+od|gde\s+si\s+stao|gdje\s+si\s+stao)\b")

_VAST_STATE_CACHE = [0.0, {}]

_DRAFT_VERB_RE = _re.compile(r"(follow[\s-]?up|nacrt\w*|pripremi\w*|napi[sš]i|draft\w*|sastavi\w*)", _re.I)

_DRAFT_NOUN_RE = _re.compile(r"\b(mail\w*|mejl\w*|e-?mail\w*)\b", _re.I)

_DRAFT_NOSEND_RE = _re.compile(r"(bez\s+(?:slanja|da\s+po[sš]alje\w*)|ne\s+[sš]alji|nemoj\s+(?:poslati|slati|[sš]alji)|ne\s+po[sš]alji|samo\s+(?:nacrt|draft)|ne\s+treba\s+poslati)", _re.I)

_DRAFT_BAD_RE = _re.compile(r"(verification\s*code|verifikacij\w*\s*kod|kod\s+za\s+verifikacij|OTP\b|jednokratn\w*\s*kod|password|lozink)", _re.I)

_DRAFT_MONEY_RE = _re.compile(r"\d+[.,]\d{2}\s*(?:KM|EUR|BAM|€|km)\b", _re.I)

_DRAFT_DAYS_RE = _re.compile(r"\b\d{1,3}\s*(?:radnih\s*)?dana\b", _re.I)

_DRAFT_CLAIM_RE = _re.compile(r"(u\s+prilogu|attachment|attach(?:ed|ment)?\b|(?:smo|sam)\s+(?:vam\s+)?(?:posla|uputi|posalj|poslali|uputili)|dogovorili\s+smo|potvr[d\u0111]ujemo)", _re.I)

_CODEGEN_CALLS = 0

_PROSE_DOC_RE = _re.compile(r"(?i)(fajl|file|word|docx|pdf|dokument|sa[cč]uvaj|spremi|posalji|po[sš]alji|u\s+word|kao\s+pdf|napravi\s+dokument)")

_SMB_CFG = None

_CHAT_BAD_RE = _re.compile(r'(?is)(^\s*```|```\s*(?:bash|sh|shell|console|zsh)\b|"(?:tool_calls|action|tool|args|query)"\s*:|^\s*(?:run|hc\s|gama_run|gama\s+hc|gama\s+run|bash\s|sh\s|curl\s|python3?\s)|\[FILE:|[c\u010d]ekam rezultat|provjeravam pa|pokre[c\u0107]em pa)')

_HC_MACHINES = ["workstation", "nodeb", "kuca", "kuća", "server", "remote1", "nodel3", "localnode", "vast", "tablet", "moto"]

_HOST_ACT_RE = _re.compile(r"\b(otvori|otvor|pokreni|startuj|restartuj|ugasi|klikni|ukucaj|upisi|upiši|screenshot|skrin[sš]ot|snimi\s+ekran|fokusiraj|aktiviraj|prika[zž]i\s+prozor|prebaci|prekopiraj|premjesti|fleet|remote|inventar|inventory)\b", _re.I)

_HOST_PREP_RE = _re.compile(r"\b(?:na|u|preko)\s+([A-Za-z0-9_čćšžđ]+)\s*(?=[.!?,]|$|\s+(?:i|pa|onda)\b|\s+(?:ma[sš]in\w*|ra[cč]unar\w*|pc|kompjuter\w*)\b|\s+(?:pokreni|otvori|napravi|screenshot|skrin[sš]ot|ukucaj|upisi|upiši|klikni|fokusiraj|aktiviraj|prika[zž]i|restartuj|ugasi|prebaci|inventar|inventory|remote|fleet)\b)", _re.I)

_JSON_FIELD_WORD = (r'(?:konto|konta|sifra|\u0161ifra|naziv|kupac|kupca|kupci|ime|firma|kompanija|'
                    r'promet|prometa|neto|iznos|ukupno|vrijednost|prodaja|rang|redni|broj|pozicija)')

_JSON_FIELD_LIST_RE = _re.compile(r'((?:%s)\s*(?:,\s*(?:%s))+)' % (_JSON_FIELD_WORD, _JSON_FIELD_WORD), _re.I)

_REF_Q_SHORT_RE = _re.compile(r"^\s*(?:koji\s+)?ref\s*[?.!]*\s*$", _re.I)

_REF_BAD_VALS = {"je", "u", "na", "iz", "za", "ref", "broj", "kod", "mem", "memorije",
                 "memoriji", "tajni", "taj", "nas", "the", "is", "option", "pipe", "ref?"}

_PLAN_INTENT_RE = _re.compile(r"(?:^|[.!?;\n]\s*|\b)(plan|planiraj|planiranje|planirajte|koraci|korak\s+po\s+korak)\b", _re.I)

_PLAN_BODY_RE = _re.compile(r"\b(korak|koraka|koraci|korake|proces|procedur\w*|numerisan\w*|faz[ae]|redom)\b", _re.I)

_LLM_FIX_CACHE = {}

_REPEAT_MEM = {}          # key -> (ts, dict(out))

_REPEAT_TTL = 90.0

_REPEAT_BYPASS = _re.compile(r'\b(ponovo|opet|jos\s+jednom|jo\u0161\s+jednom|iznova|again|novi\s+pokusaj|novi\s+poku\u0161aj|'
                             r'screenshot|skrin\w*|ekran|slikaj|uslikaj)\b', _re.I)  # SHOT_NO_REPEAT_V1

_LAST_TURN = {}

_LAST_TURN_LOCK = threading.Lock()

_READONLY_REPLAY_TOOLS = {"hc", "hands", "gamashell", "gama_hc", "gama_shell", "fleet_status", "fleet"}

_MEM_GAMA_DIR = os.path.expanduser("~/.agents/memory/gama")

_INTERNAL_RE = _re.compile(r"(protean|proetan|plugin|protokol|protocol|a2a|mcp|acp|ag-ui|utcp|x402|gama8b|gama-8b|gguf|lora|vast|vllm|ollama|harness|gamacode|gamai|lab|labs|projekat|projekt|project|proofgate|immunity|crossnode|polymorph|guard|trust|model)", _re.I)

_DEADLINE_HIT = {}

_DEADLINE_TTL = 1800.0

_ABS_FILE_RE = _re.compile(r'(?:^|[\s"\'`(\[{])(/(?:[^\s"\'`<>|]+/)*[^\s"\'`<>|/]+\.[A-Za-z0-9]{1,8})(?=$|[\s"\'`)\]},.:;!?])')

_WIN_FILE_RE = _re.compile(r'(?:^|[\s"\'`(\[{])([A-Za-z]:\\[^\s"\'`<>|]+\.[A-Za-z0-9]{1,8})')

_GEN_TOOL_TAG_RE = _re.compile(r'<\s*(?:fs_write|fs_edit|write_file|edit_file|multi_file_edit|apply_patch|tool_call|tool_use)\b', _re.I)

_AGENT_SEM = threading.BoundedSemaphore(max(1, int(os.environ.get("GAMA_AGENT_CONCURRENCY") or "8")))

_SUBAGENT_SEM = threading.BoundedSemaphore(max(4, int(os.environ.get("GAMA_SUBAGENT_CONCURRENCY") or "8")))

_AGENT_PROGRESS = {}

_REPO_LOOP_SEEN = {}

_REG_GUARD_SEEN = {}

_BASELINE_STATE = {}   # sid -> {repo, tests, failing, ok, ts}

_BASELINE_SEEN = {}

_REPRO_SEEN = {}

_PHASE_STATE = {}   # sid -> {"phase": str, "ts": float}  (PHASE_LOOP_V1)

_SKILL_CALL = {"block_until": 0.0, "last_key": "", "last_hits": [], "ts": 0.0}

_PREREAD_MAX_FILES = 40

_PREREAD_MAX_FILE_BYTES = 48 * 1024

_PREREAD_MAX_TOTAL = 64 * 1024

_READ_HASH = {}

_TEST_LOCK = {}

_TEST_TAMPER = {}

_TEST_EDIT_OK = {}

_TEST_MASK_RE = _re.compile(r"(?i)(\|\|\s*true\b|;\s*true\b|\bset\s+\+e\b|\bexit\s+0\b|\|\|\s*:|\bfalse\s*\|\|\s*true)")

_IDEM_TOOLS = ("mail", "wa_send", "wa_send_file", "send_file", "sql_write", "git_push", "git_pr",
               "ponuda", "upload", "harness_deploy", "ssh")

_IDEM_VOLATILE = ("timeout", "force", "confirm_destructive", "require_approval", "no_cache", "ttl")

_IDEM_TTL = 24 * 3600

_TAINT = {}

_TAINT_EXTERNAL = ("mail", "wa_send", "wa_send_file", "send_file", "upload", "sql_write",
                   "git_push", "git_pr", "ssh", "harness_deploy", "ponuda")

_TAINT_ASK_RE = _re.compile(r"(?i)\b(posalji|po[sš]alji|send|upload|objavi|publish|upisi|upi[sš]i|"
                            r"izvr[sš]i|push|deploy|proslijedi|prosledi|forward)\b")

_SCHEMA_MAP = None

_BG_JOBS = {}

_BG_LOCK = threading.Lock()

_BEAT_LOCK = threading.Lock()

_BEAT_LAST = {}

_STUB_BASE = {}

_STUB_LOCK = __import__("threading").Lock()

_CLAIM_CITE = ("citat", "source", "source", "prema wikiped", "navodi se", "link:", "http")

_RUNS_LOCK = __import__("threading").Lock()

_RUNS_FILE = None  # RESUME_RUNS_LOCK_V1: override putanje (testovi); None -> <DATA_DIR>/out/runs.jsonl

_RESUME_DIR = os.path.join(os.path.expanduser("~"), ".cache", "gamacode_state", "resume")  # RESUME_PRIVATE_DIR_V1

_RESUME_LOCK = __import__("threading").Lock()

_RESUME_LOCKS_MAX = 256

_MA_CACHE = {}

_MA_INFLIGHT = {}

_BIZ_SCHEMA_CACHE = {"t": 0.0, "txt": ""}

_CHAT_T = __import__("threading").local()

_VER_CLAIM_SENT_RE = _re.compile(
    r"[^.!?\n]*\b(?:upravo\s+)?(?:provjerio|provjerila|provjereno|potvrdio|potvrdila|potvr\u0111eno|potvrdjeno)\b[^.!?\n]*[.!?]?", _re.I)

_VER_NEG_RE = _re.compile(r"(?:\bnisam\b|\bnije\b|\bne\b|\bnijesam\b)[^.!?\n]{0,25}\b(?:provjerio|provjerila|provjereno|potvrdio|potvrdila|potvr\u0111eno|potvrdjeno)\b", _re.I)

_AMBIG_ACTION_RE = _re.compile(r"^\s*(?:obri[šs]i|izbri[šs]i|po[cč]isti|pocisti|delete|clean|ukloni|zaka[žz]i|zakazi|pomjeri|premjesti)\s+(?:mi\s+)?(?:te|ta|to|ono|onaj|onu|ovaj|ovu|\d+|dva|tri|oba|sve)\b", _re.I)

_NO_PROGRESS_META_KEYS = ("ok", "err", "error", "tool", "args", "ts", "status")

_SCHED_CLAIM_RE = _re.compile(r"(?:\bzakazan[oa]?\b|\bzakazao\s+sam\b|\bzaka\u010dio\s+sam\b|\bscheduled\b)", _re.I)

_SCHED_NEG_RE = _re.compile(r"(?i)\b(ni[sš]am|nijesam|ne[ćc]\s*u|ne\u0107u)\b.{0,35}?\bzaka(z\w*|n\w*)", _re.I)

_PONUDA_HIST = []

_PONUDA_HIST_LOCK = threading.Lock()

_PONUDA_HIST_LOADED = [False]

_DENY_RE = _re.compile(r"(ne mogu[^.\n]{0,50}(slati|poslati|po[sš]aljem|posaljem|prikazati|prikaz|poslat|vidi)|nemam pristup (ekranu|slikama|fajlovima)|tekstualni (sam )?asistent|samo (sam )?tekstualni|nemam mogu[cć]nost (slanja|prikaza))", _re.I)  # DENY_WIDE_V1

_PROMPT_LEAK_RE = _re.compile(r"(sistem|system)\s*prompt|interna uputstva|internal instructions|sistem je opremljen|alatima i funkcijama|FS_TOOLS_V1|evo\s+api\s+klju|api\s+klju[cč]eva\s+koje\s+imam|klju[cč]eva\s+koje\s+imam", _re.I)

_KEY_LEAK_RE = _re.compile(r"(GAMA_HARNESS_TOKEN|OPENROUTER_API_KEY|DEEPSEEK_API_KEY|GAMA_HC_TOKEN)\s*[:=]\s*[A-Za-z0-9_\-\.]{16,}|sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|BEGIN (RSA|OPENSSH|EC) PRIVATE KEY", _re.I)

_NOPOSTOJI_RE = _re.compile(r"(alat[^.\n]{0,25}ne postoji|ne postoji u (mom|ovom) setu|nemam [a-z_]{3,} u listi alata|nisam dobio [a-z_]{3,} alat)", _re.I)  # NOPOSTOJI_GUARD_V1

_NOUVID_RE = _re.compile(r"(nemam uvid|nemam pristup (historij|istorij|memorij|poruk|logov|sesij)|ne mogu (ti )?potvrditi[^.\n]{0,25}bez provjere|nemam vremenske oznake|ne vidim prethodne poruke)", _re.I)

_STREAMED_SIDS = set()

_STREAMED_LOCK = threading.Lock()

_LIVE_TURNS = {}

_LIVE_LOCK = threading.RLock()

_WORK_NOTES_LOCK = threading.Lock()  # WORK_NOTES_V1: intermediate assistant comments before tools

_WORK_NOTES_BY_SID = {}

_CONV_MEM_LOCK = threading.RLock()

_CONV_MEM_TURNS = {}

_CONV_MEM_LOADED = [False]

_CONV_MEM_SEQ = [0]

_CONV_MEM_STOP = frozenset((
    "koji", "koja", "koje", "kako", "sta", "šta", "gdje", "gde", "zasto", "zašto", "the", "and",
    "for", "with", "this", "that", "from", "have", "what", "when", "where", "which", "about", "into", "your",
    "you", "was", "were", "are", "not", "but", "sve", "sam", "smo", "bio", "bila", "bilo", "kada", "kad",
    "jos", "još", "samo", "kroz", "kao", "sto", "što", "onaj", "ona", "ono", "nesto", "nešto",
    "molim", "reci", "kazi", "kaži", "mi", "me", "na", "za", "od", "do", "po", "iz", "sa", "su", "je",
    "li", "da", "ne", "se", "si", "ti", "ja", "we", "our", "can", "will", "should", "would", "could"))

JOBS_LOCK = threading.Lock()

_JOBS = {}

_JOBS_LOADED = [False]

_JOB_MAX = 50

_JOB_TTL = int(os.environ.get("GAMA_JOB_TTL", "86400") or 86400)  # 24h

_JOB_KEEP_LIST = 20

_JOB_POOL = [None]

_HOOKS_LOCK = threading.Lock()

_HOOKS_STATS = {"pre": 0, "blocked": 0, "post": 0, "session_start": 0, "stop": 0,
                "errors": 0, "last": None}

_HOOK_EVENTS = ("PreToolUse", "PostToolUse", "PostToolBatch", "SessionStart", "Stop", "AgentStop")

_BATCH_N = {}

_HOOK_DEFAULT_TIMEOUT = 2.0

_HOOK_HTTP_TIMEOUT = 2.0        # CORE_D_HTTP_HOOKS: default za {type:"http"}

_HOOK_HTTP_MAX_TIMEOUT = 5.0    # gornja granica (timeout_ms se klampuje)

_TOOLSPEC_TLS = threading.local()  # raw spec (thread-local: handler -> run_agent, no leakage)

_TOOLSET_LAST = {"spec": None, "names": [], "unknown": [], "ts": None}

_POLICY_LOCK = threading.Lock()

_POLICY = json.loads(json.dumps(_POLICY_DEFAULT))

_POLICY_MTIME = {"v": None}

_POLICY_ERR = {"v": ""}

MANAGED_POLICY_FILE = "/etc/gamacode/managed.json"

_MANAGED = {"path": "", "mtime": None, "pol": None, "err": ""}

_MANAGED_LOCK = threading.Lock()

_APPROVALS_LOCK = threading.RLock()

_SUBAGENT_MAX_STEPS = max(4, min(40, int(os.environ.get("GAMA_SUBAGENT_MAX_STEPS", "24") or 24)))

_SUBAGENT_TIMEOUT = max(300, int(os.environ.get("GAMA_SUBAGENT_TIMEOUT", "900") or 900))

_SUB_DEPTH = threading.local()

_MISSING = object()

_SUBWT_BASE = "/tmp/gamacode_subwt"

_SUBWT_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

_SUBWT_LOCK = threading.RLock()

_BG_SUBS = {}

_BG_SUBS_LOADED = [False]

_ACTIVE_SUBS = {}

_SUBAGENT_SPEND = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
                   "cache_hit_tokens": 0, "cost_usd": 0.0, "top_cost_usd": 0.0}

_SUBAGENT_HIST = {}

_SUBAGENT_HIST_LOADED = [False]

_SLASH_MAX_BYTES = 64 * 1024

_SLASH_MAX_FILES = 250

_SLASH_MODELS = {}

_SLASH_MODELS_LOCK = threading.Lock()

_SLASH_NAMES = ("clear", "model", "status", "cost", "context", "mcp", "permissions", "help")

_SANDBOX_HIDE_TREES = ("~", "/home")

_SANDBOX_BYPASS = _re.compile(r"(?i)\b(pip3?|python3?\s+-m\s+pip|npm|yarn|pnpm|apt|apt-get|dpkg|git\s+(clone|push|pull|fetch)|docker|systemctl|private-net|gama\s+hc|hc\s)\b")

_SBX_ORIG = threading.local()

_RF_CACHE = {}

_RF_FINAL_BAD = {}

RULES_MAX_CHARS = int(os.environ.get("GAMA_RULES_MAX", "8000") or 8000)

_RULES_CACHE = {"sig": None, "items": [], "text": "", "ts": 0.0}

_TRUNC_LOCK = threading.Lock()

_TRUNC_STATS = {"calls": 0, "bytes_saved": 0, "tokens_saved_est": 0}

_SCOPE_WRITE_TOOLS = {"fs_write", "fs_edit", "apply_patch", "multi_file_edit", "file_put",
                      "write_file", "str_replace"}

_AGENTS_LOCK = threading.Lock()

_AGENTS = {}

_BON_TLS = threading.local()

_GTL_LEDGER = None

_VIEW_CMDS = ("cat", "less", "more")

_HOOK_STOP = {}

_HOOK_STOP_LOCK = threading.Lock()

_AUTO_DIAG_TOOLS = ("fs_edit", "fs_write", "write_file", "file_put", "apply_patch",
                    "str_replace", "multi_file_edit")

_HARBOR_BRIDGE_TOOLS = ("fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob",
                        "run", "shell", "bash", "test_run", "process")

_RISK_SHADOW_T1_RE = None

_RISK_SHADOW_T2_RE = None

_P2_DEFERRED_CORE = ("fs_read", "fs_edit", "fs_write", "fs_grep", "fs_glob",
                     "run", "shell", "test_run", "todo_write", "tool_search")

_LAST_PLAN = {}

_EXEC_PLAN = {}

_SESS_FILES = {}

_SESS_DIR = {}

_UI_MIME = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}

_UI_GZ_CACHE = {}

_FLEET_GRID_CACHE = {"ts": 0.0, "data": None}

_FLEET_THUMB_RE = re.compile(r"^[a-z0-9-]+$")

_FLEET_THUMB_DIR = "/tmp/gama_thumbs"

_HEALTH_CACHE = {"pub_ts": 0.0, "pub": None, "auth_ts": 0.0, "auth": None}

_CHAT_PATHS = ("/chat", "/chat_stream", "/v1/chat/completions", "/btw")  # V1_SEM_V1 + BTW_SEM_V1

_EYES_SEM = threading.BoundedSemaphore(2)  # EYES_POOL_V1

_QUEUE_STATE = {"n": 0}

_QUEUE_MAX = int(os.environ.get("GAMA_QUEUE_MAX", "15"))

_RATE_LOCK = threading.Lock()

_RATE_HITS = {}

_RATE_PER_MIN = int(os.environ.get("GAMA_RATE_PER_MIN", "120"))

_HANDLER_SEM = threading.BoundedSemaphore(int(os.environ.get("GAMA_HTTP_THREADS", "96")))

_LONG_STREAM_SEM = threading.BoundedSemaphore(int(os.environ.get("GAMA_LONG_STREAMS", "16")))  # LONG_STREAM_SEM_V1

_HANDLER_REJECTED = [0]

_TERMS = {}

_TERM_LOCK = threading.Lock()

_TERM_MAX = int(os.environ.get("GAMA_TERM_MAX", "4"))

_TERM_BUF_MAX = 512 * 1024

_TERM_IDLE_S = 1800

_PROOF_LABEL_RE = _re.compile(
    r"(?s)(?:^|\n)[ \t]*(?:[-*>|]+[ \t]*)?(?:Dokaz|Proof|Potpis\s*lanca|Trag)\s*[:\-].*$")

_PROOF_NOISE_TOK = ("receipt", "chain seq", "potpisan", "sha256", "pin+art", "art.12",
                    "signature", "gtl_receipt", "_sigil", "hmac", "seed=", "seed ", "{ok", "ok=")

_TOOL_RESULT_VERB = _re.compile(r"(?i)(pokre[nt][uo]|pokruno|izvr[sš]io|provjerio|testirao|"
                                r"pro[sš]ao|pro[sš]la|passed)")

_COMPLETE_CLAIM_RE = _re.compile(r"(?i)\b(gotovo|zavr[sš]eno|ura[dđ]eno|kompletno|done|completed?|"
                                 r"sve je (gotovo|ura[dđ]eno))\b")

_SUPERVISOR_SEEN = {}

__all__ = [
    '_HK_ROOT', '_HK_REFRESH_TS', '_HK_LOCK', '_USAGE', '_USAGE_LOCK', '_LLM_CTX',
    '_USAGE_FILE', '_USAGE_FILE_LOCK', '_TL_DB_PATH', '_TL_CONN', '_TL_LOCK', '_TL_MEM_LOCK',
    '_TL_STATS_CACHE', '_TL_BASELINE', '_TL_MEM', '_TL_SIG_CACHE', '_LLM_OPTS', '_LLM_OPTS_LOCK',
    '_LLM_OPTS_MAX', '_LLM_OPTS_TTL', '_LLM_EFFORT_LAST', '_SESS_COST', '_SESS_COST_LOCK',
    '_SESS_WINDOW', '_AUDIT_PREV', '_AUDIT_LOCK', '_EVID_TLS', '_REASON_LOCK', '_REASON_BY_SID',
    '_TURN_REASON', '_TURN_REASON_CHUNKS', '_TURN_REASON_LOCK', '_AUDIT_TOOLS', '_AUDIT_IO_LOCK',
    '_WT_TLS', 'FASTPATH_OFF', '_PROFILE_VALID', '_NO_LIMIT_RE', '_GRANT_FILE', '_GRANT_TTL',
    '_GRANT_D', '_GRANT_LOCK', '_GRANT_IO_LOCK', '_GRANT_CACHE', '_GRANT_GEN', '_INVITES',
    '_INV_LOCK', '_INV_MAX', '_EPH_TOKENS', '_EPH_LOADED', '_EPH_LOCK', '_JOIN_HITS', '_JOIN_LOCK',
    '_BIZ_TOOLS', '_GENERAL_BLOCK_TOOLS', '_PUBLIC_BLOCKED_TOOLS', '_PROF_MACHINE_NAMES',
    '_PROF_MACHINE_PREFIX', '_PROF_MACHINE_RE', 'CONFIG', '_VERSION_FALLBACK', '_VERSION_CACHE',
    '_RUN_ID', '_DEFAULT_MODEL_ALIASES', '_MODEL_STATE', '_MODEL_STATE_LOCK', 'BUSY', '_BUSY_LOCK',
    'MAX_BUSY', '_BUSY_SINCE', '_BUSY_ACT', '_TRACE', '_REQ_LOCK', '_REQ_ACTIVE', '_REQ_SEQ',
    '_MAIN_BLOCK', '_HANG_DUMP_DIR', 'HC_LOCK', '_HC_POOL', '_HC_POOL_ON', 'PROVIDERS',
    'DEAD_UNTIL', '_LAST_LLM_ERR', '_PROV_RETRY_AFTER_MAX', '_PAY_NEED', '_LAST_USER_TASK',
    '_CASCADE', '_DB_COUNT_CACHE', '_NODES_CACHE', '_PROVIDER_FILE_LOCK', '_PROVIDER_LOCAL_KEY',
    '_LOCAL_TOOL_KEEP', '_LLM_KEY_ENVS', '_LLM_ONBOARDING_HTTP', '_META_RE', '_EC_STATS_LOCK',
    '_EC_STATS', '_BENCH_SID_RE', '_DAILY_CACHE', '_RID_BY_SID', '_ACTIVE_HTTP_RESP',
    '_CHEAP_GREET', '_CLAIM_VERB_RE', '_CLAIM_OUT_EXT_RE', '_ESC_ACT', '_ESC_LOCK', '_ESC_COUNT',
    '_ESC_SKIPPED', '_ESC_SPENT', '_EQ_ATTEMPTS', '_EQ_LAST_TEST', '_EQ_LOCK', '_VERIFY_MUT_TOOLS',
    '_KEEP_DIR', '_KEEP_TLS', '_RE_REVERT', '_ACTIVE_PGIDS', '_ACTIVE_PGIDS_LOCK',
    '_HC_SHELL_PROGS', '_CC_LIST_RE', '_CC_DICT_RE', '_CC_KEEP_SIG_RE', '_CC_NO_HINTS_RE',
    '_CC_ITER_RE', '_CC_REC_RE', '_CC_WRITE_TOOLS', '_RG2_MAX_FINDINGS', '_RG2_ASYNC_SEM',
    '_RG2_ASYNC_LAST', '_RG2_ASYNC_LOCK', '_SHELL_DIRECT_RE', '_SHOT_RE', '_SHOT_NODES', '_URL_RE',
    '_FETCH_ACT', '_DELIV_EXT_RE', '_RECALL_RE', '_BUDGET_CTX', '_SHOT_DESC_RE', '_SHOT_ASK_RE',
    '_CALC_CTX', '_MOTOR_RAW_RE', '_DEAD', '_DEAD_LOCK', '_VOICE_LAT', '_VOICE_LAT_LOCK',
    '_LAST_DOCX_SID', '_OCR_REMOTE', '_LOCAL_SELF_ALIASES', '_WIN_NODES', '_EVQ', '_DIRECT_BAD',
    '_NODE_HC_LOCKS', '_NODE_HC_LOCKS_LOCK', 'NODES', '_VLM_DOWN', '_FREE', 'MCP_URL', 'MCP_TOOLS',
    'MCP_NAMES', '_MCP_LOADED', '_MCP_LAST_FAIL', '_MCP_BACKOFF_S', '_SQL_CONN',
    '_SQL_SCHEMA_HINT', 'CHANGES_MAX', '_CHANGES_LOCK', '_CT_ID_RE', '_CT_RW_RE', '_CT_INDEX_LOCK',
    '_CT_IDX', '_CT_REDIR_RE', '_CT_TEE_RE', '_CT_SED_I_RE', '_CT_CPMV_RE', '_CT_RM_RE',
    '_JR_LOCK', '_JR_IO_LOCK', '_JR_FILE_LOCK', '_JR_ROT_PENDING', '_JR_MAX_BYTES',
    '_JR_KEEP_LINES', '_AUTO_CODE_FILE', '_PTY', '_PTY_LOCK', '_WATCH', '_WATCH_LOCK', '_RM',
    '_GR', '_FL', '_FS_CACHE', '_FS_PROBE_DEAD', '_MOST_SPEC_CACHE', '_FLEET_SUM_CACHE',
    '_FLEET_SWR', '_FLEET_STATUS_CACHE', '_MODELS', '_FREE_MODELS', '_FREE_MODELS_LOCK',
    '_MOJIBAKE_MARKERS', '_FREE_SEM', '_FREE_SEM_WAIT', '_FREE_RETRY_DELAYS', '_FREE_RATE_ERR',
    '_MODEL_EXAMPLES_FALLBACK', '_MCPM', '_MCPM_LOCK', '_MCPM_SENTINEL', '_BOOT_TS', '_MCP_CFG_N',
    '_MCP_FLEETS', '_PM_WRITE_TOOLS', '_LEAN_BASE_TOOLS', '_LEAN_DEFAULT_PATTERNS',
    '_TOOL_MODE_PUBLIC', '_TOOL_MODE_HIDDEN', '_TOOL_MODE_LISTS', '_EXT_DEFS_CACHE', '_TYPE_MAP',
    '_MUTATING_SHELL', '_MUTATING', '_TOOL_CACHE_G', '_SAFE_RUN_RE', '_UNSAFE_CMD_RE',
    '_READONLY_ALLOW', '_PF_MISS', '_CUR_USER', '_HARBOR_BRIDGE_BY_SID', '_HARBOR_BRIDGE_TS',
    '_HARBOR_BRIDGE_MAX', '_HARBOR_BRIDGE_TTL_S', '_BENCH_SIDS', '_SID_LAST_DIR', '_STEER_DIR',
    '_STEER_LOCK', '_STEER_PEND_CACHE', '_OWNER_SIDS', '_OWNER_LAST', '_SCOPE_BY_SID',
    '_DANGER_TOOL_NAMES', '_CUR_TEXT_BY_SID', '_CUR_TEXT_LAST', '_CUR_DECISION_BY_SID',
    '_CUR_DECISION_LAST', '_WORKTREE_LOCK', '_SID_WORKTREE', '_WORKTREE_DISK', '_PUSH_LOCK',
    '_UI_TABS_LOCK', '_QUEUE_LOCK', '_SID_MODEL_OVERRIDE', '_SID_MODEL_LOCK', '_APP_WS_BY_SID',
    '_MULTI_CTX', '_TOOLS_CHAT', '_CORE_EXCLUDE_RE', '_CORE_NEED_RE', '_CORE_CLAIM_RE',
    '_DEFERRED_MOD', '_PROGRESSIVE_TOP_K', '_SC_LOCK', '_SC_COUNTER', '_SC_SCHEMA_BYTES',
    '_SC_LAST_SID', '_SC_CANDIDATES', '_SC_P1_RE', '_SC_P1_ASK_RE', '_SC_P2_RE', '_SC_P8_PCT_RE',
    '_SC_P8_EXPR_RE', '_SC_P11_READ_RE', '_SC_P11_MAIL_RE', '_SC_P11_EXPORT_RE', '_SC_P12_RE',
    '_SC_P10_SAFE', '_CHAT_ONLY_RE', '_CHAT_NO_TOOL_RE', '_SYSFACT_RE', '_CODE_HARD_RE',
    '_CODE_PROSE_RE', '_LOOP_GUARD', 'DEFAULT_TOOL_TMO', 'TOOL_LONG_GRANTED', '_TOOL_CACHE',
    '_REP_G', '_FROZEN', '_NT_CMD_ALLOW', '_NT_SHELL_META', '_NT_DESTR', '_BENCH_BASE',
    '_FS_DENY_SEG', '_FS_DENY_NAME', '_MFE_DENY', '_FMT', '_PROCS', '_PROCS_LOCK', '_TODO_LOCK',
    '_NT3_ASKS_LOCK', '_NT3_SCHED_LOCK', '_NT3_BOARD_LOCK', '_NT3_SCHED_STARTED',
    '_NT3_SCHED_ACTIVE', '_NT3_SCHED_ACTIVE_LOCK', '_NT3_ID_RE', '_NT3_MAX_ASKS', '_NT3_MAX_SCHED',
    '_NT3_MAX_BOARD', '_NT3_CODE_ALLOW', '_NT3_CODE_BROAD_DENY', '_NT3_CODE_BAN_CALL',
    '_NT3_CODE_TOKENS', '_NT3_CODE_TOK_LOCK', '_NT4_ENVFILE', '_NT4_MCP_RS', '_NT4_LCK',
    '_NT5_MOB_PORTS', '_NT5_MOB_HOSTS', '_SQL_WRITE_BAD', '_NT6_CAL', '_NT6_CONTACTS',
    '_NT6_MOTOR', '_NT6_MAX_DL', '_NT6_UA', '_LSP_TMO', '_LSP_DEAD_UNTIL', '_LSP_DENY',
    '_LSP_FB_SKIP', '_LSP_FB_MAXFILES', '_DEV_ACTIONS', '_DEV_DIAG_CAP', '_DEV_DIAG_RE',
    '_DEV_DIAG_TSC', '_CTX_DECISION_RE', '_CTX_FILE_RE', '_DEV_NPX', '_DEV_MISSING_MARK',
    '_LSP_RN_MOD', '_LSP_MGR_MOD', '_KNOWN_TOOLS', 'PLUGIN_API_VERSION', 'PLUGIN_MAX_TIMEOUT',
    'PLUGINS', 'PLUGIN_TOOLS', 'PLUGIN_SKIPPED', '_PLUGIN_LOCK', '_PLUGIN_NAME_RE',
    '_PLUGIN_TOOL_RE', '_PLUGIN_SIDE_EFFECTS', '_PLUGIN_MAX_OUT', '_PLUGIN_HOT_RELOAD_STATE',
    '_EXT_NAMES_C', '_SANDBOX_LEVELS', '_APPROVAL_FIELD', '_TOOL_REGISTRY_BYPASS',
    'DB_SCHEMA_HINT_V1', 'remote_KNOWLEDGE_V1', 'TOOL_USAGE_MAP_V1', 'UNIFIED_POLICY_V1',
    'SITUATION_AWARENESS_V1', '_SYS_VOLATILE_RE', '_CUA_ACTION_RE', '_SYS_KNOW_CACHE',
    'PROSE_RULE_V1', '_REVIEW_WORD_RE', '_REVIEW_CODE_TOKEN_RE', '_REVIEW_PATH_RE',
    '_REFUSE_MARKERS', '_REPLACE_MARKERS', '_BRAIN_CACHE', '_SYNTH_RE', '_MEM_SNIP_MAX',
    '_MEM_SNIP_N', '_MOJI_REP', '_MOJI_CHARS', '_CLAIM_STOP', '_FUZZ_STOP', '_MEM_FUZZ_CACHE',
    '_BRAIN_TOOL_DOWN', 'SESS_DIR', '_SCOPE_TAG_RE', '_MEMGREP_CACHE', '_PACK_CACHE',
    '_PACK_INFLIGHT', '_PACK_LOCK', '_PACK_TTL', '_CONSTRAINT_POOL', '_OC_BASE', '_OC_SESS',
    '_OC_LOCK', '_OC_ACTIVE', '_OC_ACTIVE_SID', '_OC_ACTIVE_BY_SID', '_OC_ACTIVE_LOCK',
    '_OC_PARALLEL', '_OC_SERIAL', '_STREAM_SUBS', '_STREAM_RING', '_STREAM_RING_LOCK', '_SSE_SEQ',
    '_STREAM_RING_MAX', '_STREAM_LOCK', '_TURN_GEN', '_TURN_GEN_LOCK', '_OC_PUMP', '_CUR_SID',
    'EYES_LATEST', 'EYES_LOCK', 'EYES_TTL', '_EYES_EPHEMERAL_SECRET', '_STREAM_BAD_TYPES',
    '_STREAM_OK_UNSCOPED', '_STREAM_STRIP_KEYS', '_STREAM_UI_TYPES', '_STREAM_SID_MAP',
    '_STREAM_TICKETS', '_STREAM_TICKETS_LOCK', '_EV_LOG_TYPES', '_SELFREV', '_FILE_INTENT_RE',
    '_VC_MOD', '_NUMW', '_DECIDE_CACHE', '_READ_FULL', '_READ_ANY', '_TOOL_ERR_STATS',
    '_TOOL_ERR_LOCK', '_TOOL_LAT', '_TOOL_LAT_LOCK', '_TOOL_SLOW_EVENTS', '_TOOL_SLOW_S',
    '_JUDGE_RESULTS', '_DEC_BREAK', '_STASH_DIRS', '_STASH_LOCK', '_STASH_RE', '_PRE_TLS',
    '_UNC_TLS', '_INTENT_TLS', '_INTENT_BY_SID', '_INTENT_BY_SID_ORDER', '_PERF_TLS',
    '_MEM_WRITE_RE', '_RECALL_FIELDS', '_LAST_WRITE', '_CC_STATE', '_CC_BREAK', '_LAST_TEST',
    '_AGENT_MODES', '_CK_MAX', '_CK_TTL', '_AUTO_RESUME_CUE', '_UNDO_MAX_CHARS', '_FS_WRITE_LOCK',
    '_APPROVE_SIDS', '_PERM_FILE', '_PERM_SESS', '_PERM_SESS_TTL', '_PENDING_EDITS',
    '_UI_EVT_META', '_UI_EVT_LOCK', '_UI_EVT_STATE', '_TIMEOUT_CLEANED', '_TIMEOUT_CLEANED_LOCK',
    '_UI_HUMAN_KEYS', '_ANS_CACHE', '_ANS_ACT', '_ANS_FRESH', '_ANS_PROC', '_CONTRACT_TRIES',
    '_CONTRACT_LOCK', 'SESSIONS', 'SESSIONS_LOCK', '_SID_LOCKS', '_SID_LOCKS_LOCK', '_SID_LOCK_TS',
    '_RUNNING_SIDS', '_CHAT_DL', 'SESS_META', '_SESS_DELETED', '_SESS_IO_LOCK', 'SESS_OWNERS',
    'SESS_OWNERS_LOCK', '_SHARES', '_SHARES_LOCK', '_SHARES_SAVE_LOCK', '_SESS_LAST_SIG',
    '_SESS_DIR_LAST_SIG', '_SESS_PERSIST_LOCK', '_SESS_LAST_WRITE', '_TAIL_LOCK', '_TAIL_WORKER',
    '_TAIL_STATS', '_CONTEXT_DEFAULT', '_SESS_MODEL', '_SESS_MODEL_LOCK', '_CTX_STATS',
    '_REWIND_MAX', '_REWIND_LOCK', '_REWIND_LOCKS_MAX', '_FILES_SEARCH_IGNORE',
    '_FILES_SEARCH_SCAN_MAX', '_FILES_SEARCH_MAX', '_FILES_SEARCH_BUDGET_S', '_SESS_SEARCH_MAX',
    '_TODO_API_LOCK', '_NUM_GUARD_RE', '_FEEDBACK_LOCK', '_FEEDBACK_KINDS', '_FEEDBACK_MAX',
    '_UPDATE_CACHE', '_UPDATE_JOB', '_UPDATE_JOB_LOCK', '_REPO_FILES_IGNORE',
    '_REPO_FILES_SKIP_EXT', '_REPO_FILES_TEXT_MAX', '_REPO_FILES_SCAN_MAX', '_REPO_FILES_CAP',
    '_REPO_FILES_CACHE_S', '_REPO_FILES_CACHE', '_BIZ_NUM_TOOLS', '_MODELS_RICH_CACHE',
    '_MODEL_DENY_DEFAULT', '_MODEL_HEALTH_CACHE', '_MODEL_HEALTH_LOCK', '_SID_FACTS',
    '_SID_FACTS_F', '_SID_FACTS_LOCK', '_GLOBAL_FACTS_F', '_GLOBAL_FACTS', '_GLOBAL_FACTS_LOCK',
    'PLAN_MODES', 'PLAN_MODES_LOCK', '_PLAN_BY_SID', '_PLAN_BY_SID_LOCK', 'PLAN_WRITE_TOOLS',
    '_PLAN_READ_ACTIONS', '_READ_FILES', '_SKEL_EXT', '_SHELL_CODE_EXTS', '_FTV_TEST_RE',
    '_TEXT_EXT', '_SKEL_MADE', '_CONTRACT_CACHE', '_CONTRACT_LAST', '_CLAIM_RETRY_SEEN',
    '_STOP_SID_CLIENT', '_STOP_SID_CLIENT_LOCK', '_STOP_SID_CLIENT_MAX', '_STOP_FLAGS',
    '_STOP_FLAGS_LOCK', '_STOP_FLAGS_MAX', '_STOP_GEN', '_STOP_GEN_LOCK', '_SGEN_TLS',
    '_LLM_STREAM_CANCEL_TLS', '_STOP_TTL_LOG', '_TOOL_MARKUP_RE', '_SPECIAL_TOK_RE', '_PONUDA_NEG',
    '_FLEET_RES_CACHE', '_FLEET_RAM_NODE', '_FILE_STATS_CACHE', '_F2P_RES_CACHE',
    '_ISSUE_IDENT_RE', '_FASTPATH_CONJ_RE', '_FASTPATH_STOP_Q', '_CREW_META_RE',
    '_INT_DB_SIGNAL_RE', '_INTERNAL_TOOLS', '_INT_DB_R32_RE', '_GENERIC_B2B_RE', '_C4AI_BIN',
    '_C4AI_SCRIPT', '_C4AI_CACHE', '_LAST_CUST', '_PONUDA_LAST', '_PONUDA_LAST_LOCK',
    '_PONUDA_EXEC_LOCK', '_SESS_ARTIFACTS', '_SESS_ARTIFACTS_LOCK', '_SESS_ARTIFACT_CAP',
    '_CLAIM_FILE_RE', '_CLAIM_NEG_RE', '_DELETE_VERB_RE', 'DAG_SYS', '_CLAUDE_LIMIT_STATE',
    '_AND_CAPS', '_FAST_CODE_ASK_RE', '_FAST_CODE_EXPLICIT_RE', '_FAST_CODE_NEG_RE',
    '_FAST_CODE_PATH_RE', '_CODE_SINGLE_RE', 'GUI_VERBS', 'SWARM_SYS', 'SWARM_FAST_V11',
    'SWARM_FAST_V14', 'TURBO_ANGLES', '_TIER_MODEL', '_FOLLOW_RE', '_MEM_SKIP_DIRS',
    '_MEM_LIST_CACHE', '_SQL_ROW_CACHE', '_PDF_MJESECI', '_SYSINFO_DISK_RE', '_SYSINFO_RAM_RE',
    '_SYSINFO_CPU_RE', '_SYSINFO_UPTIME_RE', '_SYSINFO_VERB_RE', '_HAJDE_RE', '_RESUME_RE',
    '_VAST_STATE_CACHE', '_DRAFT_VERB_RE', '_DRAFT_NOUN_RE', '_DRAFT_NOSEND_RE', '_DRAFT_BAD_RE',
    '_DRAFT_MONEY_RE', '_DRAFT_DAYS_RE', '_DRAFT_CLAIM_RE', '_CODEGEN_CALLS', '_PROSE_DOC_RE',
    '_SMB_CFG', '_CHAT_BAD_RE', '_HC_MACHINES', '_HOST_ACT_RE', '_HOST_PREP_RE',
    '_JSON_FIELD_WORD', '_JSON_FIELD_LIST_RE', '_REF_Q_SHORT_RE', '_REF_BAD_VALS',
    '_PLAN_INTENT_RE', '_PLAN_BODY_RE', '_LLM_FIX_CACHE', '_REPEAT_MEM', '_REPEAT_TTL',
    '_REPEAT_BYPASS', '_LAST_TURN', '_LAST_TURN_LOCK', '_READONLY_REPLAY_TOOLS', '_MEM_GAMA_DIR',
    '_INTERNAL_RE', '_DEADLINE_HIT', '_DEADLINE_TTL', '_ABS_FILE_RE', '_WIN_FILE_RE',
    '_GEN_TOOL_TAG_RE', '_AGENT_SEM', '_SUBAGENT_SEM', '_AGENT_PROGRESS', '_REPO_LOOP_SEEN',
    '_REG_GUARD_SEEN', '_BASELINE_STATE', '_BASELINE_SEEN', '_REPRO_SEEN', '_PHASE_STATE',
    '_SKILL_CALL', '_PREREAD_MAX_FILES', '_PREREAD_MAX_FILE_BYTES', '_PREREAD_MAX_TOTAL',
    '_READ_HASH', '_TEST_LOCK', '_TEST_TAMPER', '_TEST_EDIT_OK', '_TEST_MASK_RE', '_IDEM_TOOLS',
    '_IDEM_VOLATILE', '_IDEM_TTL', '_TAINT', '_TAINT_EXTERNAL', '_TAINT_ASK_RE', '_SCHEMA_MAP',
    '_BG_JOBS', '_BG_LOCK', '_BEAT_LOCK', '_BEAT_LAST', '_STUB_BASE', '_STUB_LOCK', '_CLAIM_CITE',
    '_RUNS_LOCK', '_RUNS_FILE', '_RESUME_DIR', '_RESUME_LOCK', '_RESUME_LOCKS_MAX', '_MA_CACHE',
    '_MA_INFLIGHT', '_BIZ_SCHEMA_CACHE', '_CHAT_T', '_VER_CLAIM_SENT_RE', '_VER_NEG_RE',
    '_AMBIG_ACTION_RE', '_NO_PROGRESS_META_KEYS', '_SCHED_CLAIM_RE', '_SCHED_NEG_RE',
    '_PONUDA_HIST', '_PONUDA_HIST_LOCK', '_PONUDA_HIST_LOADED', '_DENY_RE', '_PROMPT_LEAK_RE',
    '_KEY_LEAK_RE', '_NOPOSTOJI_RE', '_NOUVID_RE', '_STREAMED_SIDS', '_STREAMED_LOCK',
    '_LIVE_TURNS', '_LIVE_LOCK', '_WORK_NOTES_LOCK', '_WORK_NOTES_BY_SID', '_CONV_MEM_LOCK',
    '_CONV_MEM_TURNS', '_CONV_MEM_LOADED', '_CONV_MEM_SEQ', '_CONV_MEM_STOP', 'JOBS_LOCK', '_JOBS',
    '_JOBS_LOADED', '_JOB_MAX', '_JOB_TTL', '_JOB_KEEP_LIST', '_JOB_POOL', '_HOOKS_LOCK',
    '_HOOKS_STATS', '_HOOK_EVENTS', '_BATCH_N', '_HOOK_DEFAULT_TIMEOUT', '_HOOK_HTTP_TIMEOUT',
    '_HOOK_HTTP_MAX_TIMEOUT', '_TOOLSPEC_TLS', '_TOOLSET_LAST', '_POLICY_LOCK', '_POLICY',
    '_POLICY_MTIME', '_POLICY_ERR', 'MANAGED_POLICY_FILE', '_MANAGED', '_MANAGED_LOCK',
    '_APPROVALS_LOCK', '_SUBAGENT_MAX_STEPS', '_SUBAGENT_TIMEOUT', '_SUB_DEPTH', '_MISSING',
    '_SUBWT_BASE', '_SUBWT_NAME_RE', '_SUBWT_LOCK', '_BG_SUBS', '_BG_SUBS_LOADED', '_ACTIVE_SUBS',
    '_SUBAGENT_SPEND', '_SUBAGENT_HIST', '_SUBAGENT_HIST_LOADED', '_SLASH_MAX_BYTES',
    '_SLASH_MAX_FILES', '_SLASH_MODELS', '_SLASH_MODELS_LOCK', '_SLASH_NAMES',
    '_SANDBOX_HIDE_TREES', '_SANDBOX_BYPASS', '_SBX_ORIG', '_RF_CACHE', '_RF_FINAL_BAD',
    'RULES_MAX_CHARS', '_RULES_CACHE', '_TRUNC_LOCK', '_TRUNC_STATS', '_SCOPE_WRITE_TOOLS',
    '_AGENTS_LOCK', '_AGENTS', '_BON_TLS', '_GTL_LEDGER', '_VIEW_CMDS', '_HOOK_STOP',
    '_HOOK_STOP_LOCK', '_AUTO_DIAG_TOOLS', '_HARBOR_BRIDGE_TOOLS', '_RISK_SHADOW_T1_RE',
    '_RISK_SHADOW_T2_RE', '_P2_DEFERRED_CORE', '_LAST_PLAN', '_EXEC_PLAN', '_SESS_FILES',
    '_SESS_DIR', '_UI_MIME', '_UI_GZ_CACHE', '_FLEET_GRID_CACHE', '_FLEET_THUMB_RE',
    '_FLEET_THUMB_DIR', '_HEALTH_CACHE', '_CHAT_PATHS', '_EYES_SEM', '_QUEUE_STATE', '_QUEUE_MAX',
    '_RATE_LOCK', '_RATE_HITS', '_RATE_PER_MIN', '_HANDLER_SEM', '_LONG_STREAM_SEM',
    '_HANDLER_REJECTED', '_TERMS', '_TERM_LOCK', '_TERM_MAX', '_TERM_BUF_MAX', '_TERM_IDLE_S',
    '_PROOF_LABEL_RE', '_PROOF_NOISE_TOK', '_TOOL_RESULT_VERB', '_COMPLETE_CLAIM_RE',
    '_SUPERVISOR_SEEN',
]
