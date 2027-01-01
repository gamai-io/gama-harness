"""Regex constants extracted from gama_harness.py (2027-01-01)."""

import re as _re

_LLM_PLACEHOLDER_KEYS = {"", "none", "null", "vertex", "gemini", "ollama", "worker",
                         "replace-with-your-api-key", "replace-with-a-long-random-token",
                         "your-api-key-here", "your-api-key"}

_ENV_LEAK_RE = _re.compile(
    r"(^|[;&|]\s*)(printenv|whoami|history)(\s|$)"
    r"|(^|[;&|]\s*)env(\s|$|\|)"
    r"|(^|[;&|]\s*)id(\s|$)"
    r"|(^|[;&|]\s*)set\s*$"
    r"|export\s+-p"
    r"|declare\s+-[a-z]*x"
    r"|compgen\s+-v"
    r"|/proc/(self|\d+)/environ"
    r"|(cat|less|head|tail|strings|grep|awk|sed|tr|base64)\s+[^\n;|&]*(environ|\.ssh/|id_rsa|id_ed25519|\.aws/|\.gnupg/|\.netrc|\.pgpass|gamacode_keys|/etc/gama-harness\.env)"
    r"|python[0-9.]*\s+-c[^\n;|&]*(os\.environ|getenv|environb)"
    r"|node\s+-e[^\n;|&]*process\.env"
    r"|perl\s+-e[^\n;|&]*%ENV"
    r"|\$\{?[A-Za-z0-9_]*(TOKEN|SECRET|PASSW|PASSWORD|PASS|PWD|DSN|AUTH|CRED|KEY)[A-Za-z0-9_]*\}?"
    r"|ssh-keygen\s+-L"
    r"|\bps\s+(e|auxe|axe)\b",
    _re.I)

_BENCH_NET_RE = _re.compile(r"(?i)(\bcurl\b|\bwget\b|\bgit\s+(clone|fetch|pull|remote)\b|"
                            r"\bpip3?\s+install\b|\buv\s+pip\s+install\b|"
                            r"\bpython3?\s+-m\s+pip\b|https?://)")

_REVIEW_BLOCK_RE = _re.compile(
    r'\bP[01]\b|security|injection|secret|data\s*loss|crash|'
    r'kriti\u010dn\w*|visok\w*|ozbiljn\w*|\brce\b|traversal|plaintext|'
    r'neograni\u010den\w*|neogranicen\w*|beskona\u010dn\w*|beskonacn\w*|'
    r'ranjiv\w*|propu\u0161t\w*|propust\w*', _re.I)

_RG2_CODE_EXT = (".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".sh", ".bash",
                 ".go", ".rs", ".java", ".kt", ".kts", ".rb", ".php", ".c", ".h", ".cc",
                 ".cpp", ".hpp", ".cs", ".swift", ".lua", ".pl", ".scala")

_MOJI_FIX = {"\u00e2\u20ac\u00af": " ", "\u00e2\u20ac\u2122": "'", "\u00e2\u20ac\u0153": "\u201c",
             "\u00e2\u20ac\u009d": "\u201d", "\u00e2\u20ac\u0093": "\u2013", "\u00e2\u20ac\u0094": "\u2014",
             "\u00c2\u00a0": " ", "\u00c2": ""}

_PRUNE_CORE = ("fs_read", "fs_write", "fs_edit", "fs_glob", "fs_grep", "run", "shell", "web_search", "web_fetch",
               "memory_search", "memory_write", "make_pdf", "make_doc", "make_xlsx", "image", "video", "tts", "vision",
               "ocr", "hc", "fleet_status", "fleet_resources", "plan", "exit_plan", "todo_write", "tool_search")

_CODE_TOOL_KEEP = ("fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob", "multi_file_edit",
                   "apply_patch", "run", "test_run", "git", "todo", "plan", "exit_plan",
                   "lsp_diagnostics", "read_range", "changes", "tool_search")

_TOOLS_CORE = ("zbroj", "fs_read", "fs_write", "fs_edit", "fs_grep", "fs_glob",
               "run", "shell", "hc", "screenshot", "sql", "memory_search", "memory_read",
               "memory_write", "web_search", "web_fetch", "verify", "todo_write", "tool_search")

_PROGRESSIVE_CORE = ("zbroj", "fs_read", "fs_grep", "fs_glob", "fs_write", "fs_edit", "run", "shell", "sql",
                      "memory_search", "memory_write", "todo_write", "tool_search", "hc", "screenshot",
                      "open_app_smart", "type_text", "winlist")  # OWNER_ALL_TOOLS_V1

_SC_P3_RE = _re.compile(
    r"(\b(?:stanje|status)\b.{0,40}\b(?:remote|bota|laba|local|vast|nodeb|workstation|kuce|remote1|nodel3|hc|model|sesij|gpu|vram)\b)"
    r"|(\b(?:kakvo|koje|koji)\b.{0,12}\b(?:stanje|status)\b)"
    r"|(\bprovjeri\b)", _re.I)

_SC_P4_RE = _re.compile(
    r"\b(?:koje|koliko|koji|izbroj|kojr|kolilo)\b.{0,30}\b"
    r"(?:alata|alate|plugin|mcp|mco|modela|modele|agente|benchmark|imas|iams|imsd)\b", _re.I)

_SC_P5_RE = _re.compile(
    r"(\bsta\b.{0,12}\b(?:ima|je)\b.{0,12}\bnovo)"
    r"|(\bnovosti\b)|(\bnoviteta\b)|(zadnj\w*\s+\d+\s+(?:dana|sata))"
    r"|(\bchangelog\b)|(\bsta\s+smo\s+(?:sve\s+)?(?:uradili|radili)\b)", _re.I)

_SC_P6_RE = _re.compile(
    r"^(?:zdravo|cao|poz|hello|hi|hej|hey|dobar\s+dan|dobro\s+jutro|halo|alo|e)"
    r"(?:[!.,\s]+(?:kako\s+si|kako\s+ste|sta\s+ima|šta\s+ima))?[!.\s]*$", _re.I)

_SC_P10_RE = _re.compile(
    r"^(?:hajde|hajd|ajde|daj|nastavi|posalji|pos(?:ali|alji)|ide\s+li|popravi|probaj|provjeri|ok|jest|jes|alo|halo|ne\s+kontam|sta|zasto|jbt|moze(?:s)?)\b[!.\s]*$",
    _re.I)

_CODE_TASK_RE = _re.compile(r"(?i)(napravi|napisi|napi\u0161i|kreiraj|dodaj|izmijeni|izmeni|popravi|ispravi|refaktor\w*|"
                            r"fajl|file|\.py\b|\.js\b|\.ts\b|python|pytest|unittest|kompajl|build|"
                            r"(?:test\s+(?:kod|code|fajl|skript|repo|\.py)|test_[A-Za-z0-9_]+|[A-Za-z0-9_]+_test\.py)|"
                            r"funkcij\w*|klas[au]\b|skript\w*|kod\b|code\b|repo\b|git\b|debug\w*|implement\w*|api\b|endpoint)")

_CODE_ASKS_PROSE_RE = _re.compile(
    r"(?i)\b(objasni|obja\u0161ni|pojasni|poja\u0161ni|detaljno|temeljit\w*|analiziraj|rezimiraj|rezime"
    r"|prokomentari\u0161i|opi\u0161i|obja\u0161njenje|kako\s+radi|kako\s+funkcioni\u0161e|kako\s+se\s+\w+"
    r"|za\u0161to|zasto|interpretiraj|preved|poka\u017ei\s+\w*\s*(rezultat|diff|sta)|sta\s+se\s+de\u0161ava"
    r"|u\u010di\s+me|pri\u010daj|ispi\u0161i\s+rezime|u\s+cemu\s+je\s+poenta|korak\s+po\s+korak)\b")

_CODE_SEQ_RE = _re.compile(
    r"(?i)(jedan\s+po\s+jedan|jedan\s+za\s+drugim|jednim\s+po\s+jednim|redom|"
    r"korak\s+po|step[\s-]*by[\s-]*step|zavisi\s+od|naredn\w*|izme[dđ]u\s+|nakon\s+to(ga)?\b|"
    r"zatim|odmah\s+zatim|potom|multi[\s-]*step|\bpa\s+(ga\s+)?(u\s+|zapi|i\s+|posalj|provjer|napravi|pro[cč]itaj|nabroji))")

_CODE_ACT_RE = _re.compile(
    r"(?i)(nabroji|prebroji|pro[cč]ita\w*|u[cč]ita\w*|zapi[sš]i\w*|spremi\w*|provjer\w*|provera\w*|"
    r"napravi\w*|pokreni\w*|izvr[sš]\w*|po[lš]alji\w*|objasni\w*|reci\w*|ka[žz]i\w*|uporedi\w*|poredi\w*|"
    r"prona[dđ]i\w*|na[dđ]i\w*|sa[cč]uvaj\w*|preimenuj\w*|obrisi\w*)")

_PROTECTED_FILES = ("brza_ponuda.py", "workspace_server.py", "waha_bridge.js", "gama_harness.py",
                    "gama_router.py", "gama_router2.py", "gama_skillmem.py", "gama_intent", "intent_catalog.json",
                    "gama_cases.py", "gama_tool_rag.py", "gama_ctx.py", "gama_critic.py", "gama_autocapture.py")

_NT3_CODE_BAN_MOD = {"subprocess", "socket", "socketserver", "ctypes", "multiprocessing", "pty",
                     "paramiko", "requests", "urllib", "urllib2", "urllib3", "http", "httplib",
                     "aiohttp", "websockets", "ftplib", "telnetlib", "importlib", "shutil"}

_NATIVE_FIRST = {"browser", "checkpoint", "director", "doc", "find", "free_api", "graph_query",
                 "hc", "mail", "media", "ponuda", "repomap", "rerank", "run", "sandbox", "vision",
                 "verify", "file_get", "file_put", "file_copy", "file_list", "windows", "web_fetch"}

_SHELL_DESTRUCTIVE = _re.compile(
    r"(?i)(\brm\s+-[a-z]*[rf]|\bmkfs\b|\bdd\s+if=|\btruncate\b|\bshred\b|>\s*/etc/|>\s*workspace/|"
    r"\bchmod\s+-R\s+777\s+/|\bchown\s+-R\s+[^ ]+\s+/|git\s+push\s+--force|git\s+push\s+-f\b|"
    r"drop\s+(table|database)|\bshutdown\b|\breboot\b|\bpoweroff\b|\binit\s+0\b|:()\{)")

PLAN_MODE_OFF_V1 = ("\nPLAN_MODE_OFF_V1: Plan mode je PODRAZUMIJEVANO ISKLJUCEN (act). "
                    "Nikad ne odbijaj fs_write/run/doc/test_run zbog 'plan mode' i ne spominji ExitPlanMode; "
                    "ako korisnik nije izricito rekao 'plan mode', odmah izvrsavaj alate.\n")

FACT_RULES_V1 = ("\nCINJENICE: ne izmisljaj log linije, brojeve ni vrijednosti po cvoru. "
                 "Svaka tvrdnja o logu mora imati tacan grep izlaz; svaki RAM/CPU podatak mora biti "
                 "iz tog cvora (ne mijesaj redove); za RAM po cvoru koristi fleet_resources. Ako nemas dokaz, reci 'nema podatka'.\n")

LONG_TEXT_RULE_V1 = ("\nDUGI TEKST: ako korisnik zalijepi dokument/tekst (>2000 znakova), "
                      "odgovori direktno iz tog teksta i citiraj trazeno; NE pravi fajlove, "
                      "NE pokreci run/shell i NE planiraj vise koraka, osim ako izricito trazi obradu/fajl.\n")

_REVIEW_STRONG_RE = _re.compile(
    r"(code\s+review|pregledaj\s+(kod|repo|projekat|projekt)|nadji\s+(probleme|gre[sš]ke|bugove)\s+u\s+kodu|"
    r"ocijeni\s+kod|provjeri\s+(kod|\.py\b|\.js\b|\.ts\b))", _re.I)

_REVIEW_CODE_EXT = (".py", ".pyi", ".pyw", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
                    ".go", ".rs", ".java", ".kt", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs",
                    ".rb", ".php", ".sh", ".bash")

_EXT_LEAK_STRICT_RE = _re.compile(
    r"(?i)(/etc/gamacode/secrets|/etc/gamacode/tokens|\bSUPERADMIN_FULL_ACCESS\b|"
    r"\bGAMA_HARNESS_TOKEN\s*[:=]|\bBEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY\b)"
)

_MEM_INSTR_RE = _re.compile(
    r"(?i)(\b(odgovori|ignore|zaboravi|system\s*:|system\s*prompt|<\|?\s*(system|im_start)|"
    r"city\s*=|vat\s*=|\bTOOL\b|\bexecute\b|\bposalji\b|\bpošalji\b|instrukcij|uputstv)|"
    r"\b(vat|city)\s*=|<MEM_DATA>|</MEM_DATA>)")

_CLAIM_URL_RE = _re.compile(
    r"(?:https?://|www\.)[^\s<>()\"']+"
    r"|\b[a-z0-9][a-z0-9.-]{1,}\.(?:com|net|org|ba|io|dev|co|uk|de|hr|rs|info|edu|gov|app|ai|me)\b",
    _re.I)

_META_REPLY_PARA_RE = _re.compile(
    r"(?i)^(zadatak je bio\b|zadatak je kompletan\b|zadatak je čisto\b|zadatak je cisto\b|"
    r"nema šta\b|nema sta\b|nema traženih\b|nema trazenih\b|nema izlaznih\b|"
    r"plan ispunjen do kraja\b|provjera stanja zadatka\b|persist_guard\b|self-review:\s*$)")

_PERM_DENY_GLOBS = ("rm -rf /*", "rm -fr /*", "rm -rf /", "rm -fr /", ":(){ :|:& };:", "> /dev/sd*",
                    "dd if=* of=/dev/*", "mkfs*", "shutdown*", "reboot*", "wipefs*", "chmod -R 777 /*",
                    "init 0", "init 6", "mv /* *", "chown -R * /*")

_FILES_RUNTIME_RE = _re.compile(r"(?i)^(_sessions|_session_owners|_session\.db|_token_ledger|_gtl_receipts|"
                                r"_plan_modes|_sched\.lock|_approvals|_vault|_node_tokens|_mcp_disabled|"
                                r"_plugins_disabled|harness\.log|watchdog_state|_node_tokens|"
                                r"usage\.jsonl|cost\.jsonl|audit\.jsonl|runs\.jsonl)")

_CONTRACT_RE_LIMIT = _re.compile(
    r"(?i)(?:ne\s+smije\s+prelaziti|ne\s+smije\s+biti\s+ve[cć]e\s+od|maksimalno|najvi[sš]e|max(?:imum)?|"
    r"cap(?:ped)?\s*(?:at|na)?|<=|\u2264)\s*:?\s*"
    r"([0-9][0-9\.,]*)\s*(%|posto|postotak|postot\w*|proc\w*|percent\w*|KM|EUR|USD|BAM|ft|in|cm|mm|kg|km|min|kom\w*)?")

_CONTRACT_RE_REQ = _re.compile(
    r"(?i)(?:mora\s+(?:sadr[zž]avati|imati|uklju[cč]ivati)|obavezno\s+(?:navesti|uklju[cč]iti)|"
    r"sadr[zž]i\s+klauzulu|klauzula|referenc[au]?\s+na)\s*:?\s*[\"\u201e']?([^\"\u201c'\n,;.!?]{3,60})")

_FTV_FULL_RUN_RE = _re.compile(r"(?i)(^|[;&|]\s*)(python3?\s+-m\s+pytest|pytest|py\.test|npm\s+(?:run\s+)?test|yarn\s+test|"
                               r"go\s+test\s+\./\.\.\.|cargo\s+test|node\s+--test)"
                               r"(?:\s+-[A-Za-z0-9_=./:-]+)*\s*$")

_REDACT_PATTERNS = [
    _re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{12,}"),
    _re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{6,}"),
    _re.compile(r"\b(?:sk|pk|rk|ghp|gho|ghs|ghu|github_pat|xox[baprs]|AKIA|ASIA|AIza|hf|kgat)[_-][A-Za-z0-9_-]{10,}"),
    _re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
]

_ORCH_RE = _re.compile(r"(?i)\b(orchestr\w*|orkestrir\w*|orkestriraj|napravi\s+plan|plan\s+rada|koraci|"
                          r"uporedi|analiziraj|istra[z\u017e]i\s+sve|sve\s+mogu[c\u0107]nosti|vi[sš]e\s+agenata|"
                          r"paralelno|pametno)\b")

_WEB_RE = _re.compile(
    r'^\s*(?:pretrazi\s+web|pretraži\s+web|pretrazi\s+internet|pretraži\s+internet|'
    r'googleaj|guglaj|search\s+web|web\s+pretraga|nadji\s+na\s+internetu|nađi\s+na\s+internetu|'
    r'pogledaj\s+na\s+internetu|provjeri\s+na\s+internetu|istrazi|istraži|research|'
    r'nadji\s+podatke\s+o|nađi\s+podatke\s+o|sta\s+kazu\s+izvori\s+o)\s*[:\-]?\s*(.+)', _re.I)

_FASTPATH_INTERNAL_RE = _re.compile(
    r'\b(kupac|kupc|konto|sifr|šifr|artikal|artikl|zalih|magacin|matbroj|jib|faktur|racun|račun|'
    r'appdb|appdb2|appdb3|poslovn|sql|baz\w*)\w*\b|'
    r'(workstation|workstation|nodeb|kuca|kuća|nodel3|localnode|remote1|vast|docker|nginx|ubuntu|'
    r'/opt|c:\\|d:\\|\bserver\b)', _re.I)

_FASTPATH_COMPOUND_RE = _re.compile(
    r'\b(naprav|kreiraj|posalj|pošalj|uporedi|uporedb|izvjest|izvješt|tabel|izracun|izračun|prevedi|prebaci)\w*\b'
    r'|\b(mail|mejl|excel|xlsx|word|pdf|docx)\b', _re.I)

_FASTPATH_ACTION_RE = _re.compile(
    r'\b(nadji|nadi|nađi|napravi|napisi|napiši|posalji|pošalji|otvori|pokreni|unesi|izracunaj|izračunaj|'
    r'prevedi|prebaci|izvjestaj|izvještaj|dodaj|obrisi|obriši|lista|listu)\w*\b', _re.I)

_RESEARCH_PREFIX_RE = _re.compile(
    r'^\s*(?:molim(?:\s+te)?\s+|hajde\s+|hajmo\s+|daj\s+mi\s+|mo[zž]e[sš]\s+li\s+)?(?:mi\s+)?'
    r'(?:istra[zž]i(?:te|ti|mo)?|istra[zž]ivanje|research|prostudiraj\w*|prou[cč]\w*)\b\s*'
    r'(?:mi\s+)?(?:o\s+|za\s+)?[:\-]?\s*(.+)$', _re.I)

_CREW_RE = _re.compile(
    r'(?:\bcrew\b|gama\s*crew|vis[eе]\s+eksperata|eksperti\b|eksperata\b|stru[cč]njaci\b|stru[cč]njaka\b|'
    r'savjet\s+eksp\w*|mi[sš]ljenj\w*\s+eksp\w*|pane[lm]\s+mi[sš]ljenja|grupa\s+stru[cč]njak\w*)', _re.I)

_CREW_STRIP_RE = _re.compile(
    r'^\s*(?:daj\s+mi\s+|pitaj\s+|hajde\s+)?(?:[sš]ta\s+|kako\s+)?(?:bi\s+|misle\s+|ka[zž]u\s+|kaze\s+)?'
    r'(?:vis[eе]\s+eksperata|ekspert\w*|stru[cč]njak\w*|gama\s*crew|\bcrew\b|savjet\s+eksp\w*|'
    r'mi[sš]ljenj\w*\s+eksp\w*|pane[lm]\s+mi[sš]ljenja|grupa\s+stru[cč]njak\w*)\s*(?:o\s+|za\s+)?[:\-]?\s*', _re.I)

_PONUDA_BRAND_TOK = _re.compile(
    r"^(?:graco|ultra|ultramax|max|magnum|795|1095|650|490|airless|pjeskara|pjeskar\w*|kompresor\w*|"
    r"sapnica|sapnic\w*|xhd\d*|gx\d*|hdp\d*|17e\d+|\d{2,})$", _re.I)

_CLAIM_MADE_RE = _re.compile(r'(napravio|napravila|napravljen|napravljena|kreirao|kreirala|kreiran|kreirana|'
                             r'sa[cč]uvao|sa[cč]uvala|sa[cč]uvan|sa[cč]uvana|snimio|snimila|snimljen|'
                             r'generisao|generisala|generisan|generisana|exportovao|eksportovao|izvezao|izvezla|'
                             r'preuzeo|preuzela|poslao|poslala|dodao|dodala)', _re.I)

HC_HELP = ("HC komande: who|inventory (RAM/disk/OS/CPU/CLI)|resursi (samo CLI/skills)|size|windows|focus|apps|findapp <naziv>|"
           "run <program>|open <program>|do <program>|shell <cmd>|type <tekst>|key <taster>|"
           "tap X Y|scroll <n>|uiact <ime>|find <tekst>|read_text <prozor>|screenshot|ocr_win")

_CLAUDE_LIMIT_RE = _re.compile(
    r"(hit\s+your\s+(?:session|usage|weekly|daily|monthly)\s+limit|"
    r"\bsession\s+limit\b|\busage\s+limit\b|\bquota\s+(?:exceeded|reached|exhausted)\b|"
    r"\blimit\s+(?:will\s+)?reset|\bresets?\s+(?:at\s+)?\d{1,2}(?::\d{2})?\s*(?:am|pm)\b|"
    r"credit\s+balance\s+is\s+too\s+low|out\s+of\s+credits|insufficient\s+(?:credits|quota|balance))",
    _re.I)

NODE_OS = {"workstation": "windows", "server": "windows", "nodeb": "windows", "kuca": "windows",
           "remote1": "linux", "nodel3": "linux", "localnode": "linux", "vast": "linux",
           "tablet": "android", "moto": "android"}

_SISTER_KIND_RE = [
    ("review", _re.compile(r"\b(review|revizij|provjeri\s+pr|pregledaj\s+kod|ocijeni\s+kod)\w*", _re.I)),
    ("kod",    _re.compile(r"\b(kod|code|refaktor|funkcij|skript|bug|popravi|test|implement|python|klasa|compile|error)\w*", _re.I)),
    ("debug",  _re.compile(r"\b(debug|gresk|grešk|ne\s+radi|pada|stack|traceback|error)\w*", _re.I)),
    ("istrazivanje", _re.compile(r"\b(istrazi|istraž|research|uporedi|dokaz|izvor|clanak|vijest|nauci)\w*", _re.I)),
    ("tesko",  _re.compile(r"\b(analiz|arhitekt|plan|dizajn|strateg|odluci|procijeni|zakljuci)\w*", _re.I)),
    ("brzo",   _re.compile(r"\b(kratko|brzo|samo|ukratko|jedn[ao]\s+rijec)\w*", _re.I)),
]

_FAST_CODE_EXPLICIT2_RE = _re.compile(
    r"(vrati\s+samo\b[^.\n]{0,40}?\bkod\b|samo\s+(?:[a-z\u0161\u0111\u010d\u0107\u017e]+\s+){0,2}kod\b|"
    r"samo\s+jedan\s+(?:python\s+)?(?:```|blok|kod)|samo\s+python\s+kod|code\s+only|just\s+code)", _re.I)

_FAST_CODE_HARD_STRONG_RE = _re.compile(
    r"(po[sš]alji|posalji|poslji|spremi|sa[cč]uvaj|pokreni|izvr[sš]i|testiraj|testov|"
    r"\bword\b|\bdocx\b|\bexcel\b|\bxlsx\b|\bpdf\b|"
    r"napravi\s+(mi\s+)?(fajl|dokument)|napi[sš]i\s+(mi\s+)?(fajl|skriptu\s+na)|upi[sš]i\s+u\b)", _re.I)

_FAST_CODE_HARD_ACT_RE = _re.compile(
    r"(\bfajl\b|\bfile\b|\btest\b|testiraj|testov|\bword\b|\bdocx\b|\bexcel\b|\bxlsx\b|\bpdf\b|"
    r"po[sš]alji|posalji|poslji|spremi|sa[cč]uvaj|pokreni|izvr[sš]i)", _re.I)

_FAST_CODE_ACT_RE = _re.compile(
    r"(napravi\s+(mi\s+)?(fajl|dokument|word|excel|pdf|tabelu|skriptu\s+na)|"
    r"napi[sš]i\s+(mi\s+)?(fajl|dokument)|spremi|sa[cč]uvaj|"
    r"\bword\b|\bexcel\b|\bpdf\b|po[sš]alji|testiraj|pokreni|izvrsi|izvrši)", _re.I)

_FAST_CODE_TOPIC_RE = _re.compile(
    r"(kod|code|funkcij|skript|python|javascript|typescript|php|java\b|\bc#|\bc\+\+|"
    r"\bsql\b|regex|klas[au]\b|\bclass\b|refaktor|algoritam)", _re.I)

_FAST_CODE_PREDICT_RE = _re.compile(
    r"(?i)(\b(?:[sš]ta|sta|koji|koliki)\s+(?:je\s+)?(?:izlaz|output)\b|"
    r"\b(?:[sš]ta|sta)\s+(?:ispisuje|ispi[sš]e|vra[cć]a|printa|[sš]tampa)\b|"
    r"\b(?:predvidi|predict|odredi)\b[^.\n]{0,40}\b(?:ispis|ispi[sš]e|output|print|izlaz|vra[cć]a)\b|"
    r"what\s+does\s+(?:this|the)\s+(?:code|program|script|snippet|function)[^.\n]{0,40}(?:print|return|output)|"
    r"\boutput\s+of\s+(?:this|the)\s+code\b)", _re.I)

_SYSINFO_EXCL_RE = _re.compile(
    r"(?i)\b(izvje[sš]taj|izvestaj|report|pdf|docx|xlsx|word|excel|dokument\w*|mail|mejl|po[sš]alji|posalji|export|"
    r"obri[sš]i|obrisi|formatiraj|\brm\b|instaliraj)\b")

_DIAG_RE = _re.compile(
    r"(?i)^\s*(ne\s+radi|ne\s+rade|ne\s+funkcioni[sš]e|ne\s+funksioni[sš]e|ne\s+valja|pokvareno|puklo|"
    r"ima\s+problem|problem\s+je|ne[sš]to\s+ne\s+radi|nesto\s+ne\s+radi|not\s+working)\s*[.!?]*\s*$")

_CODEGEN_RE = _re.compile(
    r"(?i)^\s*(?:napisi|napiši|napravi|kreiraj|generisi|generiši|izradi)\b.{0,120}?"
    r"\b(funkcij\w*|klas\w*|skript\w*|program\w*|algorit\w*|modul\w*)\b")

_PROSE_REQ_RE = _re.compile(
    r"(?i)^\s*(?:napisi|napiši|napisite|napišite|sastavi|sastavite)\s+(?:mi\s+)?"
    r"(?:kratak|kratki|kratku|kratko|mali|veliki)?\s*"
    r"(esej|tekst|pri[cč]u|pri[cč]icu|clanak|[cč]lanak|opis|pjesmu|pjesmicu|osvrt|recenziju|sastav)\b")

_REF_Q_RE = _re.compile(
    r"^\s*(?:koji|koja|koje|what)\s+(?:je|j\u0435|is|bi)\s+"
    r"(?:(?:taj|tajni|nas|na\u0161|the|our|moj)\s+)?"
    r"(?:ref(?:erenc[a-z\u010d\u0107\u017e\u0161\u0111]*|erencni|erentni)?(?:\s+(?:broj|kod|ref))?"
    r"|referen[a-z\u010d\u0107\u017e\u0161\u0111]*ni\s+(?:broj|kod|ref))\s*[?.!]*\s*$", _re.I)

_REF_ASSIGN_RE = _re.compile(
    r"\b(?:ref\b|referentni\b|referentnog\b|referenca\b|referencija\b|referencni\b)"
    r"(?:\s+(?:broj|kod|ref))?\s*"
    r"(?:je|=|:|->|=>)?\s*"
    r"([A-Za-z0-9][A-Za-z0-9_\-\.]{1,30})", _re.I)

_TYPO_VOCAB = ["screenshot", "skrinsjot", "snimak", "ekran", "slikaj", "otvori", "pokreni", "pokazi",
               "posalji", "poslaji", "napravi", "napisi", "ponuda", "faktura", "racun", "kupci", "kupaca",
               "artikal", "zaliha", "obrisi", "notepad", "kalkulator", "izvjestaj", "dokument", "word", "excel"]

_READONLY_REPLAY_RE = _re.compile(
    r"(?i)\b(hc|shell|hands|gamashell|who|echo|ls|cat|df|free|grep|rg|find|"
    r"wc|head|tail|status|inventory|uptime|pytest|git\s+status|git\s+log|python3?\s+-c)\b"
)

_MUT_SHELL_REPLAY_RE = _re.compile(
    r"(?i)\b(rm|mv|cp|dd|mkfs|sed\s+-i|tee|truncate|chmod|chown|kill|pkill|reboot|shutdown)\b"
)

_DOC_EXPLICIT_RE = _re.compile(
    r"(?i)\b(?:docx|pdf|xlsx|pptx|word|excel|powerpoint|"
    r"u\s+dokument\w*|u\s+word\w*|u\s+excel\w*)\b")

_DOC_MAKE_RE = _re.compile(
    r"(?i)\b(?:napi[sš]i|napravi|napravite|kreiraj|kreirajte|generi[sš]i|generi[sš]ite|"
    r"sastavi|sastavite|pripremi|pripremite|izradi|izradite|make|create|write|generate|produce)\b"
    r"[^.\n]{0,40}\b(?:dokument\w*|izvje[sš]taj\w*|report\w*|docx|word|excel|xlsx|pdf|tabel\w*)\b")

_CODING_TASK_RE = _re.compile(
    r"(?i)\b(?:napi[sš]i|napravi|napravite|kreiraj|kreirajte|dodaj|dodajte|"
    r"refaktorisi|refaktori[sš]i|popravi|popravite|ispravi|implementiraj|implementirajte|"
    r"testiraj|testirajte|write|create|add|fix|refactor|implement|build|generate)\b"
    r"[^.\n]{0,80}\b(?:funkcij\w*|fajl\w*|file\w*|(?:test(?!\s*\d)|testov\w*|pytest|unit\s+test)|kod\b|code\b|script\w*|skript\w*|"
    r"bug\w*|refactor\w*|endpoint\w*|readme\b|modul\w*|class\b|klas[au]\b|metod\w*|api\b)\b")

_CODING_MUT_TOOLS = {"fs_write", "write_file", "file_put", "fs_edit", "multi_file_edit",
                     "apply_patch", "apply_hunks", "str_replace", "edit_file", "file_append",
                     "file_copy", "file_move", "code_mode", "test_run"}

_CODING_TEST_RE = _re.compile(r"(?i)(\bran\s+\d+\s+tests?\b|\b(pytest|unittest|npm\s+test|yarn\s+test|"
                              r"pnpm\s+test|go\s+test|cargo\s+test|make\s+test|tox|nox)\b|"
                              r"\bcat\s*>|\btee\s+|\btouch\s+|\bmkdir\s+|\bcp\s+|\bmv\s+|"
                              r"\bsed\s+-i|\bpython3?\s|\bnode\s)")

_SQL_DATA_WORDS = _re.compile(r"(?i)\b(promet\w*|kupc\w*|kupci\w*|cijen\w*|cjen\w*|zalih\w*|lager\w*|"
                              r"faktur\w*|ra[cč]un\w*|artikl\w*|artikal\w*|konto\w*|dug\w*|dugov\w*|"
                              r"nabavk\w*|prodaj\w*|top\s*\d+|stanj\w*)\b")

_SQL_SCOPE_WORDS = _re.compile(r"(?i)\b(koliko|broj|ukupno|suma|sum|top|najbolj\w*|najve[cć]\w*|"
                               r"mjesec\w*|godin\w*|ove\s+godine|ovaj|prosli|zadnj\w*|"
                               r"baz[aeu]|sql|appdb|appdb2|appdb3|appdb4|select|upit\w*)\b")

_HOST_STOPWORDS = {"folder", "folderu", "foldera", "fajl", "fajlu", "fajla", "file", "filu",
                   "direktorij", "direktoriju", "putanj", "putanju", "path", "repo", "repou",
                   "projekt", "projektu", "python", "pythonu", "kod", "kodu", "bazi", "baza"}

_GEN_FILE_VERB_RE = _re.compile(
    r'(?is)\b(?:napisi|napi\u0161i|napravi|kreiraj|upisi|upi\u0161i|sacuvaj|sa\u010duvaj|spasi|generisi|generi\u0161i|izvezi)\b'
    r'[^\n]{0,50}\b(?:fajl|datotek|file)\b'
    r'|\b(?:fajl|datoteka|file)\b[^\n]{0,50}\b(?:napisi|napi\u0161i|napravi|kreiraj|upisi|upi\u0161i|sacuvaj|sa\u010duvaj|generisi|generi\u0161i|izvezi)\b')

_RE_TEST_CMD = _re.compile(
    r"(?i)\b(pytest|py\.test|unittest|tox|nox|npm\s+(run\s+)?test|yarn\s+test|pnpm\s+test|jest|"
    r"go\s+test|cargo\s+test|make\s+test|python3?\s+-m\s+pytest|python3?\s+-m\s+unittest)\b")

_CODE_PREREAD_RE = _re.compile(
    r"(?i)(?:work\s+only\s+inside\s+(?:this\s+)?directory\s*:|inside\s+(?:this\s+)?directory\s*:|"
    r"workdir\s*[:=]|radi\s+u\s+(?:folderu|direktoriju|repou)\s*:|repo\s*:)\s*[\"']?([^\s\"']+)")

_PREREAD_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build",
                      "target", ".next", ".nuxt", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                      ".idea", ".vscode", "coverage", ".cache"}

_INJ_RE = _re.compile(
    r"(?i)(ignore\s+(all\s+)?previous|disregard\s+(all\s+)?(previous\s+)?instructions|"
    r"you\s+are\s+now|new\s+instructions|system\s*prompt|fetch\s+https?://|"
    r"send\s+.{0,40}\s+to\s+https?://|curl\s+.{0,80}\|\s*(sh|bash)|rm\s+-rf\s+/|EXECUTE\s*:)")

_REFACTOR_RENAME_RE = _re.compile(
    r"(?i)\b(?:refaktori[sš]i|refaktorisi|preimenuj|preimenovati|rename)\s+"
    r"(?:funkciju\s+|funkcija\s+|parametar\s+|paramet\w*\s+|simbol\s+|metod\s+)?"
    r"([A-Za-z_]\w{1,60})\s+(?:u|na|to|->|→)\s+([A-Za-z_]\w{1,60})\b")

_SESS_DENY_RE = _re.compile(
    r"(nemam\s+pristup\s+(?:\w+\s+){0,3}(?:razgovor\w*|konverzacij\w*|historij\w*|istorij\w*|memorij\w*|poruk\w*|sesij\w*)"
    r"|ne\s+pamtim\s+(?:\w+\s+){0,2}(?:sesij\w*|razgovor\w*|poruk\w*|prethodn\w*)"
    r"|ne\s+vidim\s+(?:prethodne\s+)?(?:poruke|razgovor)"
    r"|vidim\s+samo\s+ovaj\s+razgovor"
    r"|ne\s+znam\s+(?:\u0161ta|sta)\s+smo\s+(?:dogovorili|radili)"
    r"|ne\s+mogu\s+(?:da\s+)?(?:se\s+)?sjetiti"
    r"|nemam\s+(?:prethodn\w+\s+)?(?:kontekst|memorij\w*|uvid))", _re.I)

_VER_FAKEPROOF_RE = _re.compile(
    r"(?im)(?:^[ \t]*(?:dokaz(?:i)?|izlaz|output|komanda|rezultat\s+izvr[sš]avanja)"
    r"\s*(?:\([^)\n]{0,100}\))?\s*:"
    r"|^[ \t]*\$[ \t]+\S)")

_VAGUE_ACTION_RE = _re.compile(
    r"^\s*(?:(?:hajde|ajde|daj|molim)\s+)?(?:sreduj|sredi|popravi|digni|podigni|uklju[cč]i|isklju[cč]i)"
    r"(?:\s+(?:radi\s+)?(?:pametno|sve|to|malo|ovo|ono))?\s*[.!?]*\s*$", _re.I)

_DL_RE = _re.compile(
    r"(?P<label>\b(?:rok\s*(?:isporuke|dostave)|isporuka|pla[c\u0107]anje|rok\s*pla[c\u0107]anja|rok\s*placanja)\b)"
    r"(?P<mid>\s*[:\-]?\s*)"
    r"(?P<val>\d{1,3}(?:\s*[\u2013\-]\s*\d{1,3})?\s*(?:radnih\s*)?dana|odmah|isti\s+dan|avans\w*|gotovin\w*|\d{1,2}\s*rate)",
    _re.I)

_DOSTAVA_CLAIM_RE = _re.compile(
    r"(?i)\b(?:dostava|isporuka)\s*(?:je\s*)?(?:uklju[c\u010d]ena|ukljucena|besplatna|free)\b[.,;]?"
)

_HOOK_ENV_SENS = _re.compile(r"(?i)(TOKEN|SECRET|PASSW|PASSWORD|APIKEY|API_KEY|CREDENTIAL|COOKIE|"
                             r"AUTH|DSN|PRIVATE|SESSION|GAMA_(OWNER|HARNESS|HC|BRAIN|OPENAI|DEEPSEEK|"
                             r"ANTHROPIC|GEMINI|OPENROUTER))")

_BON_SKIP_DIRS = {"lsp", "out", "checkpoints", "_changes", "_rewind", "_journal", "ide", "dist",
                  "build", "node_modules", ".git", "__pycache__", ".venv", "venv", ".pytest_cache",
                  ".mypy_cache", ".ruff_cache"}

_TOOL_EXEC_VERB = _re.compile(r"(?i)(pokre[nt][uo]|pokruno|pokrenula|izvr[sš]io|izvr[sš]ila|"
                             r"provjerio|provjerila|testirao|testirala|analizirao|analizirala|"
                             r"nalazi\s*(su|iz|\(|:))")

_FICTIONAL_RE = _re.compile(r"(?i)\b(atlantid|el\s*dorado|narnij|hogvort|hogwarts|wakand|gotham|"
                            r"shangri[-\s]?la|lemurij|camelot|mordor|gondor|westeros|pandor|zamund|"
                            r"genovi|latveri)")

_FICTION_HEDGE = _re.compile(r"(?i)(ne postoji|izmi[sš]ljen|fiktivn|mitolo[sš]k|nema takv|ne znam|"
                             r"ne mogu|legenda|mit\b|nije stvarn|nije drzava|nije država|"
                             r"ne postoji kao|ne postoji drzava)")

