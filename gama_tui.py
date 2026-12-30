# -*- coding: utf-8 -*-
"""GAMA harness TUI (curses, stdlib) — standalone terminal interface.

Commands:
  python3 gama_tui.py                 # interactive TUI
  python3 gama_tui.py --prompt "..."  # one-shot (CI/test)
  python3 gama_tui.py --list-models   # list models
  python3 gama_tui.py --health        # health check
  python3 gama_tui.py --list-approvals # pending approvals (CI/test)
  python3 gama_tui.py --get-permission-mode [--sid SID]   # print current mode (headless)
  python3 gama_tui.py --set-permission-mode plan [--sid SID]  # set mode (headless)
  (default sid for permission flags: "local")
"""
import argparse
import json
import os
import queue
import re
import select
import signal
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = os.environ.get("GAMA_HARNESS_URL", "http://127.0.0.1:7125")
ENV_FILE = "/etc/gama-harness.env"
MAX_TEXT = 100_000
STREAM_CAP = 100_000
STREAM_TIMEOUT = 120

# TUI themes and command palette (Ctrl+P); parse/theme helpers are testable without curses.
THEME_DARK = "dark"
THEME_LIGHT = "light"
THEMES = (
    THEME_DARK,
    THEME_LIGHT,
    "default",
    "midnight",
    "nord",
    "dracula",
    "solarized",
    "gruvbox",
    "monokai",
    "tokyo",
    "catppuccin",
    "paper",
    "matrix",
    "contrast",
)
DEFAULT_THEME = THEME_DARK

# Permission modes (same canonical values as gama_permission_modes.MODES).
PERMISSION_MODES = ("default", "plan", "ask", "acceptEdits", "yolo")

THEME_ALIASES = {
    "tokyo-night": "tokyo",
    "tokyonight": "tokyo",
    "catppuccin-mocha": "catppuccin",
    "catppuccin-latte": "paper",
    "gruvbox-dark": "gruvbox",
    "solarized-dark": "solarized",
    "solarized-light": "paper",
    "high-contrast": "contrast",
}

_THEME_COLORS = {
    THEME_DARK: {"fg": "white", "dim": "cyan", "accent": "green", "panel": "default", "warn": "yellow"},
    THEME_LIGHT: {"fg": "black", "dim": "blue", "accent": "green", "panel": "default", "warn": "red"},
    "default": {"fg": "white", "dim": "cyan", "accent": "green", "panel": "default", "warn": "yellow"},
    "midnight": {"fg": "white", "dim": "blue", "accent": "cyan", "panel": "default", "warn": "yellow"},
    "nord": {"fg": "white", "dim": "blue", "accent": "cyan", "panel": "default", "warn": "yellow"},
    "dracula": {"fg": "white", "dim": "magenta", "accent": "cyan", "panel": "default", "warn": "yellow"},
    "solarized": {"fg": "yellow", "dim": "blue", "accent": "cyan", "panel": "default", "warn": "red"},
    "gruvbox": {"fg": "yellow", "dim": "red", "accent": "green", "panel": "default", "warn": "red"},
    "monokai": {"fg": "white", "dim": "magenta", "accent": "green", "panel": "default", "warn": "yellow"},
    "tokyo": {"fg": "white", "dim": "magenta", "accent": "blue", "panel": "default", "warn": "yellow"},
    "catppuccin": {"fg": "white", "dim": "magenta", "accent": "green", "panel": "default", "warn": "yellow"},
    "paper": {"fg": "black", "dim": "blue", "accent": "green", "panel": "default", "warn": "red"},
    "matrix": {"fg": "green", "dim": "green", "accent": "green", "panel": "black", "warn": "yellow"},
    "contrast": {"fg": "white", "dim": "yellow", "accent": "black", "panel": "blue", "warn": "yellow"},
}

# curses color parovi: (par, fg, bg) — bg None = terminal default.
THEME_PAIRS = (
    (1, "fg", "panel"),
    (2, "accent", None),
    (3, "dim", None),
    (4, "black", "accent"),
    (5, "fg", None),
    (6, "warn", None),
)

# tui.json: tema, keybinds i zvono
CONFIG_DIR = os.path.expanduser("~/.config/gama")
CONFIG_FILE = os.path.join(CONFIG_DIR, "tui.json")
KEYBIND_ACTIONS = (
    "palette", "sessions", "new", "model", "stats",
    "approvals", "stop", "theme", "clear", "help",
)
KEYBIND_DEFAULTS = {
    "palette": "^P",
    "sessions": "F6",
    "new": "F3",
    "model": "F2",
    "stats": "F4",
    "approvals": "F5",
    "stop": "ESC",
    "theme": "^T",
    "clear": "^L",
    "help": "?",
}
DEFAULT_NOTIFY = True
_FKEY_RE = re.compile(r"^F([1-9]|1[0-9]|2[0-4])$")

# (id, label, key) — redoslijed u paleti; izvrsavanje u App.run_command.
PALETTE_COMMANDS = (
    ("new_session", "Nova sesija", "F3"),
    ("sessions", "Sesije (lista/resume)", "F6"),
    ("model_next", "Model - sljedeci", "F2"),
    ("model", "Model (/model ime)", "/model"),
    ("stats", "Statistika", "F4"),
    ("status", "Status (health+stats)", "/status"),
    ("approvals", "Odobrenja", "F5"),
    ("permissions", "Dozvole (prikazi mode)", "/permissions"),
    ("permissions_next", "Dozvole - sljedeci mode", "/perm"),
    ("stop", "Zaustavi odgovor", "/stop"),
    ("undo", "Undo zadnje promjene", "/undo"),
    ("theme", "Tema (ciklus)", "Ctrl+T"),
    ("keybinds", "Tipke (/keybinds)", "/keybinds"),
    ("notify", "Zvono on/off (/notify)", "/notify"),
    ("clear", "Ocisti log", "Ctrl+L"),
    ("help", "Pomoc za tipke", "?"),
    ("quit", "Izlaz", "Ctrl+C"),
)

SLASH_COMMANDS = {
    "/clear": "clear",
    "/model": "model",
    "/status": "status",
    "/stop": "stop",
    "/undo": "undo",
    "/help": "help",
    "/sesije": "sessions",
    "/sessions": "sessions",
    "/tema": "theme",
    "/theme": "theme",
    "/keybinds": "keybinds",
    "/tipke": "keybinds",
    "/notify": "notify",
    "/zvono": "notify",
    "/permissions": "permissions",
    "/perm": "permissions",
}

SIDS_FILE = "/tmp/gama_tui_sids.json"

# perzistentna historija inputa (~/.config/gama/tui_history, 0600, max 100 linija)
HISTORY_MAX = 100
HISTORY_FILE = os.path.join(CONFIG_DIR, "tui_history")


def history_path():
    """Path to history; GAMA_TUI_HISTORY takes priority (tests/isolation)."""
    return os.environ.get("GAMA_TUI_HISTORY") or HISTORY_FILE


def append_history(entries, entry, limit=HISTORY_MAX):
    """Return a new history list with the added entry (bounded to limit).

    One entry = one line (newline -> space); empty entry is ignored.
    """
    out = [str(e) for e in (entries or [])]
    try:
        lim = int(limit)
    except Exception:
        lim = HISTORY_MAX
    if lim <= 0:
        return []
    raw = str(entry if entry is not None else "")
    line = raw.replace("\r\n", " ").replace("\r", " ").replace("\n", " ").strip()
    if line:
        out.append(line)
    return out[-lim:]


def _load_history():
    """Load history (best-effort, fail-open); return list of lines (max 100)."""
    try:
        p = history_path()
        with open(p, encoding="utf-8", errors="replace") as f:
            lines = [ln.rstrip("\r\n") for ln in f]
        lines = [ln for ln in lines if ln.strip()]
        return lines[-HISTORY_MAX:]
    except Exception:
        return []


def _save_history(entry):
    """Add entry to history and write file (0600, max 100 lines); True/False."""
    try:
        line = str(entry if entry is not None else "").replace(
            "\r\n", " ").replace("\r", " ").replace("\n", " ").strip()
        if not line:
            return False
        entries = append_history(_load_history(), line, HISTORY_MAX)
        p = history_path()
        d = os.path.dirname(p) or "."
        os.makedirs(d, mode=0o700, exist_ok=True)
        tmp = "%s.tmp.%d" % (p, os.getpid())
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write("\n".join(entries) + "\n")
        except Exception:
            try:
                os.unlink(tmp)
            except Exception:
                pass
            raise
        try:
            os.chmod(tmp, 0o600)
        except Exception:
            pass
        os.replace(tmp, p)
        try:
            os.chmod(p, 0o600)
        except Exception:
            pass
        return True
    except Exception:
        return False


def history_nav(history, idx, draft, direction):
    """History navigation (up/down arrows) -> (new_idx, text).

    idx == len(history) means "new entry" (draft). Up goes to older,
    Down to newer; Down from the newest returns the saved draft.
    """
    hist = [str(h) for h in (history or [])]
    n = len(hist)
    draft = str(draft if draft is not None else "")
    try:
        i = int(idx)
    except Exception:
        i = n
    i = min(max(i, 0), n)
    d = str(direction or "").strip().lower()
    if d in ("up", "u", "-1", "prev", "back"):
        if n == 0 or i <= 0:
            return (i, hist[0] if (n and i == 0) else draft)
        i -= 1
        return (i, hist[i])
    if d in ("down", "d", "1", "next", "forward"):
        if n == 0:
            return (0, draft)
        if i < n - 1:
            i += 1
            return (i, hist[i])
        return (n, draft)
    return (i, hist[i] if i < n else draft)


def edit_key(state, key):
    """Uredi input (text, cursor) za tipku -> (novi_text, novi_cursor).

    Podrzava: left/right/home/end, backspace/delete, insert (printable char).
    """
    if isinstance(state, dict):
        text = str(state.get("text") or "")
        cur = state.get("cursor", len(text))
    else:
        try:
            text, cur = state[0], state[1]
        except Exception:
            text, cur = state, None
        text = str(text if text is not None else "")
    try:
        cur = int(cur if cur is not None else len(text))
    except Exception:
        cur = len(text)
    cur = min(max(cur, 0), len(text))
    k = key if isinstance(key, str) else str(key or "")
    kl = k.lower()
    if kl in ("left", "arrow_left"):
        return (text, max(0, cur - 1))
    if kl in ("right", "arrow_right"):
        return (text, min(len(text), cur + 1))
    if kl in ("home", "ctrl-a", "\\x01"):
        return (text, 0)
    if kl in ("end", "ctrl-e", "\\x05"):
        return (text, len(text))
    if kl in ("backspace", "bs", "\\x7f", "\\b"):
        if cur <= 0:
            return (text, 0)
        return (text[:cur - 1] + text[cur:], cur - 1)
    if kl in ("delete", "del", "dc"):
        if cur >= len(text):
            return (text, cur)
        return (text[:cur] + text[cur + 1:], cur)
    if len(k) == 1 and k.isprintable():
        return (text[:cur] + k + text[cur:], cur + 1)
    return (text, cur)


HELP_LINES = (
    "Ctrl+P   komandna paleta (strelice + Enter)",
    "?        ova pomoc",
    "F2       model   F3 nova sesija",
    "F4       stats   F5 approvals",
    "F6       sesije (lista/resume)",
    "Ctrl+T   tema (ciklus kroz 14 paleta)",
    "Ctrl+L   ocisti log",
    "Input:   strelice lijevo/desno, Home/End, Delete/Backspace",
    "         strelice gore/dolje = historija unosa",
    "Slash:   /clear /model X /status /stop /undo /help /sesije",
    "         /theme <ime> /keybinds /notify on|off",
    "         /permissions [mode] (ili /perm) - dozvole",
    "Modes:   default plan ask acceptEdits yolo",
    "Teme:    dark light default midnight nord dracula solarized",
    "         gruvbox monokai tokyo catppuccin paper matrix contrast",
    "PgUp/PgDn skrol",
    "Ctrl+C   izlaz",
    "Esc      zatvori overlay / stop",
)


def normalize_theme(name):
    """Theme name/alias -> canonical name or None (case-insensitive)."""
    s = str(name or "").strip().lower()
    if not s:
        return None
    if s in THEMES:
        return s
    return THEME_ALIASES.get(s)


def theme_names():
    """Lista svih dostupnih tema (za /theme i paletu)."""
    return list(THEMES)


def theme_colors(theme):
    """Return color map for theme (fg/dim/accent/panel/warn); unknown -> default."""
    canon = normalize_theme(theme) or DEFAULT_THEME
    return dict(_THEME_COLORS.get(canon, _THEME_COLORS[DEFAULT_THEME]))


def next_theme(theme):
    """Next theme in cycle through all palettes (unknown -> first)."""
    canon = normalize_theme(theme)
    try:
        i = THEMES.index(canon)
    except ValueError:
        i = -1
    return THEMES[(i + 1) % len(THEMES)]


# ---- tui.json (tema, keybinds, zvono) ----
def config_path():
    """Path to tui.json; GAMA_TUI_CONFIG takes priority (tests/isolation)."""
    return os.environ.get("GAMA_TUI_CONFIG") or CONFIG_FILE


def default_config():
    return {"theme": DEFAULT_THEME, "keybinds": dict(KEYBIND_DEFAULTS),
            "notify": DEFAULT_NOTIFY}


def _clean_keybinds(raw):
    out = dict(KEYBIND_DEFAULTS)
    if isinstance(raw, dict):
        for action, spec in raw.items():
            if not isinstance(action, str) or not isinstance(spec, str):
                continue
            a = action.strip().lower()
            if a and parse_key_spec(spec) is not None:
                out[a] = spec.strip()
    return out


def load_config(path=None):
    """Load tui.json; missing/corrupt -> default (no exception)."""
    cfg = default_config()
    p = path or config_path()
    try:
        with open(p, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return cfg
    if not isinstance(raw, dict):
        return cfg
    theme = normalize_theme(raw.get("theme"))
    if theme:
        cfg["theme"] = theme
    cfg["keybinds"] = _clean_keybinds(raw.get("keybinds"))
    if isinstance(raw.get("notify"), bool):
        cfg["notify"] = raw["notify"]
    return cfg


def save_config(cfg, path=None):
    """Write tui.json (atomically via tmp file); return True/False."""
    p = path or config_path()
    base = {"theme": normalize_theme((cfg or {}).get("theme")) or DEFAULT_THEME,
            "keybinds": _clean_keybinds((cfg or {}).get("keybinds")),
            "notify": bool((cfg or {}).get("notify", DEFAULT_NOTIFY))}
    try:
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(base, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def load_keybinds(path=None):
    return load_config(path).get("keybinds") or dict(KEYBIND_DEFAULTS)


# ---- keybinds ----
def parse_key_spec(spec):
    """'^P' -> ('char','\\x10'); 'F6' -> ('fkey',6); 'ESC' -> ('char','\\x1b')."""
    s = str(spec or "").strip()
    if not s:
        return None
    if len(s) == 2 and s[0] == "^" and s[1].isalpha():
        return ("char", chr(ord(s[1].upper()) - 64))
    up = s.upper()
    if up in ("ESC", "ESCAPE"):
        return ("char", "\x1b")
    if up in ("ENTER", "RETURN"):
        return ("char", "\n")
    if up == "TAB":
        return ("char", "\t")
    if up in ("SPACE", "SPC"):
        return ("char", " ")
    m = _FKEY_RE.match(up)
    if m:
        return ("fkey", int(m.group(1)))
    if len(s) == 1:
        return ("char", s)
    return None


def keybind_value(spec, curses_mod=None):
    """Actual getch value for spec ('\\\\x10' or KEY_F6 int) or None."""
    parsed = parse_key_spec(spec)
    if parsed is None:
        return None
    kind, val = parsed
    if kind == "char":
        return val
    if curses_mod is None:
        try:
            import curses as curses_mod
        except Exception:
            return None
    return getattr(curses_mod, "KEY_F%d" % val, None)


def keybind_action(ch, keybinds=None, curses_mod=None):
    """Map getch input to action ('palette','stop',...) or None."""
    kb = keybinds if isinstance(keybinds, dict) and keybinds else KEYBIND_DEFAULTS
    for action, spec in kb.items():
        val = keybind_value(spec, curses_mod)
        if val is None:
            continue
        if type(ch) is type(val) and ch == val:
            return action
    return None


def format_keybinds(keybinds=None):
    """Citljiv prikaz keybindova (jedan po liniji)."""
    kb = keybinds if isinstance(keybinds, dict) and keybinds else KEYBIND_DEFAULTS
    return "\n".join("%-10s %s" % (a, kb[a]) for a in sorted(kb))


# ---- statusline ----
def _local_statusline(state):
    st = state if isinstance(state, dict) else {}
    model = str(st.get("model") or "auto")
    sid = str(st.get("sid") or "")
    sid = sid[-10:] if sid else "-"
    ctx = st.get("ctx_pct")
    ctx_s = ("%d%%" % ctx) if isinstance(ctx, (int, float)) else "--"
    cost = st.get("cost")
    cost_s = ("$%.4f" % cost) if isinstance(cost, (int, float)) else "$-"
    el = st.get("elapsed_s")
    if isinstance(el, (int, float)):
        el_s = ("%ds" % int(el)) if el < 60 else ("%dm%02ds" % (int(el) // 60, int(el) % 60))
    else:
        el_s = "--"
    appr = st.get("approvals")
    appr_s = ("%d" % appr) if isinstance(appr, (int, float)) else "-"
    fleet = str(st.get("fleet") or "?")
    parts = [model, sid, "ctx " + ctx_s, cost_s, el_s,
             "appr " + appr_s, "fleet " + fleet]
    pm = str(st.get("permission_mode") or "").strip()
    if pm:
        parts.append("perm " + pm)
    return " | ".join(parts)


def render_statusline(state, mode="concise"):
    """Use gama_statusline.render(state,'concise') if available, otherwise local."""
    st = state if isinstance(state, dict) else {}
    out = None
    try:
        import gama_statusline as _sl
    except Exception:
        _sl = None
    fn = getattr(_sl, "render", None)
    if callable(fn):
        try:
            out = fn(st, mode)
        except TypeError:
            try:
                out = fn(st)
            except Exception:
                out = None
        except Exception:
            out = None
    if not (isinstance(out, str) and out.strip()):
        out = _local_statusline(st)
    pm = str(st.get("permission_mode") or "").strip()
    if pm and ("perm " + pm) not in out:
        out = out + " | perm " + pm
    return out


def should_beep(notify, focused):
    """Beep only when notify is enabled and terminal is not focused."""
    return bool(notify) and not bool(focused)


def palette_commands(query=""):
    """Filtered palette commands (id,label,key); empty query = all."""
    q = str(query or "").strip().lower()
    if not q:
        return list(PALETTE_COMMANDS)
    return [c for c in PALETTE_COMMANDS
            if q in c[1].lower() or q in c[0].lower()]


def parse_palette_command(text):
    """'theme light' -> ('theme','light'); 'stats' -> ('stats',''); nepoznato -> None."""
    parts = str(text or "").strip().split()
    if not parts:
        return None
    name = parts[0].lower()
    if name not in [c[0] for c in PALETTE_COMMANDS]:
        return None
    return (name, " ".join(parts[1:]).strip().lower())


def parse_slash_command(text):
    """'/model x' -> ('model','x'); '/clear' -> ('clear',''); nepoznato -> None."""
    s = str(text or "").strip()
    if not s.startswith("/"):
        return None
    head, _, rest = s.partition(" ")
    name = SLASH_COMMANDS.get(head.lower())
    if not name:
        return None
    return (name, rest.strip())


def normalize_permission_mode(mode):
    """Canonical permission mode ('acceptEdits') or None if empty/unknown.

    Accepts the same aliases as the harness API: acceptEdits, acceptedits,
    accept_edits, accept-edits, edits; default/plan/ask/yolo case-insensitive.
    Unknown values return None (not 'default') so callers can reject them.
    """
    raw = str(mode if mode is not None else "").strip()
    if not raw:
        return None
    if raw in PERMISSION_MODES:
        return raw
    low = raw.lower()
    if low in ("acceptedits", "accept_edits", "accept-edits", "edits"):
        return "acceptEdits"
    if low in ("default", "plan", "ask", "yolo"):
        return low
    return None


def validate_permission_mode(mode):
    """Return True if mode is a valid permission mode (or alias)."""
    return normalize_permission_mode(mode) is not None


def parse_permissions_command(text):
    """Parse '/permissions [mode]' or '/perm [mode]'.

    Returns:
      ('show', '')          no argument -> show current mode
      ('set', '<canonical>') valid mode -> set mode
      ('invalid', '<raw>')  unknown mode
      None                  not a permissions slash command
    """
    s = str(text or "").strip()
    if not s.startswith("/"):
        return None
    parts = s.split()
    if not parts:
        return None
    head = parts[0].lower()
    if head not in ("/permissions", "/perm"):
        return None
    if len(parts) == 1:
        return ("show", "")
    raw = " ".join(parts[1:]).strip()
    canon = normalize_permission_mode(raw)
    if canon is None:
        return ("invalid", raw)
    return ("set", canon)


_resize_flag = threading.Event()


def _on_sigwinch(signum=None, frame=None):
    _resize_flag.set()
    return None


def _install_sigwinch(handler=None):
    try:
        signal.signal(signal.SIGWINCH, handler or _on_sigwinch)
        return True
    except (AttributeError, ValueError, OSError):
        return False


def _env_file_get(key):
    try:
        for ln in open(ENV_FILE, encoding="utf-8", errors="ignore"):
            if ln.startswith(key + "="):
                return ln.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception:
        pass
    return ""


def _token(cli_token=None):
    # CLI argument takes priority (safety: prevent env override)
    return str(cli_token or os.environ.get("GAMA_HARNESS_TOKEN") or _env_file_get("GAMA_HARNESS_TOKEN") or "")


def validate_base_url(base):
    """TUI_URL_SAFETY_V1: allow https anywhere, plain http only for loopback."""
    try:
        u = urllib.parse.urlsplit(str(base or ""))
        if u.scheme not in ("http", "https") or not u.hostname:
            return False, "invalid harness URL (must be http(s))"
        if u.scheme == "http" and (u.hostname or "").lower() not in ("127.0.0.1", "localhost", "::1"):
            return False, "refusing to send token over plain http to non-loopback host %s (use https)" % u.hostname
        return True, ""
    except Exception as e:
        return False, "invalid harness URL: %s" % str(e)[:120]


class _SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    """TUI_REDIRECT_GUARD_V1: never forward X-Token on cross-origin redirects."""

    def __init__(self, base):
        super().__init__()
        u = urllib.parse.urlsplit(str(base or ""))
        self._origin = (u.scheme.lower(), (u.hostname or "").lower(), u.port or (443 if u.scheme == "https" else 80))

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            nu = urllib.parse.urlsplit(urllib.parse.urljoin(req.full_url, str(newurl)))
            origin = (nu.scheme.lower(), (nu.hostname or "").lower(), nu.port or (443 if nu.scheme == "https" else 80))
        except Exception:
            raise urllib.error.HTTPError(req.full_url, code, "invalid redirect", headers, fp)
        if origin != self._origin:
            raise urllib.error.HTTPError(req.full_url, code, "cross-origin redirect blocked", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_url(req, base, timeout):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _SameOriginRedirect(base))
    return opener.open(req, timeout=timeout)


def _http(method, path, body=None, token="", base=DEFAULT_BASE, timeout=60):
    _ok_b, _err_b = validate_base_url(base)
    if not _ok_b:
        return {"ok": False, "status": 0, "err": _err_b}
    url = str(base).rstrip("/") + path
    data = None
    headers = {"X-Token": token or ""}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with _open_url(req, base, timeout) as r:
            raw = r.read(MAX_TEXT)
            return {"ok": True, "status": r.status, "data": json.loads(raw.decode("utf-8", "replace") or "{}")}
    except urllib.error.HTTPError as e:
        try:
            raw = e.read(MAX_TEXT).decode("utf-8", "replace")
        except Exception:
            raw = ""
        return {"ok": False, "status": e.code, "err": raw[:300]}
    except Exception as e:
        return {"ok": False, "status": 0, "err": str(e)[:300]}


_SID_SEQ = [0]


def new_sid():
    """TUI_SID_UNIQUE_V1: unique sid even when two calls occur in the same second."""
    try:
        _SID_SEQ[0] += 1
        import uuid as _uuid
        return "tui-%d-%s" % (int(time.time()), _uuid.uuid4().hex[:6])
    except Exception:
        return "tui-%d-%d" % (int(time.time()), os.getpid())


def chat(prompt, sid, model=None, token="", base=DEFAULT_BASE, timeout=120):
    body = {"text": prompt, "sid": sid}
    if model:
        body["model"] = model
    r = _http("POST", "/chat", body, token=token, base=base, timeout=timeout)
    if not r.get("ok"):
        return {"ok": False, "say": "greška: %s" % r.get("err")}
    d = r.get("data") or {}
    say = d.get("say") or d.get("answer") or d.get("text") or json.dumps(d, ensure_ascii=False)[:4000]
    return {"ok": bool(d.get("ok", True)), "say": str(say), "raw": d}


def list_models_status(token="", base=DEFAULT_BASE):
    """Return (items, err); err is None when HTTP/JSON OK (TUI_CLI_ERR_V1)."""
    r = _http("GET", "/v1/models", token=token, base=base, timeout=20)
    if not r.get("ok"):
        return [], str(r.get("err") or ("HTTP %s" % r.get("status") if r.get("status") else "greska"))
    d = r.get("data") or {}
    items = d.get("data") or d.get("models") or []
    out = []
    for it in items:
        if isinstance(it, dict):
            out.append(str(it.get("id") or it.get("name") or ""))
        else:
            out.append(str(it))
    return [x for x in out if x], None


def list_models(token="", base=DEFAULT_BASE):
    return list_models_status(token, base)[0]


def health(token="", base=DEFAULT_BASE):
    r = _http("GET", "/health", token=token, base=base, timeout=10)
    return r


def _fmt_status(h):
    if not h.get("ok"):
        return "offline (%s)" % (h.get("err") or h.get("status"))
    d = h.get("data") or {}
    return "online · %s" % (d.get("ver") or d.get("version") or "ok")


def truncate(s, n):
    s = str(s or "")
    return s if len(s) <= n else s[: n - 1] + "…"


def _parse_sse_line(line):
    """SSE line -> event dict or None (comment, empty, non-JSON, [DONE])."""
    if isinstance(line, (bytes, bytearray)):
        line = bytes(line).decode("utf-8", "replace")
    s = str(line or "").strip()
    if not s or s.startswith(":"):
        return None
    if s.startswith("data:"):
        s = s[5:].strip()
    if not s or s == "[DONE]":
        return None
    try:
        ev = json.loads(s)
    except Exception:
        return None
    return ev if isinstance(ev, dict) else None


def _consume_sse(lines, on_event=None):
    events = []
    for ln in lines or []:
        ev = _parse_sse_line(ln)
        if ev is None:
            continue
        events.append(ev)
        if on_event is not None:
            try:
                on_event(ev)
            except Exception:
                pass
    return events


def _join_gama_text(events):
    out = []
    for ev in events or []:
        if isinstance(ev, dict) and ev.get("type") == "gama_text":
            out.append(str(ev.get("text") or ""))
    return "".join(out)


def _stream_ticket(sid, token="", base=DEFAULT_BASE, timeout=10):
    r = _http("POST", "/stream/ticket", {"sid": sid}, token=token, base=base, timeout=timeout)
    d = r.get("data") or {}
    ticket = d.get("ticket") if isinstance(d, dict) else ""
    if not r.get("ok") or not isinstance(ticket, str) or not ticket:
        return ""
    return ticket


def stream_chat(prompt, sid, model=None, token="", base=DEFAULT_BASE,
                timeout=STREAM_TIMEOUT, on_chunk=None):
    """Ticket + SSE /stream; /chat triggers the response. Returns {ok, say, streamed}."""
    _ok_b, _err_b = validate_base_url(base)
    if not _ok_b:
        return {"ok": False, "say": "", "streamed": False, "err": _err_b}
    ticket = _stream_ticket(sid, token=token, base=base)
    if not ticket:
        return {"ok": False, "say": "", "streamed": False, "err": "ticket"}
    url = str(base).rstrip("/") + "/stream?" + urllib.parse.urlencode(
        {"ticket": ticket, "sid": sid})
    state = {"text": "", "events": 0, "err": ""}
    stop = threading.Event()

    def reader():
        try:
            req = urllib.request.Request(url, headers={"X-Token": token or ""})
            resp = _open_url(req, base, timeout)
            sock = None
            try:
                sock = resp.fp.raw._sock
            except Exception:
                sock = None
            buf = b""
            while not stop.is_set():
                if sock is not None:
                    try:
                        ready, _, _ = select.select([sock], [], [], 0.3)
                    except (OSError, ValueError):
                        break
                    if not ready:
                        continue
                try:
                    chunk = resp.read1(4096)
                except socket.timeout:
                    continue
                except Exception as e:
                    state["err"] = state["err"] or ("read: %r" % (e,))
                    break
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw_line, buf = buf.split(b"\n", 1)
                    ev = _parse_sse_line(raw_line)
                    if ev is None:
                        continue
                    state["events"] += 1
                    if ev.get("type") != "gama_text":
                        continue
                    piece = str(ev.get("text") or "")
                    if not piece:
                        continue
                    state["text"] += piece
                    if len(state["text"]) > STREAM_CAP:
                        state["text"] = state["text"][:STREAM_CAP]
                        stop.set()
                        break
                    if on_chunk is not None:
                        try:
                            on_chunk(piece)
                        except Exception:
                            pass
            try:
                resp.close()
            except Exception:
                pass
        except Exception as e:
            state["err"] = state["err"] or ("connect: %r" % (e,))

    th = threading.Thread(target=reader, daemon=True)
    th.start()
    time.sleep(0.2)
    chat_r = chat(prompt, sid, model=model, token=token, base=base, timeout=timeout)
    deadline = time.time() + 2.0
    while time.time() < deadline and not state["text"] and th.is_alive():
        time.sleep(0.05)
    time.sleep(0.3)
    stop.set()
    th.join(2.0)
    text = state["text"]
    return {
        "ok": bool(text) or bool(chat_r.get("ok")),
        "say": text or chat_r.get("say") or "",
        "streamed": bool(text),
        "chat": chat_r,
        "events": state["events"],
        "err": state["err"],
    }


def run_prompt(prompt, model=None, token="", base=DEFAULT_BASE):
    sid = "tui-%d" % int(time.time())
    r = chat(prompt, sid, model=model, token=token, base=base)
    print(r.get("say") or "")
    return 0 if r.get("ok") else 1


def _parse_approval_command(text):
    """'approve <id>' / 'deny <id>' -> (akcija, id); inace None."""
    parts = str(text or "").strip().split()
    if len(parts) != 2:
        return None
    act = parts[0].lower()
    if act not in ("approve", "deny"):
        return None
    aid = parts[1].strip()
    return (act, aid) if aid else None


def list_approvals(token="", base=DEFAULT_BASE):
    """GET /admin/panel -> approvals_pending (jedina ruta koja listu vraca)."""
    r = _http("GET", "/admin/panel", token=token, base=base, timeout=15)
    d = r.get("data") if isinstance(r.get("data"), dict) else {}
    items = d.get("approvals_pending")
    if not isinstance(items, list):
        items = []
    return {"ok": bool(r.get("ok")), "items": items,
            "status": r.get("status"), "err": r.get("err")}


def approve_action(action, aid, sid, token="", base=DEFAULT_BASE):
    """POST /approve {id, sid, action, decision}; server podrzava approve i deny."""
    act = str(action or "").strip().lower()
    if act not in ("approve", "deny"):
        return {"ok": False, "err": "nepoznata akcija: %s" % act}
    body = {"id": str(aid or "").strip(), "sid": str(sid or "").strip(),
            "action": act, "decision": act}
    return _http("POST", "/approve", body, token=token, base=base, timeout=20)



def _read_sids():
    """Local session index from /tmp/gama_tui_sids.json (dict sid -> {ts,log})."""
    try:
        with open(SIDS_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _write_sids(store):
    try:
        with open(SIDS_FILE, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False)
        return True
    except Exception:
        return False


def remember_sid(sid, log=None):
    """Remember sid and (optionally) local log for resume without server."""
    sid = str(sid or "").strip()
    if not sid:
        return False
    store = _read_sids()
    prev = store.get(sid) if isinstance(store.get(sid), dict) else {}
    rec = {"ts": int(time.time()), "log": list(log if log is not None else (prev.get("log") or []))}
    store[sid] = rec
    return _write_sids(store)


def local_sid_log(sid):
    """Return locally saved session log (list of lines) or []."""
    rec = _read_sids().get(str(sid or "").strip())
    if isinstance(rec, dict) and isinstance(rec.get("log"), list):
        return [str(x) for x in rec["log"]]
    return []


def list_sessions(token="", base=DEFAULT_BASE):
    """GET /sessions -> {ok, items:[{sid,ts,n,title,last}], count, err}."""
    r = _http("GET", "/sessions", token=token, base=base, timeout=15)
    d = r.get("data") if isinstance(r.get("data"), dict) else {}
    items = d.get("sessions")
    if not isinstance(items, list):
        items = []
    return {"ok": bool(r.get("ok")), "items": items,
            "count": d.get("count", len(items)),
            "status": r.get("status"), "err": r.get("err")}


def session_history(sid, token="", base=DEFAULT_BASE):
    """GET /session?sid=... -> {ok, msgs:[{role,content}], err}."""
    q = urllib.parse.urlencode({"sid": str(sid or "")})
    r = _http("GET", "/session?" + q, token=token, base=base, timeout=15)
    d = r.get("data") if isinstance(r.get("data"), dict) else {}
    msgs = d.get("msgs")
    if not isinstance(msgs, list):
        msgs = []
    return {"ok": bool(r.get("ok")), "msgs": msgs,
            "status": r.get("status"), "err": r.get("err")}


def stop_session(sid, token="", base=DEFAULT_BASE):
    """POST /stop {sid} — stop the current response for the session."""
    return _http("POST", "/stop", {"sid": str(sid or "")},
                 token=token, base=base, timeout=15)


def _permission_mode_result(r, fallback_mode=""):
    """Normalize an _http response for /permissions/mode -> {ok, mode, ...}."""
    if not isinstance(r, dict):
        return {"ok": False, "mode": "", "status": 0, "err": "invalid response"}
    if not r.get("ok"):
        err = r.get("err")
        if not err:
            st = r.get("status")
            err = ("HTTP %s" % st) if st else "greska"
        return {"ok": False, "mode": "", "status": r.get("status"),
                "err": str(err)[:300]}
    d = r.get("data")
    d = d if isinstance(d, dict) else {}
    if d.get("ok") is False:
        return {"ok": False, "mode": "", "status": r.get("status"),
                "err": str(d.get("err") or "greska")[:300]}
    raw = d.get("mode")
    mode = normalize_permission_mode(raw)
    if mode is None and fallback_mode:
        mode = normalize_permission_mode(fallback_mode)
    if mode is None:
        return {"ok": False, "mode": "", "status": r.get("status"),
                "err": ("nepoznat mode: %s" % str(raw or ""))[:300]}
    out = {"ok": True, "mode": mode, "status": r.get("status")}
    if isinstance(d.get("modes"), list):
        out["modes"] = [str(x) for x in d["modes"]]
    if d.get("sid") is not None:
        out["sid"] = str(d.get("sid") or "")
    return out


def get_permission_mode(sid="", token="", base=DEFAULT_BASE, timeout=15):
    """GET /permissions/mode?sid=... -> {ok, mode, modes?, status?, err?}.

    Falls back to POST /permissions/mode {sid} (the handler returns current
    mode when no 'mode' field is present) when GET is not routed (404/405).
    Never raises: transport/HTTP errors are returned as {ok: False, err: ...}.
    """
    sid_s = str(sid or "").strip()
    path = "/permissions/mode"
    if sid_s:
        path += "?" + urllib.parse.urlencode({"sid": sid_s})
    try:
        r = _http("GET", path, token=token, base=base, timeout=timeout)
    except Exception as e:
        return {"ok": False, "mode": "", "status": 0, "err": str(e)[:300]}
    res = _permission_mode_result(r)
    if res.get("ok"):
        return res
    if isinstance(r, dict) and r.get("status") in (404, 405):
        try:
            r2 = _http("POST", "/permissions/mode", {"sid": sid_s},
                       token=token, base=base, timeout=timeout)
        except Exception as e:
            return {"ok": False, "mode": "", "status": 0, "err": str(e)[:300]}
        return _permission_mode_result(r2)
    return res


def set_permission_mode(sid, mode, token="", base=DEFAULT_BASE, timeout=15):
    """POST /permissions/mode {sid, mode} -> {ok, mode, status?, err?}.

    Mode is validated/normalized locally first; unknown modes return an error
    without sending a request. Never raises.
    """
    sid_s = str(sid or "").strip()
    canon = normalize_permission_mode(mode)
    if canon is None:
        return {"ok": False, "mode": "", "status": 0,
                "err": "invalid mode: %s" % str(mode if mode is not None else "").strip()[:80]}
    try:
        r = _http("POST", "/permissions/mode", {"sid": sid_s, "mode": canon},
                  token=token, base=base, timeout=timeout)
    except Exception as e:
        return {"ok": False, "mode": "", "status": 0, "err": str(e)[:300]}
    return _permission_mode_result(r, fallback_mode=canon)


def status_summary(token="", base=DEFAULT_BASE):
    """GET /health + /stats -> kratak status string."""
    h = health(token, base)
    parts = [_fmt_status(h)]
    try:
        s = _http("GET", "/stats", token=token, base=base, timeout=10)
    except Exception:
        s = {"ok": False}
    if s.get("ok"):
        d = s.get("data") or {}
        bits = []
        if d.get("tools") is not None:
            bits.append("tools=%s" % d.get("tools"))
        if d.get("model"):
            bits.append("model=%s" % d.get("model"))
        if d.get("uptime_s") is not None:
            bits.append("uptime=%ss" % d.get("uptime_s"))
        if bits:
            parts.append(" ".join(bits))
    return " · ".join(parts)


class App:
    def __init__(self, token, base, model=None, theme=None, config=None, config_path_=None):
        import curses
        self.curses = curses
        self.token = token
        self.base = base
        self.model = model or ""
        self.sid = new_sid()
        self.lines = []
        self.stream_text = ""
        self.input = ""
        self.cursor = 0
        self.history = _load_history()
        self.hist_idx = len(self.history)
        self.hist_draft = ""
        self.q = queue.Queue()
        self.busy = False
        self.scroll = 0
        self.status = "provjera…"
        self.models = []
        self._cfg_path = config_path_ or config_path()
        self.config = dict(config) if isinstance(config, dict) else load_config(self._cfg_path)
        chosen = normalize_theme(theme) or normalize_theme(self.config.get("theme")) or DEFAULT_THEME
        self.theme = chosen
        self.keybinds = _clean_keybinds(self.config.get("keybinds"))
        self.notify = bool(self.config.get("notify", DEFAULT_NOTIFY))
        self.focused = True
        self.approvals_count = 0
        self.permission_mode = ""
        self.ctx_pct = None
        self.cost = None
        self.turn_start = None
        self.elapsed_s = None
        self.palette_open = False
        self.palette_idx = 0
        self.palette_filter = ""
        self.sessions_open = False
        self.sessions = []
        self.sessions_idx = 0
        self.help_open = False
        self.running = True

    def status_state(self):
        """Stanje za statusline (model | sid | ctx% | cost | elapsed | approvals | fleet)."""
        return {
            "model": self.model or "auto",
            "sid": self.sid,
            "ctx_pct": self.ctx_pct,
            "cost": self.cost,
            "elapsed_s": self.elapsed_s,
            "approvals": self.approvals_count,
            "fleet": self.status,
            "permission_mode": self.permission_mode,
        }

    def update_statusline(self, approvals=None, ctx_pct=None, cost=None):
        if approvals is not None:
            self.approvals_count = approvals
        if ctx_pct is not None:
            self.ctx_pct = ctx_pct
        if cost is not None:
            self.cost = cost
        if self.turn_start is not None:
            self.elapsed_s = max(0, int(time.time() - self.turn_start))
        return render_statusline(self.status_state(), "concise")

    def _persist_config(self):
        cfg = load_config(self._cfg_path)
        cfg["theme"] = self.theme
        cfg["keybinds"] = dict(self.keybinds)
        cfg["notify"] = bool(self.notify)
        self.config = cfg
        return save_config(cfg, self._cfg_path)

    def _color(self, name, default=0):
        if name in ("default", "", None):
            return -1
        return getattr(self.curses, "COLOR_" + str(name).upper(), default)

    def init_colors(self, stdscr=None):
        """Postavi curses color parove (THEME_PAIRS) za trenutnu temu."""
        curses = self.curses
        try:
            curses.start_color()
            try:
                curses.use_default_colors()
            except curses.error:
                pass
            spec = theme_colors(self.theme)
            for pair, fg, bg in THEME_PAIRS:
                fg_name = spec.get(fg, fg) if fg in spec else fg
                bg_name = (spec.get(bg, bg) if bg in spec else bg) if bg else None
                curses.init_pair(pair, self._color(fg_name), self._color(bg_name))
            if stdscr is not None:
                stdscr.bkgd(" ", curses.color_pair(1))
        except Exception:
            pass

    def add(self, text):
        for ln in str(text).splitlines() or [""]:
            self.lines.append(ln)
        self.lines = self.lines[-2000:]
        self.scroll = 0

    def display_lines(self):
        out = list(self.lines)
        if self.stream_text:
            out.extend(str(self.stream_text).splitlines() or [""])
        return out[-2000:]

    def _fmt_approvals(self, r):
        if not r.get("ok"):
            return ("[approvals] lista nije dostupna (%s) - unesi: approve <id> / deny <id>"
                    % (r.get("err") or r.get("status")))
        items = r.get("items") or []
        if not items:
            return "[approvals] nema pending zahtjeva"
        out = ["[approvals] pending (max 10):"]
        for it in items[:10]:
            out.append("  %s | %s | %s" % (it.get("id"), it.get("tool"), it.get("rule") or ""))
        return "\n".join(out)

    def _approval_command(self, action, aid):
        act = str(action).lower()
        r = approve_action(act, aid, self.sid, token=self.token, base=self.base)
        return "[approve] %s %s -> %s" % (act, aid,
                                          truncate(json.dumps(r, ensure_ascii=False), 800))

    # ---- tema ----
    def toggle_theme(self):
        self.theme = next_theme(self.theme)
        self.init_colors()
        self._persist_config()
        self.add("[tema] " + self.theme)
        return self.theme

    def set_theme(self, name):
        canon = normalize_theme(name)
        if not canon:
            self.add("[tema] nepoznata '%s' (dostupno: %s)"
                     % (str(name or "").strip(), ", ".join(THEMES)))
            return None
        self.theme = canon
        self.init_colors()
        self._persist_config()
        self.add("[tema] " + canon)
        return canon

    def set_notify(self, arg):
        a = str(arg or "").strip().lower()
        if a in ("on", "1", "true", "da", "yes"):
            self.notify = True
        elif a in ("off", "0", "false", "ne", "no"):
            self.notify = False
        else:
            self.add("[notify] %s (koristi /notify on|off)" % ("on" if self.notify else "off"))
            return self.notify
        self._persist_config()
        self.add("[notify] " + ("on" if self.notify else "off"))
        return self.notify

    def show_keybinds(self):
        self.add("[keybinds]\n" + format_keybinds(self.keybinds)
                 + "\n(izmjena: " + self._cfg_path + ")")

    def _maybe_beep(self, stdscr=None):
        """curses.beep() when response is done, notify on and focus is lost."""
        if not should_beep(self.notify, self.focused):
            return False
        try:
            target = stdscr or getattr(self, "stdscr", None)
            if target is not None:
                target.beep()
            else:
                self.curses.beep()
            return True
        except Exception:
            return False

    # ---- sessions (F6) ----
    def _persist_sid(self):
        try:
            remember_sid(self.sid, self.lines)
        except Exception:
            pass

    def open_sessions(self):
        """GET /sessions -> overlay list; selection performs resume (restore log)."""
        r = list_sessions(self.token, self.base)
        self.sessions = r.get("items") or []
        self.sessions_idx = 0
        self.sessions_open = True
        if not r.get("ok"):
            self.add("[sesije] lista nije dostupna (%s)" % (r.get("err") or r.get("status")))
        elif not self.sessions:
            self.add("[sesije] nema sesija")
        return self.sessions

    def close_sessions(self):
        self.sessions_open = False
        self.sessions_idx = 0

    def move_sessions(self, delta):
        if not self.sessions:
            self.sessions_idx = 0
            return
        self.sessions_idx = (self.sessions_idx + delta) % len(self.sessions)

    def restore_session(self, sid):
        """Set sid and return log: server GET /session, otherwise local /tmp index."""
        sid = str(sid or "").strip()
        if not sid:
            return False
        self.sid = sid
        self.stream_text = ""
        self.scroll = 0
        h = session_history(sid, token=self.token, base=self.base)
        msgs = h.get("msgs") or []
        if msgs:
            self.lines = []
            for m in msgs:
                content = str((m or {}).get("content") or "")
                if not content:
                    continue
                role = str((m or {}).get("role") or "")
                self.lines.append(("> " if role == "user" else "") + content)
            self.add("[sesija] ucitana " + sid)
        else:
            log = local_sid_log(sid)
            self.lines = list(log) if log else []
            self.add("[sesija] " + sid + (" (lokalni log)" if log else ""))
        self._persist_sid()
        return True

    def select_session(self):
        if not self.sessions:
            self.close_sessions()
            return False
        idx = min(max(self.sessions_idx, 0), len(self.sessions) - 1)
        sid = str((self.sessions[idx] or {}).get("sid") or "")
        self.close_sessions()
        return self.restore_session(sid)

    # ---- permission mode ----
    def show_permission_mode(self):
        """GET current permission mode; show it and refresh statusline."""
        r = get_permission_mode(self.sid, token=self.token, base=self.base)
        if not isinstance(r, dict) or not r.get("ok"):
            err = r.get("err") if isinstance(r, dict) else "invalid response"
            if not err and isinstance(r, dict) and r.get("status"):
                err = "HTTP %s" % r.get("status")
            self.add("[permissions] nije dostupno (%s)" % (err or "greska"))
            return None
        mode = normalize_permission_mode(r.get("mode"))
        if mode is None:
            self.add("[permissions] nije dostupno (nepoznat mode)")
            return None
        self.permission_mode = mode
        self.add("[permissions] trenutni: %s (dostupno: %s; /permissions <mode>)"
                 % (mode, ", ".join(PERMISSION_MODES)))
        self.update_statusline()
        return mode

    def apply_permission_mode(self, mode):
        """Validate + POST permission mode; update message and statusline."""
        raw = str(mode if mode is not None else "").strip()
        canon = normalize_permission_mode(raw)
        if canon is None:
            self.add("[permissions] nepoznat mode '%s' (dostupno: %s)"
                     % (raw, ", ".join(PERMISSION_MODES)))
            return None
        r = set_permission_mode(self.sid, canon, token=self.token, base=self.base)
        if not isinstance(r, dict) or not r.get("ok"):
            err = r.get("err") if isinstance(r, dict) else "invalid response"
            if not err and isinstance(r, dict) and r.get("status"):
                err = "HTTP %s" % r.get("status")
            self.add("[permissions] greska (%s)" % (err or "greska"))
            return None
        mode2 = normalize_permission_mode(r.get("mode")) or canon
        self.permission_mode = mode2
        self.add("[permissions] mode: %s" % mode2)
        self.update_statusline()
        return mode2

    def cycle_permission_mode(self):
        """Set next permission mode in PERMISSION_MODES order."""
        cur = normalize_permission_mode(self.permission_mode)
        try:
            idx = PERMISSION_MODES.index(cur)
        except ValueError:
            idx = -1
        nxt = PERMISSION_MODES[(idx + 1) % len(PERMISSION_MODES)]
        return self.apply_permission_mode(nxt)

    def handle_permissions(self, text):
        """Handle '/permissions [mode]' / '/perm [mode]'; True if recognized."""
        parsed = parse_permissions_command(text)
        if parsed is None:
            return False
        action, arg = parsed
        if action == "show":
            self.show_permission_mode()
        elif action == "set":
            self.apply_permission_mode(arg)
        else:
            self.add("[permissions] nepoznat mode '%s' (dostupno: %s)"
                     % (arg, ", ".join(PERMISSION_MODES)))
        return True

    def handle_slash(self, text):
        """Execute slash command; return True if recognized and handled."""
        parsed = parse_slash_command(text)
        if parsed is None:
            return False
        name, arg = parsed
        if name == "clear":
            self.lines = []
            self.stream_text = ""
            self.scroll = 0
        elif name == "model":
            if arg:
                self.model = arg
                self.add("[model] " + self.model)
            else:
                self.add("[model] trenutni: %s (koristi /model <ime>)"
                         % (self.model or "auto"))
        elif name == "status":
            self.add("[status] " + status_summary(self.token, self.base))
        elif name == "stop":
            r = stop_session(self.sid, token=self.token, base=self.base)
            self.add("[stop] " + truncate(json.dumps(r.get("data") or r, ensure_ascii=False), 800))
        elif name == "undo":
            r = chat("/undo", self.sid, token=self.token, base=self.base)
            self.add("[undo] " + (r.get("say") or ""))
        elif name == "help":
            self.help_open = True
        elif name == "sessions":
            self.open_sessions()
        elif name == "theme":
            if arg:
                self.set_theme(arg)
            else:
                self.toggle_theme()
        elif name == "keybinds":
            self.show_keybinds()
        elif name == "notify":
            self.set_notify(arg)
        elif name == "permissions":
            self.handle_permissions(text)
        return True

    # ---- komandna paleta ----
    def open_palette(self):
        self.palette_open = True
        self.palette_idx = 0
        self.palette_filter = ""

    def close_palette(self):
        self.palette_open = False
        self.palette_filter = ""
        self.palette_idx = 0

    def palette_items(self):
        return palette_commands(self.palette_filter)

    def move_palette(self, delta):
        items = self.palette_items()
        if not items:
            self.palette_idx = 0
            return
        self.palette_idx = (self.palette_idx + delta) % len(items)

    def exec_palette(self):
        items = self.palette_items()
        if not items:
            self.close_palette()
            return
        idx = min(max(self.palette_idx, 0), len(items) - 1)
        cid = items[idx][0]
        self.close_palette()
        self.run_command(cid)

    def run_command(self, cid):
        """Execute palette command by id; return False if TUI should exit."""
        cid = str(cid or "")
        if cid == "new_session":
            self.new_session()
        elif cid == "sessions":
            self.open_sessions()
        elif cid == "model_next":
            self.cycle_model()
        elif cid == "model":
            self.handle_slash("/model")
        elif cid == "stats":
            r = _http("GET", "/stats", token=self.token, base=self.base, timeout=15)
            self.add("[stats] " + truncate(json.dumps(r.get("data") or r, ensure_ascii=False), 1500))
        elif cid == "status":
            self.add("[status] " + status_summary(self.token, self.base))
        elif cid == "approvals":
            _ar = list_approvals(self.token, self.base)
            self.approvals_count = len(_ar.get("items") or [])
            self.add(self._fmt_approvals(_ar))
        elif cid == "permissions":
            self.handle_permissions("/permissions")
        elif cid == "permissions_next":
            self.cycle_permission_mode()
        elif cid == "stop":
            self.handle_slash("/stop")
        elif cid == "undo":
            self.handle_slash("/undo")
        elif cid == "theme":
            self.toggle_theme()
        elif cid == "keybinds":
            self.show_keybinds()
        elif cid == "notify":
            self.set_notify("off" if self.notify else "on")
        elif cid == "clear":
            self.lines = []
            self.stream_text = ""
            self.scroll = 0
        elif cid == "help":
            self.help_open = True
        elif cid == "quit":
            self.running = False
            return False
        return True

    def new_session(self):
        self._persist_sid()
        self.sid = new_sid()
        self.stream_text = ""
        self.add("[nova sesija] " + self.sid)
        self._persist_sid()

    def cycle_model(self):
        if not self.models:
            self.add("[model] lista modela nije dostupna")
            return
        try:
            idx = self.models.index(self.model) if self.model in self.models else -1
            self.model = self.models[(idx + 1) % len(self.models)]
            self.add("[model] " + self.model)
        except Exception:
            pass


    def worker(self, text):
        def on_chunk(piece):
            self.q.put(("chunk", piece))

        try:
            r = stream_chat(text, self.sid, model=self.model or None,
                            token=self.token, base=self.base, on_chunk=on_chunk)
        except Exception as e:
            r = {"ok": False, "say": "greška: %s" % e, "streamed": False}
        if r.get("streamed"):
            self.q.put(("done", ""))
            return
        say = r.get("say") or ""
        if not say:
            c = chat(text, self.sid, model=self.model or None, token=self.token, base=self.base)
            say = c.get("say") or ""
        self.q.put(("reply", say))

    def _draw_overlay(self, stdscr, title, rows, selected=-1):
        """Modal overlay (palette/help) over content; no innerHTML equivalent."""
        curses = self.curses
        h, w = stdscr.getmaxyx()

        def cp(n):
            try:
                return curses.color_pair(n)
            except Exception:
                return 0

        try:
            bw = max(24, min(w - 6, 78))
            bh = max(5, min(len(rows) + 4, h - 1))
            x = max(0, (w - bw) // 2)
            y = max(0, (h - bh) // 2)
            for i in range(bh):
                stdscr.addnstr(y + i, 0, " " * (w - 1), w - 1, cp(1))
            stdscr.addnstr(y, x, truncate("+" + title + "-" * max(0, bw - len(title) - 3) + "+",
                                          bw - 1), bw - 1, cp(2) | curses.A_BOLD)
            for i in range(1, bh - 1):
                stdscr.addnstr(y + i, x, "|", 1, cp(1))
                if x + bw - 2 < w:
                    stdscr.addnstr(y + i, x + bw - 2, "|", 1, cp(1))
            stdscr.addnstr(y + bh - 1, x, "-" * max(0, bw - 1), bw - 1, cp(1))
            for i, r in enumerate(rows[:bh - 3]):
                yy = y + 1 + i
                attr = cp(4) | curses.A_BOLD if i == selected else cp(1)
                stdscr.addnstr(yy, x + 2, truncate(r, bw - 5), bw - 5, attr)
        except curses.error:
            pass

    def draw(self, stdscr):
        curses = self.curses
        h, w = stdscr.getmaxyx()

        def cp(n):
            try:
                return curses.color_pair(n)
            except Exception:
                return 0

        try:
            stdscr.erase()
            head = "GAMA TUI · %s · sid=%s · model=%s · tema=%s" % (
                self.status, self.sid[-10:], self.model or "auto", self.theme)
            if self.permission_mode:
                head += " · perm=%s" % self.permission_mode
            stdscr.addnstr(0, 0, truncate(head, w - 1), w - 1, cp(2) | curses.A_BOLD)
            logh = max(2, h - 5)
            lines = self.display_lines()
            visible = lines[max(0, len(lines) - logh - self.scroll): len(lines) - self.scroll]
            for i, ln in enumerate(visible[-logh:]):
                stdscr.addnstr(1 + i, 0, truncate(ln, w - 1), w - 1, cp(1))
            stdscr.addnstr(h - 4, 0, "-" * (w - 1), w - 1, cp(3))
            # input with horizontal scroll around cursor (arrows/Home/End)
            avail = max(1, w - 3)
            cur = min(max(int(self.cursor or 0), 0), len(self.input))
            start = cur - avail + 1 if cur >= avail else 0
            start = max(0, start)
            view = self.input[start:start + avail]
            prompt = "> " + view
            stdscr.addnstr(h - 3, 0, truncate(prompt, w - 1), w - 1, cp(2) | curses.A_BOLD)
            if not (self.help_open or self.sessions_open or self.palette_open):
                col = 2 + (cur - start)
                try:
                    stdscr.move(h - 3, max(0, min(col, w - 2)))
                except curses.error:
                    pass
            kb = self.keybinds
            foot = ("Enter pošalji · %s paleta · %s pomoć · %s model · %s nova"
                    " · %s stats · %s approvals · %s sesije · %s tema · PgUp/PgDn"
                    % (kb.get("palette", "^P"), kb.get("help", "?"), kb.get("model", "F2"),
                       kb.get("new", "F3"), kb.get("stats", "F4"),
                       kb.get("approvals", "F5"), kb.get("sessions", "F6"),
                       kb.get("theme", "^T")))
            stdscr.addnstr(h - 2, 0, truncate(foot, w - 1), w - 1, cp(3) | curses.A_DIM)
            stat = truncate(render_statusline(self.status_state(), "concise"), w - 1)
            attr = cp(4) if self.busy else cp(3)
            stdscr.addnstr(h - 1, 0, stat, w - 1, attr | curses.A_REVERSE)
            if self.help_open:
                self._draw_overlay(stdscr, "Pomoc / tipke", list(HELP_LINES), -1)
            elif self.sessions_open:
                rows = []
                for it in self.sessions:
                    it = it or {}
                    rows.append("%-30s %s" % (
                        truncate(it.get("sid"), 30),
                        truncate(it.get("title") or it.get("last") or "", 30)))
                if not rows:
                    rows = ["(nema sesija)"]
                self._draw_overlay(stdscr, "Sesije (F6)", rows, self.sessions_idx)
            elif self.palette_open:
                items = self.palette_items()
                rows = ["%-26s %s" % (c[1], c[2]) for c in items] or ["(nema komande)"]
                self._draw_overlay(stdscr, "Komandna paleta", rows, self.palette_idx)
            stdscr.refresh()
        except curses.error:
            pass

    def _dispatch_key(self, action):
        """Execute action from keybind map; return True if handled."""
        if action == "palette":
            self.open_palette()
        elif action == "sessions":
            self.open_sessions()
        elif action == "new":
            self.new_session()
        elif action == "model":
            self.cycle_model()
        elif action == "stats":
            self.run_command("stats")
        elif action == "approvals":
            self.run_command("approvals")
        elif action == "stop":
            self.handle_slash("/stop")
        elif action == "theme":
            self.toggle_theme()
        elif action == "clear":
            self.lines = []
            self.stream_text = ""
            self.scroll = 0
        elif action == "help":
            self.help_open = True
        else:
            return False
        return True

    def run(self, stdscr):
        import curses
        _install_sigwinch()
        curses.curs_set(1)
        stdscr.keypad(True)
        stdscr.timeout(200)
        self.stdscr = stdscr
        self.init_colors(stdscr)
        try:
            if sys.stdout.isatty():
                sys.stdout.write("\x1b[?1004h")
                sys.stdout.flush()
        except Exception:
            pass
        _h = health(self.token, self.base)
        self.status = _fmt_status(_h)
        try:
            self.models = list_models(self.token, self.base)
        except Exception:
            self.models = []
        if isinstance(_h, dict) and _h.get("ok"):
            try:
                _pmr = get_permission_mode(self.sid, token=self.token, base=self.base)
                if isinstance(_pmr, dict) and _pmr.get("ok") and _pmr.get("mode"):
                    self.permission_mode = _pmr["mode"]
            except Exception:
                pass
        while True:
            if not self.running:
                break
            if _resize_flag.is_set():
                _resize_flag.clear()
                try:
                    h, w = stdscr.getmaxyx()
                    curses.resizeterm(h, w)
                    stdscr.clear()
                except curses.error:
                    pass
            self.draw(stdscr)
            try:
                while True:
                    kind, val = self.q.get_nowait()
                    if kind == "chunk":
                        self.stream_text += str(val or "")
                    elif kind == "done":
                        if self.stream_text:
                            self.add(self.stream_text)
                        self.stream_text = ""
                        self.busy = False
                        self._persist_sid()
                        self.update_statusline()
                        self._maybe_beep(stdscr)
                    elif kind == "reply":
                        if self.stream_text:
                            self.add(self.stream_text)
                            self.stream_text = ""
                        self.add(val)
                        self.busy = False
                        self._persist_sid()
                        self.update_statusline()
                        self._maybe_beep(stdscr)
            except queue.Empty:
                pass
            try:
                ch = stdscr.get_wch()
            except Exception:
                continue
            if ch == getattr(curses, "KEY_RESIZE", -1):
                continue
            if isinstance(ch, str) and ch in ("\x03",):
                break
            if isinstance(ch, str) and ch == "\x1b[I":
                self.focused = True
                continue
            if isinstance(ch, str) and ch == "\x1b[O":
                self.focused = False
                continue
            if self.help_open:
                if isinstance(ch, str) and ch in ("?", "q", "\x1b"):
                    self.help_open = False
                continue
            if self.sessions_open:
                if isinstance(ch, str) and ch in ("\x1b", "q"):
                    self.close_sessions()
                elif ch == curses.KEY_UP:
                    self.move_sessions(-1)
                elif ch == curses.KEY_DOWN:
                    self.move_sessions(1)
                elif ch in (curses.KEY_ENTER, "\n", "\r"):
                    self.select_session()
                continue
            if self.palette_open:
                _pb = keybind_value(self.keybinds.get("palette", "^P"), curses)
                if isinstance(ch, str) and ch == _pb:
                    self.close_palette()
                elif ch == curses.KEY_UP:
                    self.move_palette(-1)
                elif ch == curses.KEY_DOWN:
                    self.move_palette(1)
                elif ch in (curses.KEY_ENTER, "\n", "\r"):
                    self.exec_palette()
                elif isinstance(ch, str) and ch in ("\x1b",):
                    self.close_palette()
                elif ch in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                    self.palette_filter = self.palette_filter[:-1]
                    self.palette_idx = 0
                elif isinstance(ch, str) and ch.isprintable():
                    self.palette_filter += ch
                    self.palette_idx = 0
                continue
            _action = keybind_action(ch, self.keybinds, curses)
            _typing = isinstance(ch, str) and ch.isprintable() and self.input
            if _action and not _typing and self._dispatch_key(_action):
                continue
            if ch in (curses.KEY_ENTER, "\n", "\r"):
                text = self.input.strip()
                self.input = ""
                self.cursor = 0
                self.hist_draft = ""
                if text:
                    self.add("> " + text)
                    self.history = append_history(self.history, text, HISTORY_MAX)
                    _save_history(text)
                    self.hist_idx = len(self.history)
                    _cmd = _parse_approval_command(text)
                    if self.handle_slash(text):
                        pass
                    elif _cmd is not None:
                        self.add(self._approval_command(_cmd[0], _cmd[1]))
                    elif not self.busy:
                        self.busy = True
                        self.turn_start = time.time()
                        threading.Thread(target=self.worker, args=(text,), daemon=True).start()
                else:
                    self.hist_idx = len(self.history)
                continue
            if ch == curses.KEY_UP:
                if self.hist_idx >= len(self.history):
                    self.hist_draft = self.input
                self.hist_idx, self.input = history_nav(
                    self.history, self.hist_idx, self.hist_draft, "up")
                self.cursor = len(self.input)
                continue
            if ch == curses.KEY_DOWN:
                draft = (self.input if self.hist_idx >= len(self.history)
                         else self.hist_draft)
                self.hist_idx, self.input = history_nav(
                    self.history, self.hist_idx, draft, "down")
                self.cursor = len(self.input)
                continue
            if ch in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                self.input, self.cursor = edit_key(
                    (self.input, self.cursor), "backspace")
                continue
            if ch == curses.KEY_DC:
                self.input, self.cursor = edit_key((self.input, self.cursor), "delete")
                continue
            if ch == curses.KEY_LEFT:
                self.input, self.cursor = edit_key((self.input, self.cursor), "left")
                continue
            if ch == curses.KEY_RIGHT:
                self.input, self.cursor = edit_key((self.input, self.cursor), "right")
                continue
            if ch == getattr(curses, "KEY_HOME", None):
                self.input, self.cursor = edit_key((self.input, self.cursor), "home")
                continue
            if ch == getattr(curses, "KEY_END", None):
                self.input, self.cursor = edit_key((self.input, self.cursor), "end")
                continue
            if ch == curses.KEY_PPAGE:
                self.scroll += 5
                continue
            if ch == curses.KEY_NPAGE:
                self.scroll = max(0, self.scroll - 5)
                continue
            if isinstance(ch, str) and ch.isprintable():
                self.input, self.cursor = edit_key((self.input, self.cursor), ch)
            if not self.running:
                break
        try:
            if sys.stdout.isatty():
                sys.stdout.write("\x1b[?1004l")
                sys.stdout.flush()
        except Exception:
            pass


def _pkg_version():
    try:
        from importlib.metadata import version as _pv
        _v = str(_pv("gama-harness") or "").strip()
        if _v:
            return _v
    except Exception:
        pass
    _here = os.path.dirname(os.path.abspath(__file__))
    for _p in (os.path.join(_here, "VERSION"),
               os.path.join(_here, "..", "share", "gama-harness", "VERSION")):
        try:
            _v = open(_p, encoding="utf-8").read().strip()
            if _v:
                return _v
        except Exception:
            pass
    return "unknown"


def main(argv=None):
    _ver = _pkg_version()
    ap = argparse.ArgumentParser(prog="gama_tui", description="GAMA harness TUI")
    ap.add_argument("--version", "-V", action="version", version="gama-tui %s" % _ver)
    ap.add_argument("--prompt", help="one-shot prompt (bez TUI)")
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--health", action="store_true")
    ap.add_argument("--list-approvals", action="store_true")
    ap.add_argument("--get-permission-mode", action="store_true",
                    help="print current permission mode for --sid (no curses)")
    ap.add_argument("--set-permission-mode", metavar="MODE", default=None,
                    help="set permission mode for --sid (no curses)")
    ap.add_argument("--sid", default="local",
                    help="session id for permission flags (default: local)")
    ap.add_argument("--model", default="")
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--token", default="")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    tok = _token(a.token)
    if a.health:
        print(_fmt_status(health(tok, a.base)))
        return 0
    if a.get_permission_mode:
        _r = get_permission_mode(a.sid, token=tok, base=a.base)
        if not _r.get("ok"):
            print("greska permission mode: %s" % (_r.get("err") or _r.get("status")),
                  file=sys.stderr)
            return 1
        print("mode: %s" % _r.get("mode"))
        if _r.get("modes"):
            print("modes: %s" % ", ".join(_r["modes"]))
        return 0
    if a.set_permission_mode is not None:
        if not validate_permission_mode(a.set_permission_mode):
            print("greska permission mode: invalid mode: %s (dozvoljeno: %s)" % (
                a.set_permission_mode, ", ".join(PERMISSION_MODES)), file=sys.stderr)
            return 1
        _r = set_permission_mode(a.sid, a.set_permission_mode, token=tok, base=a.base)
        if not _r.get("ok"):
            print("greska permission mode: %s" % (_r.get("err") or _r.get("status")),
                  file=sys.stderr)
            return 1
        print("mode: %s" % _r.get("mode"))
        return 0
    if a.list_approvals:
        _lr = list_approvals(tok, a.base)
        if not _lr.get("ok"):
            print("greska lista approvals: %s" % (_lr.get("err") or _lr.get("status")))
            return 1
        _items = _lr.get("items") or []
        if not _items:
            print("(nema pending approvals)")
            return 0
        for _it in _items[:10]:
            print("%s\t%s\t%s" % (_it.get("id"), _it.get("tool"), _it.get("rule") or ""))
        return 0
    if a.list_models:
        ms, _merr = list_models_status(tok, a.base)
        if _merr:
            print("greska lista modela: %s" % _merr, file=sys.stderr)
            return 1
        print("\n".join(ms) if ms else "(nema modela)")
        return 0
    if a.prompt:
        return run_prompt(a.prompt, model=a.model or None, token=tok, base=a.base)
    try:
        import curses
    except Exception:
        print("curses nije dostupan", file=sys.stderr)
        return 2
    app = App(tok, a.base, a.model or None)
    try:
        curses.wrapper(app.run)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
