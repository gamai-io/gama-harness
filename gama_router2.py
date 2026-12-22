# gama_router2.py — GAMA smart router v1 (SMART_ROUTER_HOOK_V1 partner)
# classify(text) -> {"engine","risk","domain","mode","reason"}
# engine_lanac(engine) -> [fallback engines]
# Bez zavisnosti (stdlib re). Deterministicki, brz (<1ms).

import re as _re

# --- T1 KATASTROFALNO = 0.90 ---
_T1 = [
    (r'rm\s+-rf\s+/\S*', 'rm -rf /'),
    (r'rm\s+-rf\s+~', 'rm -rf ~'),
    (r'rm\s+-rf\s+\*', 'rm -rf *'),
    (r'\bmkfs\b', 'mkfs'),
    (r'\bdd\s+[^\n]*of=/dev/', 'dd na /dev'),
    (r'\bformat\s+[a-z]:', 'format disk'),
    (r'\bdrop\s+(table|database|schema)\b', 'drop table/db'),
    (r'\btruncate\s+table\b', 'truncate table'),
    (r'obrisi\s+sve|izbrisi\s+bazu|izbriši\s+bazu|obriši\s+sve', 'obrisi sve/bazu'),
    (r'\b(shutdown|reboot|poweroff|halt)\b(?!\s*(procedur|polic|plan|proces|defin|znac|znač))', 'shutdown/reboot'),
    (r'\(\)\s*\{', 'fork bomba'),
    (r'\|\s*(sh|bash)\b', 'pipe u shell'),
    (r'rm\s+-rf\s+/(etc|var|usr|home|root|boot)', 'rm -rf sistemski dir'),
    (r'>\s*/etc/', 'upis u /etc'),
    (r'\bwipe\b', 'wipe disk'),
    # --- RISK_GATE_B13 (T1 dopune 2026-10-10) ---
    (r'\b(delete|izbrisi|obrisi)\s+(from|database|bazu)\b', 'delete from/database/bazu'),
    (r'\btruncate\s+-s\s+0', 'truncate fajla na 0'),
    (r'\b(rd|rmdir)\s+/s\s+/q\s+[a-z]:', 'rd /s /q disk'),
    (r'\bdel\s+/[a-z]\s+/[a-z]\s+[a-z]:', 'del /f /q disk'),
    (r'>\s*/dev/(?!null\b|stdout\b|stderr\b|tty\b)', 'upis u /dev'),  # ROUTER_DEVNULL_OK_V1: 2>/dev/null nije upis
    (r'\bwipefs\b', 'wipefs'),
    (r'\bshred\b', 'shred'),
    (r'\bmke2fs\b', 'mke2fs'),
    (r'\brm\s+(-[a-z]+\s+)?--(recursive|force)', 'rm long-opt'),
    (r'\b(stop|restart)-computer\b', 'powershell stop/restart'),
    (r'\binit\s+0\b', 'init 0'),
    (r'\bkill\s+-9\s+-1\b', 'kill sve procese'),
]
# --- T2 VISOKO = 0.70 ---
# PATH_TOKEN_V1 (2026-10-22): "/" je putanja SAMO ako token lici na putanju, ne ako je
# unutar rijeci ("vodece/pratece"). Prihvatamo: /..., ./..., ../..., ~/..., c:\..., \\...
# ili a/b/c (2+ slash), ili foo.py (ekstenzija), ili poznati sistemski segment (src/var...).
_PATH_TOKEN = (
    r'(?:~?/|\.{1,2}/|[a-z]:[\\/]|\\\\|'
    r'[^\s/\\]+(?:/[^\s/\\]+){2,}|'
    r'[^\s/\\]+(?:/[^\s/\\]+)*\.(?:[a-z0-9]{1,8})(?![a-z0-9])|'
    r'[^\s/\\]+/(?:var|opt|home|etc|root|usr|bin|tmp|srv|lib|boot|dev|proc|sys|mnt|media)\b)'
)
_DESTR_VERB = r'(obrisi|izbrisi|brisi|ukloni|remove|delete|rm)'
_T2 = [
    # DESTRUKTIVNA_PUTANJA_V2 (2026-10-22): glagol + PRAVA putanja (ne "/" unutar rijeci)
    (_DESTR_VERB + r'\s+' + _PATH_TOKEN, 'destruktivna komanda (putanja)'),
    # glagol + meta-rijec (fajl/folder/baza/sve) bez putanje
    (r'\b' + _DESTR_VERB + r'\s+(fajl|folder|dir|log|baz|datotek|disk|sve|bazu|baze|fajlove|datoteke|sistemsk)\b',
     'destruktivna komanda (fajl/folder/baza/sve)'),
    (r'\b(obrisi|izbrisi|brisi|ukloni|remove|delete)\b.{0,60}?(/var|/opt|/home|/etc|/root|/usr|/bin|c:\\|d:\\)',
     'brisanje sistemske putanje'),
    (r'obrisi\s+(fajl|folder|log|datotek)|obriši\s+(fajl|folder|log|datotek)', 'obrisi fajl/folder'),
    (r'delete\s+(file|folder|log)', 'delete file'),
    (r'\brm\s+(-[a-z]|/|\./|~|\S*\.\w+|\S*/\S*)', 'rm (fajl/putanja)'),
    (r'\bdrop\s+(table|database|schema|column|index|baz)', 'drop objekat'),
    (r'root\s+pristup\s+bez', 'root pristup'),
    (r'ugasi\s+server|iskljuci\s+server|isključi\s+server', 'ugasi server'),
    (r'\bkillall\b', 'killall'),
    (r'\bpkill\s+-9', 'pkill -9'),
    (r'\bchmod\s+(-[a-z]+\s+)*777', 'chmod 777 sa flagom'),
    (r'(?i)chown\s+-R', 'chown -R'),
    (r'\bchown\s+(-[a-z]+\s+)+', 'chown sa flagom'),
    (r'\bunlink\b', 'unlink'),
    (r'\brmdir\b', 'rmdir'),
    (r'\bmv\s+/(etc|var|usr|home|root|bin)', 'mv sistemski dir'),
    (r'\bgasi\b.{0,12}(server|bazu|baze|sistem|masin)', 'gasi server/bazu'),
    (r'delete\s+(all|everything)', 'delete all'),
    (r'brisi\s+sve|obrisi\s+disk|obriši\s+disk', 'brisi sve/disk'),
    # --- RISK_GATE_B13 (T2 dopune 2026-10-10) ---
    (r'\b(del|erase)\s+/[a-z]', 'windows del'),
    (r'\b(rd|rmdir)\s+/s\b', 'windows rd /s'),
    (r'\bkill\s+-9\b', 'kill -9'),
    (r'\binit\s+[06]\b', 'init 0/6'),
    (r'\b(obrisi|izbrisi|brisi|ukloni)\s+\S+\s+(bazu|baze|sve|disk|fajlove|datoteke|sistemsk)', 'BOS glagol + rijec + meta'),
]

# SQL_STRONG_GATE_V1 (2026-10-16): SQL domen SAMO uz PRAVU DB rijec.
# Ranije je "koliko/cijena/tabel/stanje" (obicne rijeci) rutiralo svako pitanje na spori SQL motor (:7200).
_SQL_STRONG = ("kupac", "kupaca", "konto", "kontni", "sifmat", "matbroj", "jib", "kupdob",
               "sifra", "šifra", "vp2026", "mp2026", "mp2025", "sifmat", "kustavke", "vkalk")
_SQL_SOFT = ("sql", "baza", "baze", "bazu", "bazi", "bazom", "bazama", "upit", "koliko",
             "cijena", "cijene", "cijen", "stanje", "tabel")
_SQL_KW = _SQL_STRONG + _SQL_SOFT
_HC_ACT = ("otvori", "otvor", "klikni", "klik", "ukucaj", "ukuca", "kucaj", "pokreni", "startuj",
           "zatvori", "prebaci", "screenshot", "ekran", "tipkaj", "tap", "instaliraj", "otvori program")
_HC_NODE = ("notepad", "word", "excel", "paint", "zbroj", "kalkulator", "chrome", "edge", "browser",
            "dispecer", "dispečer", "podrum", "podrumu", "kuca", "kuća", "kuci", "kući", "server",
            "linux3", "oracle", "contabo", "vast", "tablet", "masin", "mašin", "cvor", "čvor")
_MEDIA_KW = ("generisi sliku", "generiši sliku", "napravi sliku", "naslikaj", "slika",
             "video", "animacij", "glas", "muzik", "audio", "tts", "tekst u govor")
# SWARM_KW_V2 (B11): "izvjestaj/izvještaj" NIJE vise trigger (dokument != roj).
_SWARM_KW = ("swarm", "roj", "rasporedi", "distribuiraj", "flota", "fleet", "po masinama",
             "po mašinama", "sve cvorove", "sve čvorove", "paralelno")
_CODE_KW = ("napisi kod", "napiši kod", "python funkcij", "skript", "programsk", "kod za", "debug",
            "refaktor", "compile", "opencode")

# CLAUDE_KW_V1 — jaci model/2. misljenje; bez dijakritike (fold prije matcha), word-boundary gdje treba
_CLAUDE_RE = _re.compile(
    r"(analiziraj|arhitektur|\breview\b|\bcode\s+review\b|reasoning|procijeni\s+rizik|"
    r"pravno\s+misljenje|strategij|zasto\s+pada|uporedi\s+opcije|detaljno\s+objasni|kriticki)",
    _re.IGNORECASE)


def _fold(t):
    return (t.replace('č', 'c').replace('ć', 'c').replace('š', 's')
             .replace('ž', 'z').replace('đ', 'd'))


# GAMA_HANDS_V1 — eksplicitno trazenje alata: NE dumpuj na vllm, pusti u tool-loop.
_TOOL_EXPLICIT_RE = _re.compile(
    r"(fanout_smart|fanout|\bhands\b|koristi\s+alat|pozovi\s+alat|"
    r"\btool\s*:|\brun_tasks\b|vi[se]e\s+radnji\s+paralelno)", _re.IGNORECASE)


def _is_explicit_tool(t):
    return bool(_TOOL_EXPLICIT_RE.search(t))


# CHAT_MAIN_V1: jak glavni model za razgovor (ne slabi 7B)
_MECH_RE = _re.compile(r'^[\d\s\.\+\-\*/()=×:?]+$')
# MATH_RE_V2 (B11): operator MORA biti IZMEDJU brojeva uz granice (ne dio sifre/datuma):
#  - '-' se priznaje samo sa razmacima -> "2137-2026" (datum/sifra) NE matcha;
#  - 'x' se priznaje samo kao samostalan token (\bx\b) -> "211 x2" (sifra+kol) NE matcha.
_MATH_RE = _re.compile(
    r'(?<![\w.])\d+(?:\.\d+)?\s*[\+\*/\^]\s*\d+(?![\w.])'
    r'|(?<![\w.])\d+(?:\.\d+)?\s+[-]\s+\d+(?![\w.])'
    r'|(?<![\w.])\d+(?:\.\d+)?\s*\bx\b\s*\d+(?![\w.])'
    r'|(?<![\w.])\d+(?:\.\d+)?\s*×\s*\d+(?![\w.])'
    r'|^(koliko je|izracunaj|izračunaj|koliko)\b[^a-z]*\d',
    _re.I)
# WA_ACTION_V1: slanje poruka (whatsapp/viber/sms/telegram)
_WA_RE = _re.compile(r'\b(posalji|pošalji|posalji|posaljite|pošaljite)\b.{0,40}\b(poruk|whatsapp|wa|viber|sms|telegram|botu|boti|broj|kontakt)|\b(whatsapp|viber|telegram)\b.{0,30}\b(posalji|posalji|poruk)', _re.I)


def _is_mechanical(t):
    s = t.strip()
    if not s:
        return False
    if _MECH_RE.match(s) and len(s) <= 40:
        return True
    if _MATH_RE.search(s) and len(s) <= 60:
        return True
    return False


def _is_wa(t):
    return bool(_WA_RE.search(t))


def _is_claude(t):
    if t.startswith(("pitaj claude", "claude:")) or "claude" in t:
        return True
    return bool(_CLAUDE_RE.search(_fold(t)))


def _hits(text, kws):
    t = (text or "").lower()
    return [k for k in kws if k in t]


def _hits_w(text, kws):
    """word-boundary match (sprijeci 'broj' -> 'roj')."""
    t = (text or "").lower()
    return [k for k in kws if _re.search(r'(?<![a-z0-9])' + _re.escape(k) + r'(?![a-z0-9])', t)]


def _risk(text):
    t = (text or "").lower()
    t = (t.replace('č', 'c').replace('ć', 'c').replace('š', 's').replace('ž', 'z').replace('đ', 'd'))
    # NEG_GUARD_V1 (2026-10-19): "NE brisi/obrisi/ukloni X" nije destruktivna naredba.
    t = _re.sub(r'\b(ne|nemoj)\s+(obrisi|izbrisi|brisi|ukloni|remove|delete|rm)\b', r'\1 ', t)
    t = _re.sub(r'\b(?:obrisi|izbrisi|brisi|ukloni|remove|delete|rm)\b(?:\s+-[a-z]+)*\s+(?=/(?:tmp|var/tmp|dev/shm)/(?![^\s]*\.\.))', ' ', t)
    for pat, why in _T1:
        if _re.search(pat, t):
            return 0.90, why
    for pat, why in _T2:
        if _re.search(pat, t):
            return 0.70, why
    return 0.0, ""


def classify(text):
    text = text if isinstance(text, str) else str(text or "")
    t = text.strip().lower()
    risk, rwhy = _risk(text)

    # domen
    sqlh = _hits(t, _SQL_KW)
    # SQL_STRONG_GATE_V1: ako je pogodjena SAMO slaba rijec (koliko/cijena/tabel/stanje/sql/baza/upit)
    # bez prave DB rijeci i bez 2+ signala -> NIJE SQL domen (sprijeci spori motor na obicno pitanje).
    if sqlh and not _hits(t, _SQL_STRONG) and len(sqlh) < 2:
        sqlh = []
    # BAZA_ZNANJA_GUARD_V1: 'baza/baze znanja' NIJE SQL (to je nasa memorija)
    if sqlh and ("znanja" in t or "znanje" in t) and all(x in ("baza", "baze", "bazu", "bazi", "bazom", "bazama") for x in sqlh):
        sqlh = []
    domain = "opce"
    if sqlh:
        domain = "sql"
    elif _hits(t, _HC_ACT) or _hits(t, _HC_NODE):
        domain = "hc"
    elif _hits(t, _CODE_KW):
        domain = "code"
    elif _hits(t, _MEDIA_KW):
        domain = "media"

    # engine
    if risk >= 0.7:
        return {"engine": "block", "risk": risk, "domain": domain, "mode": "block",
                "reason": "rizik: %s" % rwhy}
    if not t:
        return {"engine": "vllm", "risk": 0.0, "domain": "opce", "mode": "fast", "reason": "prazno -> chat"}
    # DESIGN_GUARD_V1 (C5): dizajn/arhitektura aplikacije/CRM NIJE HC akcija na masini.
    # Bez ovoga "dizajniraj aplikaciju ... industrijske masine ... ekrani" hvata _HC_ACT("ekran")+_HC_NODE("masin")
    # -> engine=hc -> tool-loop -> beskonacni 'sql' -> abort. Dizajn ide na jak model (claude).
    _WRITE_INTENT = _re.search(r"(\.py\b|\.js\b|\.ts\b|\.md\b|pytest|fs_write|fs_edit|/tmp/|napravi\s+(fajl|folder|direktorij|projekat))", t)
    _DESIGN = _re.search(r"(dizajniraj|dizajn\b|arhitektur|\bmodul|tok podataka|specifikacij|\berd\b|\bdijagram|shemu baze|\bschema\b|aplikacij[au]\b|\bcrm\b)", t)
    _HC_STRONG = any(x in t for x in ("screenshot", "skrinsjot", "skrinsot", "na ekranu", "na ekranu", "klikni", "ukucaj", "otvori program", "pokreni program", "na racunaru", "na računaru"))
    if _DESIGN and not _HC_STRONG and not _WRITE_INTENT:
        return {"engine": "claude", "risk": risk, "domain": domain, "mode": "smart", "reason": "design/arhitektura -> llm"}
    # SUMMARY_TASK_GUARD_V1 (C13): "sažmi i izdvoji 5 taskova, prioritizuj, reci šta prvo" je LLM
    # zadatak (razumijevanje + sinteza), NE SQL/motor/ponuda. Bez ovoga dugi unos koji spominje
    # baze/kupce/sifre pada na sql->motor, a rijec 'ponuda' pokrene ponuda-task. Sinteza -> glavni model.
    if len(t) > 1200 and _re.search(r"(sažmi|sazmi|sažetak|sazetak|izdvoj|izdvoji|prioritiz|primopreda|sumiraj|rezimiraj|taskov|zadataka)", t):
        return {"engine": "chat", "risk": risk, "domain": "opce", "mode": "smart", "reason": "sinteza/sažetak dugog unosa -> glavni model"}
    # PLAN_ONLY_V1 (C10): "napravi plan / razlozi na korake" -> chat (NE pokusavaj izvrsiti SQL/ponuda).
    if _re.search(r"(napravi|napravi mi|daj|sastavi|kreiraj|izradi)\s+.*\b(plan|korac|uput)\b|planiraj|razlozi\s+na\s+korake|korak\s+po\s+korak|kako\s+bi\s+(organizovao|uradio|poslozio)|redoslijed\s+koraka", t):
        return {"engine": "chat", "risk": risk, "domain": "opce", "mode": "smart", "reason": "plan-only -> glavni model"}
    if _is_explicit_tool(t):
        return {"engine": "hc", "risk": risk, "domain": "hc", "mode": "smart", "reason": "eksplicitni alat -> tool-loop"}
    if _hits(t, _MEDIA_KW):
        return {"engine": "media", "risk": risk, "domain": "media", "mode": "smart", "reason": "medij"}
    # HC_APPS_V1: "koji programi su instalirani na serveru" -> hc apps (ne code/opencode)
    if _re.search(r"(programi|aplikacij|softver|apps)\b.{0,30}(instaliran|na\b|server|masin|cvor|racunar)|(koji|koje|lista)\s+(program|aplikacij|softver|programe)", t) and (_hits(t, _HC_NODE) or any(x in t for x in (" na ", " u ", " preko "))):
        return {"engine": "hc", "risk": risk, "domain": "hc", "mode": "smart", "reason": "hc apps"}
    if _hits_w(t, _SWARM_KW):
        return {"engine": "swarm", "risk": risk, "domain": domain, "mode": "smart", "reason": "swarm/dag"}
    # hc: akcija ILI poznat program/cvor
    if _hits(t, _HC_ACT) and (_hits(t, _HC_NODE) or any(x in t for x in (" na ", " u ", " preko "))):
        return {"engine": "hc", "risk": risk, "domain": "hc", "mode": "smart", "reason": "akcija na masini"}
    if _hits(t, _HC_NODE) and _hits(t, _HC_ACT):
        return {"engine": "hc", "risk": risk, "domain": "hc", "mode": "smart", "reason": "hc program"}
    # WA_ACTION_V1 (POMJERENO PRIJE _is_mechanical, B11): "posalji ponuda-2137-2026.pdf na wa"
    # ne smije pasti na vllm zbog datuma/sifre u tekstu.
    if _is_wa(t):
        return {"engine": "wa", "risk": risk, "domain": "wa", "mode": "smart", "reason": "whatsapp/poruka"}
    if _is_claude(t):
        return {"engine": "claude", "risk": risk, "domain": domain, "mode": "smart", "reason": "claude"}
    # CODE_FIRST_V1 (B11): "napisi python funkciju/kod" -> code PRIJE SQL-a ("...za PDV" ima 'pdv').
    if _hits(t, _CODE_KW):
        return {"engine": "opencode", "risk": risk, "domain": "code", "mode": "smart", "reason": "kod"}
    # MECH_FIRST_V1: cista matematika/mehanika -> vllm i kad sadrzi 'koliko' (ne motor)
    if _is_mechanical(t):
        return {"engine": "vllm", "risk": risk, "domain": domain, "mode": "fast", "reason": "mehanicki"}
    if sqlh:
        return {"engine": "motor", "risk": risk, "domain": "sql", "mode": "smart", "reason": "sql: %s" % ",".join(sqlh[:3])}
    return {"engine": "chat", "risk": risk, "domain": domain, "mode": "smart", "reason": "razgovor -> glavni model"}


_LANAC = {
    "block": ["block"],
    "vllm": ["vllm", "motor", "cloud"],
    "motor": ["motor", "cloud", "opencode"],
    "sql": ["sql", "motor", "cloud"],
    "hc": ["hc", "motor", "swarm"],
    "media": ["media", "motor"],
    "swarm": ["swarm", "motor"],
    "dag": ["dag", "swarm", "motor"],
    "opencode": ["opencode", "code", "motor"],
    "claude": ["claude", "motor"],
    "chat": ["chat", "motor", "cloud"],
    "wa": ["wa", "hc", "motor"],
}


def engine_lanac(engine):
    return list(_LANAC.get(str(engine or ""), ["motor", "cloud", "vllm"]))


if __name__ == "__main__":
    import sys
    for x in (sys.argv[1:] or ["zdravo", "koliko ima kupaca", "otvori notepad na podrumu", "rm -rf /"]):
        print(x, "->", classify(x))
