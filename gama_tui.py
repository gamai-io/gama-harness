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
import codecs
import json
import mimetypes
import os
import queue
import re
import select
import shlex
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

_ORIG_URLOPEN = urllib.request.urlopen
urlopen = _ORIG_URLOPEN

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
    "tools", "reasoning", "diff", "diag",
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
    "tools": "^O",
    "reasoning": "^R",
    "diff": "d",
    "diag": "F8",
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
    ("tools", "Alati: detalji (args/result)", "Ctrl+O"),
    ("reasoning", "Razmisljanje: prikazi/sakrij", "Ctrl+R"),
    ("diff", "Diff pregled", "d"),
    ("diag", "Dijagnostika / testovi", "F8"),
    ("jobs", "Poslovi / procesi (/jobs)", "/jobs"),
    ("plan", "Plan mod (/plan on|off)", "/plan"),
    ("build", "Build mod (/build)", "/build"),
    ("plan_show", "Prikazi plan (/plan_show)", "/plan_show"),
    ("plan_build", "Odobri i build plan (/plan_build)", "/plan_build"),
    ("plan_reject", "Odbij plan (/plan_reject)", "/plan_reject"),
    ("search_sessions", "Pretrazi sesije (/search q)", "/search"),
    ("fork_session", "Fork sesije (/fork)", "/fork"),
    ("export_session", "Export sesije (/export)", "/export"),
    ("attach", "Prilog: upload (/attach <path>)", "/attach"),
    ("attachments", "Prilozi (lista)", "/prilozi"),
    ("lang", "Jezik bs|en (/lang)", "/lang"),
    ("worktree", "Worktree (status/diff/test/merge)", "/worktree"),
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
    "/tools": "tools",
    "/reasoning": "reasoning",
    "/diff": "diff",
    "/diag": "diag",
    "/jobs": "jobs",
    "/tasks": "jobs",
    "/aktivnost": "jobs",
    "/poslovi": "jobs",
    "/activity": "jobs",
    "/approvals": "approvals",
    "/pending": "approvals",
    "/approve": "approve",
    "/deny": "deny",
    "/approve_edit": "approve_edit",
    "/deny_edit": "deny_edit",
    "/pending_edit": "pending_edit",
    "/preview_edit": "pending_edit",
    "/edit_show": "pending_edit",
    "/plan": "plan",
    "/build": "build",
    "/plan_show": "plan_show",
    "/plan_build": "plan_build",
    "/plan_reject": "plan_reject",
    "/search": "search",
    "/fork": "fork",
    "/export": "export",
    "/rename": "rename",
    "/import": "import",
    "/term": "term",
    "/term/open": "term_open",
    "/term/input": "term_input",
    "/term/close": "term_close",
    "/attach": "attach",
    "/prilog": "attach",
    "/detach": "detach",
    "/odvoji": "detach",
    "/attachments": "attachments",
    "/prilozi": "attachments",
    "/lang": "lang",
    "/jezik": "lang",
    "/worktree": "worktree",
    "/wt": "worktree",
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
    "F8       dijagnostika / testovi",
    "Ctrl+O   alati: detalji (args/result)",
    "Ctrl+R   razmisljanje: prikazi/sakrij",
    "d        diff pregled",
    "Ctrl+T   tema (ciklus kroz 14 paleta)",
    "Ctrl+L   ocisti log",
    "Input:   strelice lijevo/desno, Home/End, Delete/Backspace",
    "         strelice gore/dolje = historija unosa",
    "Slash:   /clear /model X /status /stop /undo /help /sesije",
    "         /theme <ime> /keybinds /notify on|off",
    "         /tools /reasoning /diff /diag /jobs (/poslovi /activity)",
    "         /permissions [mode] (ili /perm) - dozvole",
    "         /approvals (/pending) /approve_edit ID [session|project] /deny_edit ID",
    "         /pending_edit ID  /approve ID  /deny ID",
    "         /plan [on|off] /build /plan_show [id] /plan_build [id] /plan_reject [id]",
    "         /search Q /fork [sid] [at] /export [md|json|html] [path] /rename IME",
    "         /import FILE /term open|input|close",
    "         /worktree [status|diff|test [cmd]|merge [cleanup]|reject]",
    "Shell:   !cmd (lokalni shell), !! (ponovi zadnju)",
    "Modes:   default plan ask acceptEdits yolo",
    "Teme:    dark light default midnight nord dracula solarized",
    "         gruvbox monokai tokyo catppuccin paper matrix contrast",
    "PgUp/PgDn skrol",
    "Diff:    n/p fajl · j/k/PgDn/PgUp skrol · g/G home/end",
    "Jobs:    /jobs · j/k izbor · l detalj · c cancel · w wait · r refresh · Esc nazad",
    "Ctrl+C   izlaz",
    "Esc      zatvori overlay / stop",
)

# ---- i18n (bs default; en translations) ----
UI_LANGS = ("bs", "en")

_LANG_ALIASES = {
    "bs": "bs", "bs-latn": "bs", "bosnian": "bs", "bosanski": "bs",
    "en": "en", "eng": "en", "english": "en", "engleski": "en",
    "en-us": "en", "en-gb": "en",
}

I18N = {
    "palette.new_session": {"bs": "Nova sesija", "en": "New session"},
    "palette.sessions": {"bs": "Sesije (lista/resume)", "en": "Sessions (list/resume)"},
    "palette.model_next": {"bs": "Model - sljedeci", "en": "Model - next"},
    "palette.model": {"bs": "Model (/model ime)", "en": "Model (/model name)"},
    "palette.stats": {"bs": "Statistika", "en": "Stats"},
    "palette.status": {"bs": "Status (health+stats)", "en": "Status (health+stats)"},
    "palette.approvals": {"bs": "Odobrenja", "en": "Approvals"},
    "palette.permissions": {"bs": "Dozvole (prikazi mode)", "en": "Permissions (show mode)"},
    "palette.permissions_next": {"bs": "Dozvole - sljedeci mode", "en": "Permissions - next mode"},
    "palette.stop": {"bs": "Zaustavi odgovor", "en": "Stop response"},
    "palette.undo": {"bs": "Undo zadnje promjene", "en": "Undo last change"},
    "palette.theme": {"bs": "Tema (ciklus)", "en": "Theme (cycle)"},
    "palette.keybinds": {"bs": "Tipke (/keybinds)", "en": "Keybindings (/keybinds)"},
    "palette.notify": {"bs": "Zvono on/off (/notify)", "en": "Bell on/off (/notify)"},
    "palette.clear": {"bs": "Ocisti log", "en": "Clear log"},
    "palette.help": {"bs": "Pomoc za tipke", "en": "Key help"},
    "palette.quit": {"bs": "Izlaz", "en": "Quit"},
    "palette.tools": {"bs": "Alati: detalji (args/result)", "en": "Tools: details (args/result)"},
    "palette.reasoning": {"bs": "Razmisljanje: prikazi/sakrij", "en": "Reasoning: show/hide"},
    "palette.diff": {"bs": "Diff pregled", "en": "Diff view"},
    "palette.diag": {"bs": "Dijagnostika / testovi", "en": "Diagnostics / tests"},
    "palette.jobs": {"bs": "Poslovi / procesi (/jobs)", "en": "Jobs / processes (/jobs)"},
    "palette.plan": {"bs": "Plan mod (/plan on|off)", "en": "Plan mode (/plan on|off)"},
    "palette.build": {"bs": "Build mod (/build)", "en": "Build mode (/build)"},
    "palette.plan_show": {"bs": "Prikazi plan (/plan_show)", "en": "Show plan (/plan_show)"},
    "palette.plan_build": {"bs": "Odobri i build plan (/plan_build)", "en": "Approve and build plan (/plan_build)"},
    "palette.plan_reject": {"bs": "Odbij plan (/plan_reject)", "en": "Reject plan (/plan_reject)"},
    "palette.search_sessions": {"bs": "Pretrazi sesije (/search q)", "en": "Search sessions (/search q)"},
    "palette.fork_session": {"bs": "Fork sesije (/fork)", "en": "Fork session (/fork)"},
    "palette.export_session": {"bs": "Export sesije (/export)", "en": "Export session (/export)"},
    "palette.attach": {"bs": "Prilog: upload (/attach <path>)", "en": "Attachment: upload (/attach <path>)"},
    "palette.attachments": {"bs": "Prilozi (lista)", "en": "Attachments (list)"},
    "palette.lang": {"bs": "Jezik bs|en (/lang)", "en": "Language bs|en (/lang)"},
    "palette.worktree": {"bs": "Worktree (status/diff/test/merge)",
                         "en": "Worktree (status/diff/test/merge)"},
    "attach_usage": {"bs": "[attach] koristi: /attach <path>",
                     "en": "[attach] usage: /attach <path>"},
    "attach_ok": {"bs": "[attach] {filename} ({size} B, {mime})",
                  "en": "[attach] {filename} ({size} B, {mime})"},
    "attach_err": {"bs": "[attach] greska: {err}",
                   "en": "[attach] error: {err}"},
    "detach_none": {"bs": "[detach] nema priloga",
                    "en": "[detach] no attachments"},
    "detach_all": {"bs": "[detach] svi prilozi uklonjeni ({n})",
                   "en": "[detach] all attachments removed ({n})"},
    "detach_removed": {"bs": "[detach] {name}", "en": "[detach] {name}"},
    "detach_missing": {"bs": "[detach] nema: {name}",
                       "en": "[detach] not found: {name}"},
    "attachments_none": {"bs": "[attachments] nema priloga",
                         "en": "[attachments] no attachments"},
    "attachments_header": {"bs": "[attachments] {n}:",
                           "en": "[attachments] {n}:"},
    "lang_current": {"bs": "[lang] {code}", "en": "[lang] {code}"},
    "lang_set": {"bs": "[lang] {code}", "en": "[lang] {code}"},
    "lang_invalid": {"bs": "[lang] nepoznat '{val}' (bs|en)",
                     "en": "[lang] unknown '{val}' (bs|en)"},
}

HELP_LINES_EN = (
    "Ctrl+P   command palette (arrows + Enter)",
    "?        this help",
    "F2       model   F3 new session",
    "F4       stats   F5 approvals",
    "F6       sessions (list/resume)",
    "F8       diagnostics / tests",
    "Ctrl+O   tools: details (args/result)",
    "Ctrl+R   reasoning: show/hide",
    "d        diff view",
    "Ctrl+T   theme (cycle through 14 palettes)",
    "Ctrl+L   clear log",
    "Input:   left/right arrows, Home/End, Delete/Backspace",
    "         up/down arrows = input history",
    "Slash:   /clear /model X /status /stop /undo /help /sessions",
    "         /theme <name> /keybinds /notify on|off",
    "         /tools /reasoning /diff /diag /jobs (/poslovi /activity)",
    "         /permissions [mode] (or /perm) - permissions",
    "         /approvals (/pending) /approve_edit ID [session|project] /deny_edit ID",
    "         /pending_edit ID  /approve ID  /deny ID",
    "         /plan [on|off] /build /plan_show [id] /plan_build [id] /plan_reject [id]",
    "         /search Q /fork [sid] [at] /export [md|json|html] [path] /rename NAME",
    "         /import FILE /term open|input|close",
    "         /attach FILE (/prilog) /detach [name|all] /attachments /lang [bs|en]",
    "         /worktree [status|diff|test [cmd]|merge [cleanup]|reject]",
    "Shell:   !cmd (local shell), !! (repeat last)",
    "Modes:   default plan ask acceptEdits yolo",
    "Themes:  dark light default midnight nord dracula solarized",
    "         gruvbox monokai tokyo catppuccin paper matrix contrast",
    "PgUp/PgDn scroll",
    "Diff:    n/p file · j/k/PgDn/PgUp scroll · g/G home/end",
    "Jobs:    /jobs · j/k select · l detail · c cancel · w wait · r refresh · Esc back",
    "Ctrl+C   exit",
    "Esc      close overlay / stop",
)


def normalize_lang(v):
    """Language code/alias -> 'bs'|'en' or None."""
    s = str(v or "").strip().lower().replace("_", "-")
    if not s:
        return None
    return _LANG_ALIASES.get(s)


def tr(key, lang="bs", **kw):
    """Translate key to lang; fallback bs, then key; never raises."""
    entry = I18N.get(str(key))
    if not isinstance(entry, dict):
        return str(key)
    lg = normalize_lang(lang) or "bs"
    text = entry.get(lg) or entry.get("bs") or str(key)
    if kw:
        try:
            return str(text).format(**kw)
        except Exception:
            return str(text)
    return str(text)


def help_lines(lang="bs"):
    """Help overlay lines; bs returns HELP_LINES unchanged, en translated."""
    if normalize_lang(lang) == "en":
        return HELP_LINES_EN
    return HELP_LINES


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
            "notify": DEFAULT_NOTIFY, "lang": "bs"}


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
    am = normalize_agent_mode(raw.get("agent_mode"))
    if am:
        cfg["agent_mode"] = am
    lang = normalize_lang(raw.get("lang"))
    if lang:
        cfg["lang"] = lang
    return cfg


def save_config(cfg, path=None):
    """Write tui.json (atomically via tmp file); return True/False."""
    p = path or config_path()
    base = {"theme": normalize_theme((cfg or {}).get("theme")) or DEFAULT_THEME,
            "keybinds": _clean_keybinds((cfg or {}).get("keybinds")),
            "notify": bool((cfg or {}).get("notify", DEFAULT_NOTIFY)),
            "lang": normalize_lang((cfg or {}).get("lang")) or "bs"}
    am = normalize_agent_mode((cfg or {}).get("agent_mode"))
    if am:
        base["agent_mode"] = am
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
    am = normalize_agent_mode(st.get("agent_mode"))
    if am:
        parts.append("mode " + am.upper())
    pm = str(st.get("permission_mode") or "").strip()
    if pm:
        parts.append("perm " + pm)
    att = st.get("attachments")
    if att:
        if isinstance(att, (list, tuple, set, dict)):
            n_att = len(att)
        elif isinstance(att, (int, float)):
            n_att = int(att)
        else:
            n_att = 1
        if n_att > 0:
            parts.append("att %d" % n_att)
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
    am = normalize_agent_mode(st.get("agent_mode"))
    if am and ("mode " + am.upper()) not in out:
        out = out + " | mode " + am.upper()
    pm = str(st.get("permission_mode") or "").strip()
    if pm and ("perm " + pm) not in out:
        out = out + " | perm " + pm
    return out


def should_beep(notify, focused):
    """Beep only when notify is enabled and terminal is not focused."""
    return bool(notify) and not bool(focused)


def palette_commands(query="", lang="bs"):
    """Filtered palette commands (id,label,key); empty query = all."""
    lg = normalize_lang(lang) or "bs"
    items = list(PALETTE_COMMANDS)
    if lg == "en":
        translated = []
        for cid, label, key in items:
            entry = I18N.get("palette." + cid)
            lbl = entry.get("en") if isinstance(entry, dict) and entry.get("en") else label
            translated.append((cid, lbl, key))
        items = translated
    q = str(query or "").strip().lower()
    if not q:
        return items
    return [c for c in items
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


# ---- agent mode (plan/build), pending edit / plan / session / shell helpers ----
def normalize_agent_mode(mode):
    """Canonical agent mode ('plan'|'build') or None if empty/unknown."""
    raw = str(mode if mode is not None else "").strip().lower()
    if not raw:
        return None
    if raw in ("plan", "on", "1", "true", "yes", "da", "readonly", "read-only"):
        return "plan"
    if raw in ("build", "act", "off", "0", "false", "no", "ne", "edit"):
        return "build"
    return None


def parse_agent_mode_arg(arg, current="build"):
    """Parse '/plan [on|off]' arg -> 'plan'|'build'|None (invalid). No arg toggles."""
    a = str(arg if arg is not None else "").strip().lower()
    if not a:
        cur = normalize_agent_mode(current) or "build"
        return "build" if cur == "plan" else "plan"
    return normalize_agent_mode(a)


def _normalized_http_data(r, default_err="greska"):
    """Flatten an _http response {ok,status,data} -> {ok,status,err?,...data}."""
    if not isinstance(r, dict):
        return {"ok": False, "status": 0, "err": "invalid response"}
    if not r.get("ok"):
        st = r.get("status")
        err = r.get("err")
        if not err:
            err = ("HTTP %s" % st) if st else default_err
        return {"ok": False, "status": st, "err": str(err)[:400]}
    d = r.get("data")
    d = dict(d) if isinstance(d, dict) else {}
    out = dict(d)
    out["ok"] = bool(d.get("ok", True)) if d.get("ok") is not False else False
    if "status" in r:
        out["status"] = r.get("status")
    if not out["ok"] and not out.get("err"):
        out["err"] = default_err
    return out


def list_pending_edits(sid="", token="", base=DEFAULT_BASE, timeout=15):
    """GET /pending_edits?sid=... -> {ok, items, count, status?, err?}."""
    q = urllib.parse.urlencode({"sid": str(sid or "")})
    r = _http("GET", "/pending_edits?" + q, token=token, base=base, timeout=timeout)
    d = r.get("data") if isinstance(r, dict) and isinstance(r.get("data"), dict) else {}
    items = d.get("items")
    if not isinstance(items, list):
        items = []
    out = {"ok": bool(r.get("ok")) if isinstance(r, dict) else False,
           "items": items, "count": len(items)}
    if isinstance(r, dict):
        out["status"] = r.get("status")
        if d.get("ok") is False:
            out["ok"] = False
        if not out["ok"]:
            out["err"] = r.get("err") or d.get("err")
    return out


def pending_edit_detail(eid, token="", base=DEFAULT_BASE, timeout=15):
    """POST /pending_edit {id} -> full diff/cmd detail."""
    eid_s = str(eid or "").strip()
    if not eid_s:
        return {"ok": False, "status": 0, "err": "missing id"}
    r = _http("POST", "/pending_edit", {"id": eid_s},
              token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


def decide_pending_edit(eid, action="allow", sid="", token="", base=DEFAULT_BASE,
                        timeout=20):
    """POST /approve_edit; action: allow|deny|session|project|always.

    allow=True with scope "session"/"project" when action requests it.
    CAS 409 conflicts are normalized to {ok:False, conflict:True, code:409, err}.
    Command results keep rc/out fields from the server.
    """
    eid_s = str(eid or "").strip()
    if not eid_s:
        return {"ok": False, "status": 0, "err": "missing id"}
    act = str(action or "").strip().lower()
    scope = ""
    if act in ("allow", "once", "allow_once", "true", "approve"):
        allow = True
    elif act == "session":
        allow = True
        scope = "session"
    elif act in ("project", "always", "allow_project"):
        allow = True
        scope = "project"
    elif act in ("deny", "reject", "false"):
        allow = False
    else:
        return {"ok": False, "status": 0, "err": "nepoznata akcija: %s" % act}
    body = {"id": eid_s, "sid": str(sid or "").strip(), "allow": allow}
    if scope:
        body["scope"] = scope
    r = _http("POST", "/approve_edit", body, token=token, base=base, timeout=timeout)
    out = _normalized_http_data(r)
    code = out.get("code")
    if out.get("status") == 409 or code in (409, "409") or out.get("conflict"):
        out["ok"] = False
        out["conflict"] = True
        out["code"] = 409
        if not out.get("err"):
            out["err"] = "file changed after proposal (CAS)"
    return out


# backwards-friendly aliases
get_pending_edit = pending_edit_detail
approve_pending_edit = decide_pending_edit


def parse_approve_edit_command(text):
    """Parse '/approve_edit ID [session|project]' / '/deny_edit ID'.

    Returns ('allow', id, scope) | ('deny', id, '') or None.
    Unknown scope is returned as ('invalid_scope', id, scope).
    """
    s = str(text or "").strip()
    parts = s.split()
    if len(parts) < 2:
        return None
    head = parts[0].lower()
    if head not in ("/approve_edit", "/deny_edit"):
        return None
    eid = parts[1].strip()
    if not eid:
        return None
    if head == "/deny_edit":
        return ("deny", eid, "")
    scope_raw = parts[2].strip().lower() if len(parts) > 2 else ""
    if not scope_raw or scope_raw in ("once", "allow", "once_only"):
        return ("allow", eid, "")
    if scope_raw == "session":
        return ("allow", eid, "session")
    if scope_raw in ("project", "always", "allow_project"):
        return ("allow", eid, "project")
    return ("invalid_scope", eid, scope_raw)


def format_pending_edits(items, limit=20):
    """Render pending edits list for /approvals."""
    its = [it for it in (items or []) if isinstance(it, dict)]
    if not its:
        return "[approvals] nema pending izmjena"
    out = ["[approvals] pending edits (%d):" % len(its)]
    for it in its[:limit]:
        kind = str(it.get("kind") or "edit")
        target = str(it.get("path") or it.get("cmd") or it.get("label") or "")
        if kind == "cmd":
            target = "cmd: " + target
        out.append("  %s | %s | %s" % (it.get("id"), kind, truncate(_scrub_secrets(target), 120)))
    out.append("  akcije: /pending_edit ID | /approve_edit ID [session|project] | /deny_edit ID")
    return "\n".join(out)


def pending_edit_preview_lines(data):
    """Format POST /pending_edit result -> list of lines (diff or cmd)."""
    if not isinstance(data, dict) or not data.get("ok"):
        err = data.get("err") if isinstance(data, dict) else "invalid response"
        return ["[pending_edit] greska (%s)" % _scrub_secrets(err or "greska")]
    out = ["[pending_edit] %s | kind=%s | %s" % (
        data.get("id") or "", data.get("kind") or "edit",
        _scrub_secrets(data.get("path") or data.get("cmd") or ""))]
    if str(data.get("kind") or "") == "cmd" and data.get("cmd"):
        out.append("  cmd: " + _scrub_secrets(data.get("cmd")))
    diff = str(data.get("diff") or "")
    if diff:
        out.extend(_scrub_secrets(ln) for ln in diff.splitlines())
    return out[-400:]


def plan_card_lines(plan_id="", plan_path="", plan_text=""):
    """Plan card lines shown on turn_done / /plan_show."""
    out = []
    pid = str(plan_id or "").strip()
    ppath = str(plan_path or "").strip()
    out.append("[plan] plan=%s path=%s" % (pid or "-", ppath or "-"))
    if plan_text:
        for ln in str(plan_text).splitlines():
            out.append("  " + _scrub_secrets(ln))
    out.append("  /plan_show [id] | /plan_build [id] (prebaci u BUILD) | /plan_reject [id]")
    return out


def get_plan(plan_id, token="", base=DEFAULT_BASE, timeout=15):
    """GET /plan/<id> -> {ok, plan_id, path, plan, status?, err?}."""
    pid = str(plan_id or "").strip()
    if not pid:
        return {"ok": False, "status": 0, "err": "missing plan id"}
    r = _http("GET", "/plan/" + urllib.parse.quote(pid, safe=""),
              token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


def plan_action(action, plan_id, sid, token="", base=DEFAULT_BASE, timeout=20):
    """POST /plan/<id>/build|reject {sid} -> normalized result."""
    act = str(action or "").strip().lower()
    if act not in ("build", "reject", "discard"):
        return {"ok": False, "status": 0, "err": "nepoznata plan akcija: %s" % act}
    pid = str(plan_id or "").strip()
    if not pid:
        return {"ok": False, "status": 0, "err": "missing plan id"}
    path = "/plan/%s/%s" % (urllib.parse.quote(pid, safe=""), act)
    r = _http("POST", path, {"sid": str(sid or "").strip()},
              token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


def plan_show(plan_id, token="", base=DEFAULT_BASE, timeout=15):
    return get_plan(plan_id, token=token, base=base, timeout=timeout)


def plan_build(plan_id, sid, token="", base=DEFAULT_BASE, timeout=20):
    return plan_action("build", plan_id, sid, token=token, base=base, timeout=timeout)


def plan_reject(plan_id, sid, token="", base=DEFAULT_BASE, timeout=20):
    return plan_action("reject", plan_id, sid, token=token, base=base, timeout=timeout)


def search_sessions(q, token="", base=DEFAULT_BASE, timeout=15):
    """GET /sessions/search?q=... -> {ok, items, sessions, count, status?, err?}."""
    qs = str(q or "").strip()
    if not qs:
        return {"ok": False, "items": [], "sessions": [], "count": 0,
                "status": 0, "err": "upit je obavezan"}
    path = "/sessions/search?" + urllib.parse.urlencode({"q": qs})
    r = _http("GET", path, token=token, base=base, timeout=timeout)
    d = r.get("data") if isinstance(r, dict) and isinstance(r.get("data"), dict) else {}
    rows = d.get("sessions")
    if not isinstance(rows, list):
        rows = d.get("items") if isinstance(d.get("items"), list) else []
    out = {"ok": bool(r.get("ok")) if isinstance(r, dict) else False,
           "items": rows, "sessions": rows,
           "count": len(rows), "q": d.get("q", qs)}
    if isinstance(r, dict):
        out["status"] = r.get("status")
        if not out["ok"]:
            out["err"] = r.get("err") or d.get("err")
        elif d.get("ok") is False:
            out["ok"] = False
            out["err"] = d.get("err") or "greska"
    return out


def fork_session(sid, at_index=None, new_sid=None, token="", base=DEFAULT_BASE,
                 timeout=20):
    """POST /session/fork {sid, at_index?} -> normalized result with new sid."""
    sid_s = str(sid or "").strip()
    if not sid_s:
        return {"ok": False, "status": 0, "err": "sid je obavezan"}
    body = {"sid": sid_s}
    if at_index is not None and str(at_index).strip() != "":
        try:
            body["at_index"] = int(at_index)
        except Exception:
            body["at_index"] = at_index
    if new_sid:
        body["new_sid"] = str(new_sid)
    r = _http("POST", "/session/fork", body, token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


def export_session(sid, fmt="json", token="", base=DEFAULT_BASE, timeout=30):
    """GET /session/export?sid=&format= -> raw _http result (data has export)."""
    sid_s = str(sid or "").strip()
    if not sid_s:
        return {"ok": False, "status": 0, "err": "sid je obavezan"}
    f = str(fmt or "json").strip().lower()
    if f in ("markdown",):
        f = "md"
    if f in ("htm",):
        f = "html"
    if f not in ("json", "md", "html"):
        f = "json"
    q = urllib.parse.urlencode({"sid": sid_s, "format": f})
    r = _http("GET", "/session/export?" + q, token=token, base=base, timeout=timeout)
    return r


def export_format_content(data, fmt="json"):
    """Extract export text from /session/export data (format json|md|html)."""
    if not isinstance(data, dict):
        return ""
    f = str(fmt or "json").strip().lower()
    if f == "markdown":
        f = "md"
    if f == "htm":
        f = "html"
    if f == "md":
        v = data.get("markdown")
        if v is None:
            v = data.get("md")
        if v is None:
            v = data.get("content", data.get("text", ""))
        return str(v or "")
    if f == "html":
        v = data.get("html")
        if v is None:
            v = data.get("content", data.get("text", ""))
        return str(v or "")
    if isinstance(data.get("json"), str):
        return data.get("json")
    try:
        return json.dumps(data, ensure_ascii=False, indent=2)
    except Exception:
        return str(data)


def write_export_file(path, content):
    """Write export file atomically with mode 0600; return path or ''."""
    p = os.path.expanduser(str(path or "").strip())
    if not p:
        return ""
    try:
        d = os.path.dirname(os.path.abspath(p)) or "."
        os.makedirs(d, mode=0o700, exist_ok=True)
        try:
            os.chmod(d, 0o700)
        except Exception:
            pass
        tmp = "%s.tmp.%d.%d" % (p, os.getpid(), int(time.time() * 1000000))
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(str(content))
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
        return p
    except Exception:
        return ""


def rename_session(sid, name, token="", base=DEFAULT_BASE, timeout=15):
    """POST /session/rename {sid, name} -> normalized result."""
    sid_s = str(sid or "").strip()
    nm = " ".join(str(name or "").split())
    if not sid_s:
        return {"ok": False, "status": 0, "err": "sid je obavezan"}
    if not nm:
        return {"ok": False, "status": 0, "err": "ime je obavezno"}
    r = _http("POST", "/session/rename", {"sid": sid_s, "name": nm[:120]},
              token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


def import_session_file(file_path, sid="", token="", base=DEFAULT_BASE, timeout=30):
    """POST /session/import from local file (JSON export or transcript text)."""
    p = os.path.expanduser(str(file_path or "").strip())
    if not p:
        return {"ok": False, "status": 0, "err": "putanja je obavezna"}
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            raw = f.read(2_000_000)
    except Exception as e:
        return {"ok": False, "status": 0, "err": "ne mogu citati: %s" % str(e)[:160]}
    body = {"filename": os.path.basename(p)}
    if sid:
        body["sid"] = str(sid)
    obj = None
    try:
        obj = json.loads(raw)
    except Exception:
        obj = None
    msgs = None
    if isinstance(obj, dict):
        for k in ("session", "messages", "msgs"):
            if isinstance(obj.get(k), list) and obj.get(k):
                msgs = obj.get(k)
                break
    elif isinstance(obj, list) and obj:
        msgs = obj
    if isinstance(msgs, list):
        body["messages"] = msgs
        body["format"] = "json"
    else:
        body["transcript"] = raw
        body["format"] = "auto"
    r = _http("POST", "/session/import", body, token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


def term_open(sid="", cwd="", cols=120, rows=32, token="", base=DEFAULT_BASE,
              timeout=15):
    body = {"sid": str(sid or ""), "cwd": cwd or "", "cols": cols, "rows": rows}
    r = _http("POST", "/term/open", body, token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


def term_input(tid, data, token="", base=DEFAULT_BASE, timeout=15):
    r = _http("POST", "/term/input", {"tid": tid, "data": str(data or "")},
              token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


def term_close(tid, token="", base=DEFAULT_BASE, timeout=15):
    r = _http("POST", "/term/close", {"tid": tid},
              token=token, base=base, timeout=timeout)
    return _normalized_http_data(r)


# ---- !local shell ----
def is_shell_input(text):
    s = str(text if text is not None else "").lstrip()
    return s.startswith("!")




def _kill_proc_tree(proc):
    """Kill a spawned shell and its descendants (process group on POSIX)."""
    if proc is None:
        return
    try:
        if os.name != "nt":
            import signal as _sig
            try:
                os.killpg(os.getpgid(proc.pid), _sig.SIGTERM)
            except Exception:
                try:
                    proc.terminate()
                except Exception:
                    pass
            try:
                proc.wait(timeout=0.5)
                return
            except Exception:
                try:
                    os.killpg(os.getpgid(proc.pid), _sig.SIGKILL)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                return
        try:
            proc.kill()
        except Exception:
            pass
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass

def resolve_bang_command(text, last_cmd=""):
    """Resolve '!cmd' / '!!' -> (cmd, err). cmd == '' when err is set."""
    s = str(text if text is not None else "").lstrip()
    if not s.startswith("!"):
        return ("", "nije shell komanda")
    if s.startswith("!!"):
        rest = s[2:].strip()
        last = str(last_cmd or "").strip()
        if not last:
            return ("", "nema prethodne shell komande")
        return ((last + (" " + rest if rest else "")), "")
    cmd = s[1:].strip()
    if not cmd:
        return ("", "prazna shell komanda (npr. !pytest -q)")
    return (cmd, "")


def shell_timeout():
    """Local shell timeout seconds from GAMA_TUI_SHELL_TIMEOUT / GAMA_SHELL_TIMEOUT."""
    for k in ("GAMA_TUI_SHELL_TIMEOUT", "GAMA_SHELL_TIMEOUT"):
        v = os.environ.get(k)
        if v:
            try:
                t = float(v)
                if t > 0:
                    return t
            except Exception:
                pass
    return 120.0


def format_shell_result(rc, out="", error="", dur_s=None):
    """Format shell completion line (rc + duration + optional error)."""
    bits = ["[shell] rc=%s" % rc]
    if isinstance(dur_s, (int, float)):
        bits.append("%.2fs" % dur_s)
    if error:
        bits.append(str(error)[:300])
    _ = out
    return " ".join(bits)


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


def _stream_open(req, base, timeout):
    """Open streaming POST; honors monkeypatched urlopen in tests and keeps redirect guard."""
    fn = globals().get("urlopen")
    if fn is not None and fn is not _ORIG_URLOPEN:
        return fn(req, timeout=timeout)
    if urllib.request.urlopen is not _ORIG_URLOPEN:
        return urllib.request.urlopen(req, timeout=timeout)
    return _open_url(req, base, timeout)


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


def get_agents_status(token="", base=DEFAULT_BASE, timeout=15):
    """GET /agents/status."""
    return _http("GET", "/agents/status", token=token, base=base, timeout=timeout)


def get_bg_jobs(token="", base=DEFAULT_BASE, timeout=15):
    """GET /jobs (background jobs list)."""
    return _http("GET", "/jobs", token=token, base=base, timeout=timeout)


_GET_BG_JOBS_ORIG = get_bg_jobs


def get_job_detail(jid, token="", base=DEFAULT_BASE, timeout=15):
    """GET /jobs?id=<id>."""
    q = urllib.parse.quote(str(jid or ""), safe="")
    return _http("GET", "/jobs?id=" + q, token=token, base=base, timeout=timeout)


def cancel_job_http(jid, token="", base=DEFAULT_BASE, timeout=15):
    """POST /job/<id>/cancel."""
    q = urllib.parse.quote(str(jid or ""), safe="")
    return _http("POST", "/job/%s/cancel" % q, {}, token=token, base=base, timeout=timeout)


def cancel_subagent_http(jid, token="", base=DEFAULT_BASE, timeout=15):
    """POST /subagents/cancel {"id": jid}."""
    return _http("POST", "/subagents/cancel", {"id": str(jid or "")},
                 token=token, base=base, timeout=timeout)


def process_action_http(action, sid="", pid=None, tail=100, token="",
                        base=DEFAULT_BASE, timeout=60, wait_timeout=None):
    """POST /process {"action", "sid", "pid", "tail", "timeout"}."""
    act = str(action or "")
    body = {"action": act, "sid": str(sid or "")}
    if pid is not None and str(pid) != "":
        try:
            body["pid"] = int(pid)
        except (TypeError, ValueError):
            body["pid"] = str(pid)
    if act in ("log", "logs", "output", "tail") and tail is not None:
        try:
            body["tail"] = int(tail)
        except (TypeError, ValueError):
            pass
    if wait_timeout is not None:
        try:
            body["timeout"] = max(1, min(120, int(wait_timeout)))
        except (TypeError, ValueError):
            pass
    if act == "wait" and wait_timeout is not None:
        try:
            timeout = max(10, min(130, int(wait_timeout) + 5))
        except (TypeError, ValueError):
            pass
    return _http("POST", "/process", body, token=token, base=base, timeout=timeout)


_JOB_TERMINAL_STATES = frozenset((
    "done", "completed", "complete", "finished", "success", "succeeded", "ok",
    "failed", "error", "cancelled", "canceled", "killed", "timeout", "timed_out",
    "exited", "stopped",
))


def _job_state_of(resp):
    d = resp.get("data") if isinstance(resp, dict) else None
    if isinstance(d, dict):
        j = d.get("job") if isinstance(d.get("job"), dict) else d
        return str(j.get("state") or j.get("status") or "").lower()
    return ""


def job_wait_http(jid, timeout_s=30, token="", base=DEFAULT_BASE):
    """Poll GET /jobs?id= until terminal state or timeout; return last response."""
    try:
        limit = max(0.0, float(timeout_s))
    except (TypeError, ValueError):
        limit = 30.0
    t0 = time.time()
    r = get_job_detail(jid, token=token, base=base, timeout=15)
    while True:
        if not isinstance(r, dict) or not r.get("ok"):
            return r
        if _job_state_of(r) in _JOB_TERMINAL_STATES:
            return r
        if time.time() - t0 >= limit:
            if isinstance(r, dict):
                r = dict(r)
                r["timed_out"] = True
            return r
        time.sleep(min(1.0, max(0.05, limit - (time.time() - t0))))
        r = get_job_detail(jid, token=token, base=base, timeout=15)


def _as_list(v):
    if isinstance(v, dict):
        out = []
        for k, x in v.items():
            if isinstance(x, dict):
                x = dict(x)
                x.setdefault("id", k)
                out.append(x)
        return out
    return [x for x in v if isinstance(x, dict)] if isinstance(v, (list, tuple)) else []


def activity_items(status_data, jobs_data=None):
    """Normalize /agents/status + /jobs into deduped scrubbed activity rows.

    Includes agents/subagents/processes/jobs (kind agent|sub|proc|job).
    Keeps legacy keys state/preview/raw for compatibility with older callers.
    """
    rows = normalize_activity_rows(status_data if isinstance(status_data, dict) else {},
                                   jobs_data if jobs_data is not None else None)
    out = []
    try:
        for r in rows:
            if not isinstance(r, dict):
                continue
            d = dict(r)
            d["state"] = d.get("status") or d.get("state") or ""
            d["preview"] = d.get("preview") or d.get("summary") or ""
            d["raw"] = {
                "kind": d.get("kind"), "id": d.get("id"),
                "status": d.get("status"), "sid": d.get("sid"),
                "preview": d.get("preview"), "pid": d.get("pid"),
            }
            out.append(d)
        return out
    except Exception:
        return out


def activity_rows(items):
    rows = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        rows.append(_scrub_secrets("%-4s %-14s %-10s %s" % (
            it.get("kind") or "?", truncate(it.get("id"), 14),
            truncate(it.get("state"), 10), truncate(it.get("preview"), 80))))
    return rows


def activity_counts(items):
    c = {"job": 0, "sub": 0, "proc": 0, "agent": 0}
    for it in items or []:
        if isinstance(it, dict) and it.get("kind") in c:
            c[it["kind"]] += 1
    return c


def activity_title(items, idx=0):
    c = activity_counts(items)
    n = len(items or [])
    t = "Poslovi/procesi: jobs %d sub %d proc %d" % (c["job"], c["sub"], c["proc"])
    if n:
        i = min(max(_as_int(idx, 0), 0), n - 1)
        t += " [%d/%d %s]" % (i + 1, n, truncate(items[i].get("id"), 16))
    return _scrub_secrets(t + " (r/Enter/c/w/q)")


def job_detail_lines(resp, limit=200):
    d = resp.get("data") if isinstance(resp, dict) else None
    if isinstance(resp, dict) and not resp.get("ok", True):
        return [_scrub_secrets("[err] %s %s" % (resp.get("status", ""), resp.get("err", "")), 300)]
    if isinstance(d, dict) and isinstance(d.get("job"), dict):
        d = d["job"]
    if not isinstance(d, dict):
        return ["(nema detalja)"]
    lines = []
    for k, v in d.items():
        if isinstance(v, (dict, list)):
            try:
                v = json.dumps(v, ensure_ascii=False)
            except Exception:
                v = str(v)
        for ln in str(v if v is not None else "").splitlines() or [""]:
            lines.append(_scrub_secrets("%s: %s" % (k, ln), 300))
    if len(lines) > limit:
        lines = lines[:limit] + ["... (%d linija skraceno)" % (len(lines) - limit)]
    return lines or ["(prazno)"]


def process_output_lines(resp, limit=200):
    if isinstance(resp, dict) and not resp.get("ok", True):
        return [_scrub_secrets("[err] %s %s" % (resp.get("status", ""), resp.get("err", "")), 300)]
    d = resp.get("data") if isinstance(resp, dict) else resp
    text = ""
    if isinstance(d, dict):
        for k in ("output", "log", "logs", "text", "stdout", "tail"):
            v = d.get(k)
            if v:
                text = "\n".join(str(x) for x in v) if isinstance(v, list) else str(v)
                break
        else:
            try:
                text = json.dumps(d, ensure_ascii=False)
            except Exception:
                text = str(d)
    elif d is not None:
        text = str(d)
    lines = [_scrub_secrets(ln, 300) for ln in text.splitlines()]
    if len(lines) > limit:
        lines = ["... (%d linija skraceno)" % (len(lines) - limit)] + lines[-limit:]
    return lines or ["(nema outputa)"]


def worktree_action(sid, action="status", token="", base=DEFAULT_BASE, **extra):
    """POST /session/worktree; return normalized {ok, status, data/err}."""
    body = {"sid": str(sid or ""), "action": str(action or "status")}
    for k, v in extra.items():
        if v is not None:
            body[k] = v
    r = _http("POST", "/session/worktree", body, token=token, base=base, timeout=60)
    if not isinstance(r, dict):
        return {"ok": False, "status": 0, "err": "invalid response"}
    if r.get("ok") and not isinstance(r.get("data"), dict):
        r = dict(r)
        r["data"] = {}
    return r


# ---- Batch 189: HTTP helpers for background jobs / agents / processes ----

def list_bg_jobs(token="", base=DEFAULT_BASE):
    """GET /jobs -> {ok, jobs:[normalized rows], items, count, status, err}."""
    r = _http("GET", "/jobs", token=token, base=base, timeout=15)
    if not isinstance(r, dict):
        return {"ok": False, "jobs": [], "items": [], "count": 0,
                "status": 0, "err": "invalid response"}
    d = r.get("data") if isinstance(r.get("data"), dict) else {}
    raw = None
    for src in (d, r):
        if not isinstance(src, dict):
            continue
        for key in ("jobs", "items"):
            v = src.get(key)
            if isinstance(v, (list, tuple)):
                raw = v
                break
            if isinstance(v, dict):
                raw = list(v.values())
                break
        if raw is not None:
            break
    if raw is None and isinstance(d.get("data"), (list, tuple)):
        raw = d.get("data")
    jobs = []
    for it in (raw or []):
        try:
            row = normalize_job_row(it)
        except Exception:
            row = None
        if isinstance(row, dict):
            jobs.append(row)
    return {
        "ok": bool(r.get("ok")),
        "jobs": jobs,
        "items": jobs,
        "count": len(jobs),
        "status": r.get("status", 0),
        "err": r.get("err"),
    }


def get_bg_job(job_id, token="", base=DEFAULT_BASE):
    """GET /jobs?id=<quoted id> -> raw _http response."""
    jid = str(job_id or "").strip()
    if not jid:
        return {"ok": False, "status": 0, "err": "job id required"}
    path = "/jobs?id=" + urllib.parse.quote(jid, safe="")
    return _http("GET", path, token=token, base=base, timeout=15)


def cancel_bg_job(job_id, token="", base=DEFAULT_BASE):
    """POST /job/<quoted id>/cancel with {} body -> raw _http response."""
    jid = str(job_id or "").strip()
    if not jid:
        return {"ok": False, "status": 0, "err": "job id required"}
    path = "/job/%s/cancel" % urllib.parse.quote(jid, safe="")
    return _http("POST", path, {}, token=token, base=base, timeout=20)


def process_action_api(action, pid=None, tail=100, timeout=30, token="",
                       base=DEFAULT_BASE, sid=""):
    """POST /process {action,pid,tail,timeout,sid} -> raw _http response."""
    body = {
        "action": str(action or ""),
        "pid": pid,
        "tail": tail,
        "timeout": timeout,
    }
    if sid:
        body["sid"] = str(sid)
    try:
        http_to = max(10, min(130, int(timeout) + 5))
    except Exception:
        http_to = 60
    return _http("POST", "/process", body, token=token, base=base, timeout=http_to)


def cancel_subagent_api(sub_id, token="", base=DEFAULT_BASE):
    """POST /subagents/cancel {"id": id} -> raw _http response."""
    sid = str(sub_id or "").strip()
    if not sid:
        return {"ok": False, "status": 0, "err": "subagent id required"}
    return _http("POST", "/subagents/cancel", {"id": sid}, token=token,
                 base=base, timeout=15)


def get_subagents_status(token="", base=DEFAULT_BASE):
    """GET /subagents/status -> {ok, items, active, background, running, status, err}."""
    r = _http("GET", "/subagents/status", token=token, base=base, timeout=15)
    if not isinstance(r, dict):
        return {"ok": False, "items": [], "active": [], "background": [],
                "running": None, "status": 0, "err": "invalid response"}
    d = r.get("data") if isinstance(r.get("data"), dict) else {}
    if not d and any(k in r for k in ("active", "background")):
        d = r
    active = [dict(x) for x in _act_items(d.get("active"))] if isinstance(d, dict) else []
    background = [dict(x) for x in _act_items(d.get("background"))] if isinstance(d, dict) else []
    items = []
    seen = set()
    for x in active + background:
        key = str(x.get("id") or x.get("bg_id") or x.get("sub_sid") or "")
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        items.append(x)
    ok = bool(r.get("ok"))
    if isinstance(d, dict) and d.get("ok") is False:
        ok = False
    err = r.get("err") or (d.get("err") if isinstance(d, dict) else "")
    return {"ok": ok, "items": items, "active": active, "background": background,
            "running": d.get("running") if isinstance(d, dict) else None,
            "status": r.get("status", 0), "err": err}


def _api_result_ok(r):
    """True if _http/API response didn't signal failure (payload ok:false counts)."""
    try:
        if not isinstance(r, dict) or not r.get("ok"):
            return False
        d = r.get("data")
        if isinstance(d, dict) and d.get("ok") is False:
            return False
        return True
    except Exception:
        return False


def _api_result_err(r):
    """Extract scrubbed error text from response (never raises)."""
    try:
        if not isinstance(r, dict):
            return "invalid response"
        err = r.get("err")
        d = r.get("data")
        if not err and isinstance(d, dict):
            err = d.get("err") or d.get("error")
        if not err and r.get("status"):
            err = "HTTP %s" % r.get("status")
        return _act_scrub(err or "greska", 300)
    except Exception:
        return "greska"


def _sanitize_attachment_filename(name):
    """Strip CR/LF/quotes/control chars; keep safe chars; reject empty."""
    raw = str(name or "")
    try:
        raw = os.path.basename(raw.replace("\\", "/"))
    except Exception:
        pass
    raw = re.sub(r'[\x00-\x1f\x7f"\'\\/]+', "", raw)
    raw = re.sub(r"[^0-9A-Za-z._\- ]+", "_", raw)
    raw = raw.strip()
    if len(raw) > 180:
        raw = raw[:180].rstrip()
    if not raw or raw in (".", "..") or not raw.strip("._ "):
        return ""
    return raw


def _attach_max_bytes():
    raw = os.environ.get("GAMA_TUI_ATTACH_MAX_MB", "50")
    try:
        mb = float(str(raw).strip())
    except Exception:
        mb = 50.0
    if not (mb > 0):
        mb = 50.0
    try:
        return int(mb * 1024 * 1024)
    except Exception:
        return 50 * 1024 * 1024


def build_multipart_upload(sid, filename, data, content_type=None):
    """Build multipart/form-data body for /session/upload -> (body, content_type_header)."""
    try:
        boundary = "----gama" + os.urandom(16).hex()
        sid_s = str(sid if sid is not None else "")
        fn = _sanitize_attachment_filename(filename) or "file"
        if isinstance(data, str):
            payload = data.encode("utf-8")
        elif isinstance(data, (bytes, bytearray, memoryview)):
            payload = bytes(data)
        elif data is None:
            payload = b""
        else:
            payload = bytes(data)
        ct = str(content_type or "").strip()
        if not ct or "\r" in ct or "\n" in ct:
            try:
                ct = mimetypes.guess_type(fn)[0] or ""
            except Exception:
                ct = ""
        if not ct or "\r" in ct or "\n" in ct:
            ct = "application/octet-stream"
        b = boundary.encode("ascii")
        chunks = [
            b"--" + b + b"\r\n",
            b'Content-Disposition: form-data; name="sid"\r\n\r\n',
            sid_s.encode("utf-8"),
            b"\r\n--" + b + b"\r\n",
            ('Content-Disposition: form-data; name="file"; filename="%s"\r\n' % fn).encode("utf-8"),
            ("Content-Type: %s\r\n\r\n" % ct).encode("utf-8"),
            payload,
            b"\r\n--" + b + b"--\r\n",
        ]
        return b"".join(chunks), "multipart/form-data; boundary=" + boundary
    except Exception:
        try:
            boundary = "----gama" + os.urandom(16).hex()
            body = (b"--" + boundary.encode("ascii") + b"\r\n"
                    b'Content-Disposition: form-data; name="sid"\r\n\r\n'
                    + str(sid if sid is not None else "").encode("utf-8")
                    + b"\r\n--" + boundary.encode("ascii") + b"\r\n"
                    b'Content-Disposition: form-data; name="file"; filename="file"\r\n'
                    b"Content-Type: application/octet-stream\r\n\r\n"
                    + b"\r\n--" + boundary.encode("ascii") + b"--\r\n")
            return body, "multipart/form-data; boundary=" + boundary
        except Exception:
            return b"", "multipart/form-data; boundary=----gama0"


def upload_attachment(path, sid, token="", base=DEFAULT_BASE, timeout=60):
    """Upload one local file via multipart POST /session/upload (stdlib only)."""
    def _res(ok=False, filename="", size=0, mime_type="application/octet-stream",
             is_image=False, is_audio=False, status=None, err=None, **extra):
        out = {"ok": bool(ok), "filename": filename, "size": int(size or 0),
               "mime_type": mime_type, "is_image": bool(is_image),
               "is_audio": bool(is_audio)}
        if status is not None:
            out["status"] = status
        if err:
            out["err"] = _scrub_error(err, token)
        if ok:
            out.update(extra)
        return out

    _ok_b, _err_b = validate_base_url(base)
    if not _ok_b:
        return _res(ok=False, err=_err_b, status=0)
    try:
        p = os.path.abspath(os.path.expanduser(str(path or "")))
    except Exception as e:
        return _res(ok=False, err="invalid path: %s" % str(e)[:120], status=0)
    if not p or not os.path.isfile(p):
        return _res(ok=False, err="file not found: %s" % str(path or "")[:200], status=0)
    filename = _sanitize_attachment_filename(os.path.basename(p))
    if not filename:
        return _res(ok=False, err="invalid filename", status=0)
    try:
        max_bytes = _attach_max_bytes()
        size = int(os.path.getsize(p))
        if size > max_bytes:
            return _res(ok=False, filename=filename, size=size,
                        err="file too large (%d B > max %d B)" % (size, max_bytes),
                        status=0)
        with open(p, "rb") as f:
            data = f.read(max_bytes + 1)
    except Exception as e:
        return _res(ok=False, err="read error: %s" % str(e)[:160], status=0)
    if len(data) > max_bytes:
        return _res(ok=False, filename=filename, size=len(data),
                    err="file too large (> max %d B)" % max_bytes, status=0)
    size = len(data)
    try:
        mime = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    except Exception:
        mime = "application/octet-stream"
    is_image = mime.startswith("image/")
    is_audio = mime.startswith("audio/")
    body, ctype = build_multipart_upload(sid, filename, data, content_type=mime)
    url = str(base).rstrip("/") + "/session/upload"
    headers = {
        "X-Token": token or "",
        "Content-Type": ctype,
        "Accept": "application/json",
    }
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        resp = _stream_open(req, base, timeout)
        try:
            raw = resp.read(MAX_TEXT) if hasattr(resp, "read") else b""
            status = getattr(resp, "status", None)
            if status is None:
                status = getattr(resp, "code", 200)
        finally:
            try:
                resp.close()
            except Exception:
                pass
    except urllib.error.HTTPError as e:
        status = getattr(e, "code", 0) or 0
        raw = ""
        try:
            raw = e.read(MAX_TEXT) if hasattr(e, "read") else b""
        except Exception:
            raw = b""
        obj = _read_json_body(raw)
        msg = ""
        if isinstance(obj, dict):
            msg = str(obj.get("err") or obj.get("error") or "")
        if not msg:
            msg = str(getattr(e, "reason", "") or ("HTTP %s" % status))
        return _res(ok=False, filename=filename, size=size, mime_type=mime,
                    is_image=is_image, is_audio=is_audio,
                    status=status, err=_scrub_error(msg, token))
    except Exception as e:
        return _res(ok=False, filename=filename, size=size, mime_type=mime,
                    is_image=is_image, is_audio=is_audio,
                    status=0, err=_scrub_error(str(e), token))
    obj = _read_json_body(raw)
    if _as_int(status, 200) >= 400:
        msg = ""
        if isinstance(obj, dict):
            msg = str(obj.get("err") or obj.get("error") or obj.get("say") or "")
        if not msg:
            msg = "HTTP %s" % status
        return _res(ok=False, filename=filename, size=size, mime_type=mime,
                    is_image=is_image, is_audio=is_audio,
                    status=_as_int(status, 0) or None,
                    err=_scrub_error(msg, token))
    if obj is None:
        return _res(ok=False, filename=filename, size=size, mime_type=mime,
                    is_image=is_image, is_audio=is_audio,
                    status=_as_int(status, 0),
                    err="invalid JSON response (HTTP %s)" % status)
    if isinstance(obj, dict) and isinstance(obj.get("data"), dict) and "filename" not in obj:
        merged = dict(obj)
        merged.update(obj.get("data") or {})
        obj = merged
    if not isinstance(obj, dict):
        return _res(ok=False, filename=filename, size=size, mime_type=mime,
                    is_image=is_image, is_audio=is_audio,
                    status=_as_int(status, 0), err="invalid JSON response")
    ok_flag = obj.get("ok")
    if ok_flag is False or (obj.get("err") and ok_flag is None):
        msg = obj.get("err") or obj.get("error") or obj.get("say") or "upload failed"
        return _res(ok=False, filename=filename, size=size, mime_type=mime,
                    is_image=is_image, is_audio=is_audio,
                    status=_as_int(status, 0) or None,
                    err=_scrub_error(str(msg), token))
    fn_out = _sanitize_attachment_filename(obj.get("filename") or obj.get("name") or filename) or filename
    mime_out = str(obj.get("mime_type") or obj.get("mime") or obj.get("content_type") or mime)
    size_out = obj.get("size")
    try:
        size_out = int(size_out) if size_out is not None else size
    except Exception:
        size_out = size
    img = obj.get("is_image")
    aud = obj.get("is_audio")
    img = bool(img) if img is not None else bool(mime_out.startswith("image/"))
    aud = bool(aud) if aud is not None else bool(mime_out.startswith("audio/"))
    extra = {}
    if obj.get("path"):
        extra["path"] = str(obj.get("path"))
    return _res(ok=True, filename=fn_out, size=size_out, mime_type=mime_out,
                is_image=img, is_audio=aud, status=_as_int(status, 200), **extra)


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


class SSEBlockParser:
    """Incremental SSE block parser (stdlib only, pure).

    feed(chunk) accepts str or bytes and returns completed blocks:
    {"event": name, "data": data_str, "id": event_id}. Comments and
    [DONE] blocks are ignored; multi-line data is joined with a newline.
    Handles chunk boundaries, CRLF/LF/CR line endings and raw typed JSON
    lines from the legacy /stream endpoint.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self._buf = ""
        self._event = ""
        self._data = []
        self._id = ""
        self._decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def flush(self):
        """Flush a trailing block without a final blank line."""
        out = []
        if self._buf:
            line = self._buf
            self._buf = ""
            self._process_line(line, out)
        self._process_line("", out)
        return out

    def _dispatch(self, out):
        if self._data:
            data = "\n".join(self._data)
            if data.strip() and data.strip() != "[DONE]":
                out.append({"event": self._event or "", "data": data, "id": self._id or ""})
        self._event = ""
        self._data = []
        self._id = ""

    def _process_line(self, line, out):
        if line == "":
            self._dispatch(out)
            return
        if line.startswith(":"):
            return
        s = line.lstrip()
        if s.startswith("{"):
            # Legacy /stream may send typed JSON lines without a data: prefix.
            self._dispatch(out)
            out.append({"event": "", "data": s, "id": ""})
            return
        if ":" in line:
            field, val = line.split(":", 1)
            if val.startswith(" "):
                val = val[1:]
        else:
            field, val = line, ""
        if field == "event":
            self._event = val.strip()
        elif field == "data":
            self._data.append(val)
        elif field == "id":
            if "\x00" not in val:
                self._id = val.strip()
        # retry and unknown fields are ignored

    def feed(self, chunk):
        out = []
        if chunk is None:
            return out
        if isinstance(chunk, (bytes, bytearray, memoryview)):
            try:
                text = self._decoder.decode(bytes(chunk))
            except Exception:
                text = bytes(chunk).decode("utf-8", "replace")
        else:
            text = str(chunk)
        if not text:
            return out
        self._buf += text
        while True:
            buf = self._buf
            if not buf:
                break
            pn = buf.find("\n")
            pr = buf.find("\r")
            if pn < 0 and pr < 0:
                break
            if pn < 0:
                pos = pr
            elif pr < 0:
                pos = pn
            else:
                pos = pn if pn < pr else pr
            if buf[pos] == "\r" and pos == len(buf) - 1:
                break  # CRLF may be split across chunks
            if buf[pos] == "\r" and pos + 1 < len(buf) and buf[pos + 1] == "\n":
                consume = pos + 2
            else:
                consume = pos + 1
            line = buf[:pos]
            self._buf = buf[consume:]
            self._process_line(line, out)
        return out


def _sse_block_to_event(block):
    """Parse one SSEBlockParser block -> typed event dict (or None)."""
    if not isinstance(block, dict):
        return None
    data = block.get("data")
    if isinstance(data, (bytes, bytearray)):
        data = bytes(data).decode("utf-8", "replace")
    s = str(data if data is not None else "").strip()
    if not s or s == "[DONE]":
        return None
    try:
        obj = json.loads(s)
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    name = str(block.get("event") or "").strip()
    bid = str(block.get("id") or "").strip()
    ev = dict(obj)
    if name:
        ev["_sse_event"] = name
        ev.setdefault("event", name)
    else:
        ev.setdefault("event", "")
    if bid:
        ev["_sse_id"] = bid
        ev.setdefault("event_id", bid)
    ev.setdefault("id", bid)
    ev.setdefault("data", s)
    if name and name != "message":
        ev["type"] = name
    else:
        ev["type"] = str(obj.get("type") or name or "")
    return ev


def parse_sse_events(text_or_lines):
    """Parse SSE text/lines and/or legacy typed JSON lines -> list of event dicts.

    Named /chat_stream events (event: delta / tool / result_meta / done ...)
    and legacy /stream data lines with type=gama_text/gama_reason/... are
    normalized to dicts with a "type" field. Malformed JSON is ignored safely.
    """
    if text_or_lines is None:
        return []
    parser = SSEBlockParser()
    blocks = []
    try:
        if isinstance(text_or_lines, (str, bytes, bytearray)):
            blocks.extend(parser.feed(text_or_lines))
            blocks.extend(parser.flush())
        else:
            for ln in text_or_lines:
                if isinstance(ln, (bytes, bytearray)):
                    blocks.extend(parser.feed(bytes(ln) + b"\n"))
                else:
                    blocks.extend(parser.feed(str(ln) + "\n"))
            blocks.extend(parser.flush())
    except Exception:
        return []
    out = []
    for block in blocks:
        ev = _sse_block_to_event(block)
        if ev is not None:
            out.append(ev)
    return out


_NAMED_TO_MSG_TYPE = {
    "tool": "tool_call",
    "tool_use": "tool_use",
    "tool_result": "tool_result",
    "reset": "gama_reset",
    "edit_pending": "edit_pending",
    "diff": "diff",
}


class SSEEventDeduper:
    """Drop duplicate SSE events by id/_sse_seq and paired message copies."""

    def __init__(self):
        self._seen_ids = set()
        self._last_named = None

    @staticmethod
    def _event_id(ev):
        for key in ("_sse_id", "_sse_seq", "event_id", "sse_id"):
            val = ev.get(key)
            if val is not None and str(val) != "":
                return str(val)
        return ""

    @staticmethod
    def _sig(ev):
        try:
            drop = {"type", "_sse_event", "event", "_sse_id", "_sse_seq",
                    "event_id", "sse_id", "data", "ts"}
            items = {k: v for k, v in ev.items() if k not in drop}
            return json.dumps(items, sort_keys=True, ensure_ascii=False, default=str)
        except Exception:
            return ""

    def accept(self, ev):
        """Return True if ev should be processed, False if duplicate."""
        try:
            if not isinstance(ev, dict):
                return False
            eid = self._event_id(ev)
            if eid:
                if eid in self._seen_ids:
                    return False
                self._seen_ids.add(eid)
            t = str(ev.get("type") or "")
            name = str(ev.get("_sse_event") or ev.get("event") or "")
            is_message = (name == "message") or (t == "message")
            if is_message:
                if self._last_named is not None:
                    mtype, sig = self._last_named
                    self._last_named = None
                    if t == mtype and self._sig(ev) == sig:
                        return False
                return True
            if name and name != "message":
                mtype = _NAMED_TO_MSG_TYPE.get(name) or name
                self._last_named = (mtype, self._sig(ev))
            else:
                self._last_named = None
            return True
        except Exception:
            return bool(isinstance(ev, dict))

    def is_duplicate(self, ev):
        return not self.accept(ev)


def dedupe_sse_events(events):
    """Return events with ids and paired message copies deduped."""
    out = []
    deduper = SSEEventDeduper()
    for ev in events or []:
        if deduper.accept(ev):
            out.append(ev)
    return out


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


def _as_int(value, default=0):
    try:
        if value is None or isinstance(value, bool):
            return default
        return int(value)
    except Exception:
        try:
            return int(float(value))
        except Exception:
            return default


def _as_float(value, default=0.0):
    try:
        if value is None or isinstance(value, bool):
            return default
        return float(value)
    except Exception:
        return default


def new_turn_state():
    """Initial structured state for one streamed TUI turn."""
    return {
        "text": "",
        "reasoning": "",
        "reasoning_expanded": False,
        "tools": {},
        "files": {},
        "diff_stats": {"add": 0, "del": 0, "files": 0},
        "pending": [],
        "phase": "",
        "status_text": "",
        "step": 0,
        "receipts": [],
        "usage": {},
        "cost_usd": 0.0,
        "ctx_pct": None,
        "plan": {},
        "diagnostics": [],
        "last_test": None,
        "done": False,
        "say": "",
        "model_served": "",
        "verified": None,
        "error": "",
        "events": [],
    }


def _parse_test_summary(text, ok=None):
    t = str(text or "")
    if not t:
        return None
    passed_vals = [int(x) for x in re.findall(r"(\d+)\s+passed\b", t, re.I)]
    failed_vals = [int(x) for x in re.findall(r"(\d+)\s+failed\b", t, re.I)]
    error_vals = [int(x) for x in re.findall(r"(\d+)\s+errors?\b", t, re.I)]
    failed_lines = []
    error_lines = []
    for ln in t.splitlines():
        s = ln.strip()
        if not s:
            continue
        if re.search(r"\bFAILED\b", s):
            failed_lines.append(s[:240])
        elif re.search(r"\bERROR\b", s):
            error_lines.append(s[:240])
    if not (passed_vals or failed_vals or error_vals or failed_lines or error_lines):
        return None
    passed_n = passed_vals[-1] if passed_vals else 0
    failed_n = max(failed_vals[-1] if failed_vals else 0, len(failed_lines))
    errors_n = max(error_vals[-1] if error_vals else 0, len(error_lines))
    ok_flag = bool(ok) if ok is not None else (failed_n == 0 and errors_n == 0)
    if failed_n or errors_n:
        ok_flag = False
    return {
        "passed": passed_n,
        "failed": failed_n,
        "errors": errors_n,
        "ok": ok_flag,
        "failed_tests": failed_lines[:5],
        "error_lines": error_lines[:5],
    }


def _parse_diff_files(diff_text):
    text = str(diff_text or "")
    if not text:
        return []
    files = []
    seen = {}
    cur = None
    for ln in text.split("\n"):
        if ln.startswith("+++ "):
            p = ln[4:].strip()
            if p.startswith("b/") or p.startswith("a/"):
                p = p[2:]
            if p and p != "/dev/null":
                if p not in seen:
                    seen[p] = {"path": p, "add": 0, "del": 0}
                    files.append(seen[p])
                cur = seen[p]
            continue
        if ln.startswith("--- "):
            continue
        if cur is None:
            continue
        if ln.startswith("+"):
            cur["add"] += 1
        elif ln.startswith("-"):
            cur["del"] += 1
    return files


def _norm_diff_files(diff_files, diff_text="", path=""):
    out = []
    if isinstance(diff_files, list):
        for it in diff_files:
            if not isinstance(it, dict):
                continue
            p = str(it.get("path") or it.get("file") or it.get("filepath") or "").strip()
            if not p:
                continue
            out.append({
                "path": p,
                "add": _as_int(it.get("add", it.get("added", 0))),
                "del": _as_int(it.get("del", it.get("removed", 0))),
            })
    if not out and diff_text:
        out = _parse_diff_files(diff_text)
        if not out and path:
            lines = str(diff_text).split("\n")
            add = sum(1 for l in lines if l.startswith("+") and not l.startswith("+++"))
            dele = sum(1 for l in lines if l.startswith("-") and not l.startswith("---"))
            out = [{"path": str(path), "add": add, "del": dele}]
    return out


def _merge_diff_files(state, entries):
    files = state.setdefault("files", {})
    if not isinstance(files, dict):
        files = {}
        state["files"] = files
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        p = str(e.get("path") or "").strip()
        if not p:
            continue
        cur = files.get(p)
        if not isinstance(cur, dict):
            cur = {"path": p, "add": 0, "del": 0}
            files[p] = cur
        cur["add"] = _as_int(cur.get("add")) + _as_int(e.get("add"))
        cur["del"] = _as_int(cur.get("del")) + _as_int(e.get("del"))
    stats = state.setdefault("diff_stats", {"add": 0, "del": 0, "files": 0})
    if not isinstance(stats, dict):
        stats = {"add": 0, "del": 0, "files": 0}
        state["diff_stats"] = stats
    stats["add"] = sum(_as_int(v.get("add")) for v in files.values() if isinstance(v, dict))
    stats["del"] = sum(_as_int(v.get("del")) for v in files.values() if isinstance(v, dict))
    stats["files"] = len(files)


def _diag_entries_from_raw(raw, fallback_file=""):
    out = []
    if isinstance(raw, list):
        for d in raw:
            if isinstance(d, dict):
                x = dict(d)
                if fallback_file and not x.get("file"):
                    x["file"] = fallback_file
                out.append(x)
            elif d is not None:
                out.append({"file": fallback_file, "message": str(d)})
    elif isinstance(raw, dict):
        items = raw.get("items")
        if isinstance(items, list) and items and not any(
                k in raw for k in ("message", "msg", "text", "line")):
            f = raw.get("file") or raw.get("path") or fallback_file
            for it in items:
                if isinstance(it, dict):
                    x = dict(it)
                    if f and not x.get("file"):
                        x["file"] = f
                    out.append(x)
                elif it is not None:
                    out.append({"file": f, "message": str(it)})
        else:
            x = dict(raw)
            if fallback_file and not x.get("file"):
                x["file"] = fallback_file
            out.append(x)
    return out


def _diag_event_entries(ev):
    f = str(ev.get("file") or ev.get("path") or "")
    if ev.get("diagnostics") is not None:
        return _diag_entries_from_raw(ev.get("diagnostics"), f)
    items = ev.get("items")
    if isinstance(items, list) and items:
        return _diag_entries_from_raw({"items": items, "file": f}, f)
    entry = {}
    for k in ("file", "line", "col", "severity", "sev", "msg", "message",
              "tool", "source", "text", "count", "errors", "warnings"):
        if ev.get(k) is not None:
            entry[k] = ev.get(k)
    if isinstance(items, list):
        entry.setdefault("items", items)
    if not entry:
        entry = {"text": str(ev.get("text") or "")}
    return [entry]


def _append_diags(state, entries):
    if not entries:
        return
    diags = state.setdefault("diagnostics", [])
    if not isinstance(diags, list):
        diags = []
        state["diagnostics"] = diags
    for e in entries:
        if isinstance(e, dict):
            diags.append(e)
        elif e is not None:
            diags.append({"message": str(e)})
    if len(diags) > 500:
        del diags[:-500]


def _tool_name(ev):
    return str(ev.get("name") or ev.get("tool") or "").strip()


def _new_tool_entry(tid, name):
    return {
        "id": tid or "",
        "name": name or tid or "tool",
        "status": "running",
        "ok": None,
        "ms": 0,
        "text": "",
        "preview": "",
        "diff": "",
        "diff_files": [],
        "progress": "",
        "output": "",
    }


def _find_or_latest_tool(state, ev, create=True):
    tools = state.setdefault("tools", {})
    if not isinstance(tools, dict):
        tools = {}
        state["tools"] = tools
    tid = str(ev.get("id") or "").strip()
    name = _tool_name(ev)
    if tid and tid in tools and isinstance(tools.get(tid), dict):
        return tid, tools[tid]
    if name:
        for k in reversed(list(tools.keys())):
            ent = tools.get(k)
            if isinstance(ent, dict) and ent.get("name") == name:
                return k, ent
    for k in reversed(list(tools.keys())):
        ent = tools.get(k)
        if isinstance(ent, dict) and ent.get("status") == "running":
            return k, ent
    if not create:
        return None, None
    base_key = tid or name or ("tool-%d" % (len(tools) + 1))
    key = base_key
    n = 1
    while key in tools:
        n += 1
        key = "%s#%d" % (base_key, n)
    ent = _new_tool_entry(tid, name)
    tools[key] = ent
    return key, ent


def _tool_call_reduce(state, ev):
    tools = state.setdefault("tools", {})
    if not isinstance(tools, dict):
        tools = {}
        state["tools"] = tools
    tid = str(ev.get("id") or "").strip()
    name = _tool_name(ev)
    key = None
    if tid:
        key = tid
    elif name:
        for k in reversed(list(tools.keys())):
            ent = tools.get(k)
            if isinstance(ent, dict) and ent.get("name") == name and ent.get("status") == "running":
                key = k
                break
        if key is None:
            key = name
            n = 1
            while key in tools:
                n += 1
                key = "%s#%d" % (name, n)
    else:
        key = "tool-%d" % (len(tools) + 1)
        while key in tools:
            key = key + "#"
    ent = tools.get(key)
    if not isinstance(ent, dict):
        ent = _new_tool_entry(tid, name)
        tools[key] = ent
    if name:
        ent["name"] = name
    if tid:
        ent["id"] = tid
    if ent.get("status") not in ("done", "error"):
        ent["status"] = "running"
    preview = ev.get("preview")
    if preview is None:
        preview = ev.get("args")
    if preview is not None:
        if isinstance(preview, (dict, list)):
            try:
                preview = json.dumps(preview, ensure_ascii=False)
            except Exception:
                preview = str(preview)
        ent["preview"] = str(preview)[:500]
    for k in ("step", "ts"):
        if ev.get(k) is not None:
            ent[k] = ev.get(k)
    return True


def _tool_result_reduce(state, ev):
    tools = state.setdefault("tools", {})
    if not isinstance(tools, dict):
        tools = {}
        state["tools"] = tools
    tid = str(ev.get("id") or "").strip()
    name = _tool_name(ev)
    key = None
    if tid and tid in tools and isinstance(tools.get(tid), dict):
        key = tid
    if key is None and name:
        for k in reversed(list(tools.keys())):
            ent = tools.get(k)
            if isinstance(ent, dict) and ent.get("name") == name and ent.get("status") == "running":
                key = k
                break
    if key is None and name:
        for k in reversed(list(tools.keys())):
            ent = tools.get(k)
            if isinstance(ent, dict) and ent.get("name") == name:
                key = k
                break
    if key is None:
        base_key = tid or name or ("tool-%d" % (len(tools) + 1))
        key = base_key
        n = 1
        while key in tools:
            n += 1
            key = "%s#%d" % (base_key, n)
        tools[key] = _new_tool_entry(tid, name)
    ent = tools[key]
    ok = True
    if ev.get("ok") is not None:
        ok = bool(ev.get("ok"))
    elif ev.get("error"):
        ok = False
    ent["ok"] = ok
    ent["status"] = "done" if ok else "error"
    ent["ms"] = _as_int(ev.get("ms", ev.get("duration_ms", 0)))
    if name:
        ent["name"] = name
    if tid:
        ent["id"] = tid
    text = ev.get("text")
    if text is None:
        text = ev.get("output")
    if text is None:
        text = ev.get("result")
    if isinstance(text, (dict, list)):
        try:
            text = json.dumps(text, ensure_ascii=False)
        except Exception:
            text = str(text)
    ent["text"] = str(text or "")[:12000]
    diff = ev.get("diff")
    if diff is None:
        diff = ev.get("patch")
    if isinstance(diff, dict):
        diff = diff.get("text") or diff.get("diff") or ""
    if diff is not None:
        ent["diff"] = str(diff or "")[:12000]
    dfiles = _norm_diff_files(ev.get("diff_files"),
                              diff_text=ent.get("diff") or "",
                              path=ev.get("path") or ev.get("file") or "")
    if dfiles:
        ent["diff_files"] = dfiles[:50]
        _merge_diff_files(state, dfiles)
    summ = _parse_test_summary(ent["text"], ok=ok)
    if summ is not None:
        summ["tool"] = name or ent.get("name") or ""
        state["last_test"] = summ
    if ev.get("diagnostics") is not None:
        _append_diags(state, _diag_entries_from_raw(ev.get("diagnostics")))
    if ev.get("diag") is not None:
        _append_diags(state, _diag_entries_from_raw(ev.get("diag")))
    return True


def _apply_meta_fields(state, ev):
    if not isinstance(ev, dict):
        return
    usage = ev.get("usage")
    if isinstance(usage, dict):
        cur = state.setdefault("usage", {})
        if not isinstance(cur, dict):
            cur = {}
            state["usage"] = cur
        for k, v in usage.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cur[k] = float(v) if isinstance(v, float) else int(v)
            elif k not in cur:
                cur[k] = v
    for k in ("ctx_pct", "context_pct", "ctx_percent"):
        if ev.get(k) is not None:
            state["ctx_pct"] = ev.get(k)
            break
    if isinstance(usage, dict):
        for k in ("ctx_pct", "context_pct"):
            if state.get("ctx_pct") is None and usage.get(k) is not None:
                state["ctx_pct"] = usage.get(k)
        if state.get("ctx_pct") is None:
            ct = usage.get("context_tokens")
            if ct is None:
                ct = usage.get("ctx_tokens")
            cw = usage.get("context_window")
            if cw is None:
                cw = usage.get("ctx_window")
            if cw is None:
                cw = usage.get("context_limit")
            if ct is not None and cw:
                try:
                    state["ctx_pct"] = round(100.0 * float(ct) / float(cw), 1)
                except Exception:
                    pass
    cost = ev.get("cost_usd")
    if cost is None and isinstance(usage, dict):
        cost = usage.get("cost_usd") if usage.get("cost_usd") is not None else usage.get("cost")
    if cost is not None:
        state["cost_usd"] = _as_float(cost, _as_float(state.get("cost_usd")))
    plan = state.setdefault("plan", {})
    if not isinstance(plan, dict):
        plan = {}
        state["plan"] = plan
    for k in ("plan_id", "plan_path", "mode"):
        if ev.get(k) is not None and str(ev.get(k)) != "":
            plan[k] = str(ev.get(k))
    if isinstance(ev.get("plan"), dict):
        for k in ("plan_id", "plan_path", "mode"):
            if ev["plan"].get(k) is not None and str(ev["plan"].get(k)) != "":
                plan[k] = str(ev["plan"].get(k))
    ms = ev.get("model_served")
    if ms is None:
        ms = ev.get("model")
    if ms:
        state["model_served"] = str(ms)
    if "verified" in ev and ev.get("verified") is not None:
        state["verified"] = bool(ev.get("verified"))
    if ev.get("error") is not None and ev.get("ok") is False:
        state["error"] = str(ev.get("error"))


def _step_receipt_reduce(state, ev):
    receipts = state.setdefault("receipts", [])
    if not isinstance(receipts, list):
        receipts = []
        state["receipts"] = receipts
    receipts.append(dict(ev))
    usage = state.setdefault("usage", {})
    if not isinstance(usage, dict):
        usage = {}
        state["usage"] = usage
    _tok_keys = ("prompt_tokens", "completion_tokens", "cached_tokens",
                 "total_tokens", "reasoning_tokens", "input_tokens",
                 "output_tokens", "tokens")
    ev_usage = ev.get("usage")
    if isinstance(ev_usage, dict):
        for k in _tok_keys:
            if ev_usage.get(k) is not None:
                usage[k] = _as_int(usage.get(k)) + _as_int(ev_usage.get(k))
        for k in ("ctx_pct", "context_pct"):
            if ev.get("ctx_pct") is None and ev.get("context_pct") is None \
                    and ev_usage.get(k) is not None:
                state["ctx_pct"] = ev_usage.get(k)
                break
    for k in _tok_keys:
        if ev.get(k) is not None:
            usage[k] = _as_int(usage.get(k)) + _as_int(ev.get(k))
    for k in ("ctx_pct", "context_pct", "ctx_percent"):
        if ev.get(k) is not None:
            state["ctx_pct"] = ev.get(k)
            break
    cost = ev.get("cost_usd")
    if cost is None and isinstance(ev_usage, dict):
        cost = ev_usage.get("cost_usd") if ev_usage.get("cost_usd") is not None \
            else ev_usage.get("cost")
    if cost is not None:
        state["cost_usd"] = _as_float(state.get("cost_usd")) + _as_float(cost)
    m = ev.get("model")
    if m:
        state["model_served"] = str(m)
    if ev.get("step") is not None:
        state["step"] = _as_int(ev.get("step"), _as_int(state.get("step")))
    return True


def _norm_event_type(ev):
    t = str(ev.get("type") or "").strip()
    if not t:
        t = str(ev.get("_sse_event") or ev.get("event") or "").strip()
    return t.lower()


def reduce_turn_event(state, ev):
    """Apply one normalized event to turn state (pure, deterministic, never raises)."""
    try:
        if not isinstance(state, dict) or not isinstance(ev, dict):
            return False
        events = state.setdefault("events", [])
        if isinstance(events, list):
            events.append(dict(ev))
            if len(events) > 2000:
                del events[:-2000]
        t = _norm_event_type(ev)
        if t in ("delta", "gama_text", "text", "prose", "content_delta"):
            piece = ev.get("text")
            if piece is None:
                piece = ev.get("delta")
            if piece is None:
                piece = ev.get("content")
            if isinstance(piece, (dict, list)):
                piece = ""
            s = str(piece if piece is not None else "")
            if s:
                cur = str(state.get("text") or "")
                if len(cur) + len(s) > STREAM_CAP:
                    s = s[:max(0, STREAM_CAP - len(cur))]
                state["text"] = cur + s
            return True
        if t in ("reason", "gama_reason", "reasoning", "thinking", "reason_delta"):
            piece = ev.get("text")
            if piece is None:
                piece = ev.get("delta")
            if isinstance(piece, (dict, list)):
                piece = ""
            s = str(piece if piece is not None else "")
            if s:
                cur = str(state.get("reasoning") or "")
                if len(cur) + len(s) > STREAM_CAP:
                    s = s[:max(0, STREAM_CAP - len(cur))]
                state["reasoning"] = cur + s
            return True
        if t in ("reset", "gama_reset", "gama_text_reset"):
            state["text"] = ""
            state["reasoning"] = ""
            state["say"] = ""
            state["done"] = False
            return True
        if t == "replace":
            tx = ev.get("text")
            if tx is None:
                tx = ev.get("say")
            state["text"] = str(tx if tx is not None else "")
            return True
        if t in ("tool", "tool_call", "tool_use", "toolevent"):
            return _tool_call_reduce(state, ev)
        if t == "tool_result":
            return _tool_result_reduce(state, ev)
        if t == "tool_progress":
            _, ent = _find_or_latest_tool(state, ev, create=True)
            if ent is not None:
                pr = ev.get("progress")
                if pr is None:
                    pr = ev.get("text")
                if pr is None:
                    pr = ev.get("msg")
                if pr is None:
                    pr = ev.get("message")
                if pr is not None:
                    ent["progress"] = str(pr)[:500]
            return True
        if t == "tool_output":
            _, ent = _find_or_latest_tool(state, ev, create=True)
            if ent is not None:
                chunk = ev.get("text")
                if chunk is None:
                    chunk = ev.get("output")
                if chunk is None:
                    chunk = ev.get("chunk")
                if chunk is None:
                    chunk = ev.get("line")
                if isinstance(chunk, (dict, list)):
                    try:
                        chunk = json.dumps(chunk, ensure_ascii=False)
                    except Exception:
                        chunk = str(chunk)
                if chunk is not None:
                    out = str(ent.get("output") or "") + str(chunk)
                    ent["output"] = out[-20000:]
            return True
        if t in ("diff", "gama_diff"):
            path = str(ev.get("path") or ev.get("file") or "").strip()
            diff = ev.get("diff")
            if isinstance(diff, dict):
                diff = diff.get("text") or diff.get("diff") or ""
            diff = str(diff or "")
            entries = []
            if path and (ev.get("added") is not None or ev.get("removed") is not None):
                entries.append({
                    "path": path,
                    "add": _as_int(ev.get("added")),
                    "del": _as_int(ev.get("removed")),
                })
            if not entries:
                entries = _norm_diff_files(ev.get("diff_files"), diff_text=diff, path=path)
            _merge_diff_files(state, entries)
            return True
        if t == "edit_pending":
            pending = state.setdefault("pending", [])
            if not isinstance(pending, list):
                pending = []
                state["pending"] = pending
            rec = {k: ev.get(k) for k in ("id", "path", "diff", "cmd", "ts")
                   if ev.get(k) is not None}
            if not rec.get("path") and ev.get("file"):
                rec["path"] = ev.get("file")
            if rec not in pending:
                pending.append(rec)
                if len(pending) > 200:
                    del pending[:-200]
            return True
        if t == "phase":
            state["phase"] = str(ev.get("phase") or ev.get("label") or ev.get("text") or "").strip()
            return True
        if t == "status":
            tx = ev.get("text")
            if tx is None:
                tx = ev.get("status_text")
            if tx is None:
                tx = ev.get("status")
            if tx is not None:
                state["status_text"] = str(tx)
            if ev.get("step") is not None:
                state["step"] = _as_int(ev.get("step"), _as_int(state.get("step")))
            return True
        if t == "step_receipt":
            return _step_receipt_reduce(state, ev)
        if t == "diag":
            _append_diags(state, _diag_event_entries(ev))
            return True
        if t == "result_meta":
            _apply_meta_fields(state, ev)
            say_val = ev.get("say")
            if isinstance(say_val, str) and say_val and not state.get("say"):
                state["say"] = say_val
            if ev.get("ok") is False:
                err = ev.get("error") or ev.get("err")
                if err:
                    state["error"] = str(err)
            return True
        if t == "done":
            _apply_meta_fields(state, ev)
            say_val = ev.get("say")
            if not isinstance(say_val, str) or not say_val:
                tx = ev.get("text")
                if isinstance(tx, str) and tx:
                    say_val = tx
            if isinstance(say_val, str) and say_val:
                state["say"] = say_val
                state["text"] = say_val
            if ev.get("ok") is False:
                err = ev.get("err") or ev.get("error") or state.get("error") or "stream error"
                state["error"] = str(err)
            state["done"] = True
            return True
        if t == "error":
            err = ev.get("err")
            if err is None:
                err = ev.get("error")
            if err is None:
                err = ev.get("message")
            if err is None:
                err = ev.get("text")
            if err is None:
                err = "error"
            if str(err) != "":
                state["error"] = str(err)
            return True
        return False
    except Exception:
        return False


def _snapshot_reasoning(snapshot, depth=0):
    if snapshot is None or depth > 8:
        return ""
    if isinstance(snapshot, str) or isinstance(snapshot, (int, float, bool)):
        return ""
    if isinstance(snapshot, dict):
        for k in ("reasoning", "reasoning_content", "reasoning_text", "reason"):
            v = snapshot.get(k)
            if isinstance(v, str) and v.strip():
                return v
        for k in ("msgs", "messages", "history", "log", "turn", "result", "data", "snapshot"):
            v = snapshot.get(k)
            if isinstance(v, (dict, list)):
                r = _snapshot_reasoning(v, depth + 1)
                if r:
                    return r
        return ""
    if isinstance(snapshot, list):
        for item in reversed(snapshot):
            if isinstance(item, dict):
                for k in ("reasoning", "reasoning_content", "reasoning_text", "reason"):
                    v = item.get(k)
                    if isinstance(v, str) and v.strip():
                        return v
                r = _snapshot_reasoning(item, depth + 1)
                if r:
                    return r
    return ""


def finalize_turn_state(state, session_snapshot=None):
    """Reconcile final say/text once (no duplication) and backfill reasoning."""
    try:
        if not isinstance(state, dict):
            return state
        text = str(state.get("text") or "")
        say = str(state.get("say") or "")
        if say and text and say != text:
            final = say
        elif say:
            final = say
        elif text:
            final = text
        else:
            final = ""
        if final:
            state["say"] = final
            state["text"] = final
        else:
            state["say"] = say
        if not state.get("reasoning"):
            r = _snapshot_reasoning(session_snapshot)
            if r:
                state["reasoning"] = r
        # reasoning is collapsed by default at turn end
        state["reasoning_expanded"] = False
        return state
    except Exception:
        return state


# ---- Batch 174: structured transcript rendering (pure helpers) ----

_SECRET_KV_RE = re.compile(
    r"""(?i)["']?\b(token|api[_-]?key|apikey|secret|password|passwd|authorization|auth)"""
    r"""["']?\s*[:=]\s*["']?([^"'\s,;}]+)["']?"""
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/\-=]+")
_TOKEN_LIKE_RE = re.compile(
    r"\b(?:sk|tok|ghp|gho|glpat|xoxb|xoxp)[-_][A-Za-z0-9_\-]{4,}\b")


def _scrub_secrets(value, limit=None):
    """Redact token/key/password-like values (never raises)."""
    s = str(value if value is not None else "")
    try:
        s = _BEARER_RE.sub("Bearer ***", s)
        s = _SECRET_KV_RE.sub(lambda m: "%s=***" % m.group(1), s)
        s = _TOKEN_LIKE_RE.sub("***", s)
    except Exception:
        pass
    if limit is not None:
        try:
            s = truncate(s, int(limit))
        except Exception:
            pass
    return s


# ---- Batch 189: background activity / jobs / process overlay (pure) ----

_ACTIVITY_KINDS = ("job", "sub", "proc", "agent")
_ACTIVE_BG_STATES = frozenset((
    "running", "queued", "pending", "starting", "in_progress", "waiting",
    "active", "open",
))
_DONE_BG_STATES = frozenset((
    "done", "completed", "complete", "ok", "success", "succeeded",
    "failed", "error", "cancelled", "canceled", "killed", "timeout",
    "timed_out", "interrupted", "stopped",
))


def _act_scrub(value, limit=120):
    """Scrub + bound one activity string (never raises)."""
    try:
        return truncate(_scrub_secrets(str(value if value is not None else "")), int(limit))
    except Exception:
        return ""


def _act_num(value):
    try:
        if isinstance(value, bool) or value is None or value == "":
            return None
        return float(value)
    except Exception:
        return None


def _act_int_or_none(value):
    try:
        if isinstance(value, bool) or value is None or value == "":
            return None
        return int(value)
    except Exception:
        return None


def _act_payload(resp):
    """Unwrap _http response or return payload dict (never raises)."""
    if not isinstance(resp, dict):
        return {}
    d = resp.get("data")
    if isinstance(d, dict):
        out = dict(d)
        if "ok" not in out and "ok" in resp:
            out["ok"] = resp.get("ok")
        if not out.get("err") and resp.get("err"):
            out["err"] = resp.get("err")
        return out
    return dict(resp)


def _act_items(value):
    """Normalize list/tuple/dict-of-dicts to a list of dicts (safe)."""
    if isinstance(value, (list, tuple)):
        return [x for x in value if isinstance(x, dict)]
    if isinstance(value, dict):
        if any(k in value for k in ("id", "job_id", "pid", "sid", "cmd", "state", "status")):
            return [value]
        vals = []
        for x in value.values():
            if isinstance(x, dict):
                vals.append(x)
        return vals
    return []


def _act_first(d, keys):
    for k in keys:
        v = d.get(k)
        if v not in (None, ""):
            return v
    return ""


def _act_kind_alias(kind):
    k = str(kind or "").strip().lower()
    if k in ("process", "proc", "processes", "p", "procs"):
        return "proc"
    if k in ("subagent", "sub", "subs", "subagents"):
        return "sub"
    if k in ("job", "jobs", "bg", "bg_job", "bgjob"):
        return "job"
    if k in ("agent", "agents"):
        return "agent"
    return k or "agent"


def normalize_activity_row(kind, item):
    """Normalize one agent/sub/proc/job record to a scrubbed display row.

    Safe for arbitrary input (returns None for non-dict). Row dict contains:
    kind, id, pid, status/state, sid, summary/label/title, text/line, style.
    """
    if not isinstance(item, dict):
        return None
    try:
        k = _act_kind_alias(kind)
        if k == "proc":
            raw_pid = item.get("pid")
            raw_id = item.get("id")
            ident_raw = raw_pid if raw_pid not in (None, "") else (
                raw_id if raw_id not in (None, "") else _act_first(item, ("pid", "id")))
            pid = _act_int_or_none(ident_raw)
            ident = str(ident_raw if ident_raw is not None else "").strip()
        elif k == "agent":
            raw_id = _act_first(item, ("sid", "id", "session", "session_id"))
            ident = str(raw_id if raw_id is not None else "").strip()
            pid = None
        elif k == "sub":
            raw_id = _act_first(item, ("id", "bg_id", "sub_sid", "sub_id", "sid"))
            ident = str(raw_id if raw_id is not None else "").strip()
            pid = None
        else:
            raw_id = _act_first(item, ("id", "job_id", "job", "sid"))
            ident = str(raw_id if raw_id is not None else "").strip()
            pid = None
        if k == "proc":
            status_raw = _act_first(item, ("status", "state")) or "running"
        elif k == "agent":
            status_raw = _act_first(item, ("state", "status")) or "idle"
        else:
            status_raw = _act_first(item, ("state", "status"))
        sid_raw = _act_first(item, ("sid", "session", "parent_sid"))
        if k == "sub":
            sid_raw = _act_first(item, ("parent_sid", "sid"))
        if k == "agent" and not sid_raw:
            sid_raw = ident
        if k == "job":
            summary_raw = _act_first(item, (
                "preview", "label", "summary", "task", "description", "title",
                "say", "err", "text"))
        elif k == "sub":
            summary_raw = _act_first(item, (
                "label", "summary", "description", "task", "role", "say", "err",
                "preview"))
        elif k == "proc":
            summary_raw = _act_first(item, (
                "label", "summary", "cmd", "command", "task", "description",
                "script"))
        else:
            summary_raw = _act_first(item, (
                "label", "summary", "tool", "path", "title", "last", "task"))
        summary = _act_scrub(summary_raw, 120)
        row = {
            "kind": k,
            "id": _act_scrub(ident, 80),
            "status": _act_scrub(status_raw, 40),
            "state": _act_scrub(status_raw, 40),
            "sid": _act_scrub(sid_raw, 60),
            "summary": summary,
            "label": summary,
            "preview": summary,
            "title": summary,
            "style": k,
            "pid": pid,
        }
        if k in ("sub", "agent", "proc"):
            tool = _act_first(item, ("tool", "current_tool"))
            if tool:
                row["tool"] = _act_scrub(tool, 40)
            path = _act_first(item, ("path", "file", "cwd"))
            if path:
                row["path"] = _act_scrub(path, 80)
        if k == "sub":
            role = item.get("role")
            if role:
                row["role"] = _act_scrub(role, 40)
            desc = item.get("description")
            if desc:
                row["description"] = _act_scrub(desc, 80)
        if k == "proc":
            cmd = _act_first(item, ("cmd", "command"))
            if cmd:
                row["cmd"] = _act_scrub(cmd, 80)
        if k == "job":
            row["job_id"] = row["id"]
        engine = _act_first(item, ("engine", "fastpath"))
        if engine:
            row["engine"] = _act_scrub(engine, 40)
        age = _act_num(item.get("age_s"))
        if age is not None:
            row["age_s"] = age
        ms = _act_num(item.get("ms") if item.get("ms") is not None else item.get("last_ms"))
        if ms is not None:
            row["ms"] = ms
        ts = _act_num(item.get("ts"))
        if ts is not None:
            row["ts"] = ts
        if k == "agent":
            if item.get("last_ms") is not None:
                row["last_ms"] = _act_int_or_none(item.get("last_ms")) or 0
            if item.get("since") is not None:
                row["since"] = _act_int_or_none(item.get("since")) or 0
        # formatted display line (scrubbed/bounded) cached in row
        try:
            row["text"] = format_activity_row(row, 78)
            row["line"] = row["text"]
        except Exception:
            row["text"] = ""
            row["line"] = ""
        return row
    except Exception:
        return None


def normalize_job_row(job):
    """Normalize one /jobs list item -> activity row (kind=job)."""
    return normalize_activity_row("job", job)


def _merge_activity_rows(old, new):
    if not isinstance(old, dict):
        return new
    if not isinstance(new, dict):
        return old
    out = dict(old)
    for k, v in new.items():
        if k in ("text", "line"):
            continue
        if v not in (None, "", [], {}, ()):
            out[k] = v
    try:
        out["text"] = format_activity_row(out, 78)
        out["line"] = out["text"]
    except Exception:
        pass
    return out


def normalize_activity_rows(status=None, jobs=None):
    """Unified scrubbed rows from /agents/status payload + /jobs list.

    status: payload dict ({"agents","subagents","processes","jobs"}) or _http
            response with {"data": {...}}; jobs: /jobs response dict or list.
    Returns list of normalized row dicts in order agent, sub, proc, job.
    """
    out = []
    try:
        st = _act_payload(status) if isinstance(status, dict) else {}
        if isinstance(st, dict) and isinstance(st.get("data"), dict) and not any(
                k in st for k in ("agents", "subagents", "processes", "jobs")):
            st = st.get("data")
        if not isinstance(st, dict):
            st = {}
        groups = (
            ("agents", "agent"),
            ("subagents", "sub"),
            ("processes", "proc"),
        )
        seen_sub = set()
        for key, kind in groups:
            for it in _act_items(st.get(key)):
                row = normalize_activity_row(kind, it)
                if not row:
                    continue
                if not row.get("id") and row.get("pid") is None:
                    continue
                if kind == "sub" and row.get("id"):
                    if row["id"] in seen_sub:
                        continue
                    seen_sub.add(row["id"])
                out.append(row)
        # jobs from /agents/status (running) merged/deduped with /jobs list
        job_list = []
        job_idx = {}
        for it in _act_items(st.get("jobs")):
            row = normalize_activity_row("job", it)
            if not row:
                continue
            jid = row.get("id") or ""
            if jid and jid in job_idx:
                job_list[job_idx[jid]] = _merge_activity_rows(job_list[job_idx[jid]], row)
            else:
                if jid:
                    job_idx[jid] = len(job_list)
                job_list.append(row)
        jseq = []
        if isinstance(jobs, dict):
            jp = _act_payload(jobs)
            if isinstance(jp, dict):
                if isinstance(jp.get("jobs"), (list, tuple, dict)):
                    jseq = _act_items(jp.get("jobs"))
                elif isinstance(jp.get("items"), (list, tuple, dict)):
                    jseq = _act_items(jp.get("items"))
                elif any(k in jp for k in ("id", "job_id", "state")):
                    jseq = [jp]
                elif isinstance(jp.get("data"), (list, tuple)):
                    jseq = _act_items(jp.get("data"))
        elif isinstance(jobs, (list, tuple)):
            jseq = _act_items(jobs)
        for it in jseq:
            # list_bg_jobs may already return normalized rows
            if isinstance(it, dict) and it.get("kind") in ("job", "sub", "proc", "agent") \
                    and it.get("text") and it.get("id"):
                row = normalize_activity_row("job", it)
            else:
                row = normalize_activity_row("job", it)
            if not row:
                continue
            if not row.get("id") and row.get("pid") is None:
                continue
            jid = row.get("id") or ""
            if jid and jid in job_idx:
                job_list[job_idx[jid]] = _merge_activity_rows(job_list[job_idx[jid]], row)
            else:
                if jid:
                    job_idx[jid] = len(job_list)
                job_list.append(row)
        out.extend(job_list)
        return out
    except Exception:
        return out


def format_activity_row(row, width=78):
    """One scrubbed/bounded display line for an activity row (pure)."""
    try:
        if not isinstance(row, dict):
            return ""
        try:
            lim = max(8, int(width))
        except Exception:
            lim = 78
        kind = _act_kind_alias(row.get("kind") or "agent")
        ident = row.get("id")
        if ident in (None, "") and row.get("pid") is not None:
            ident = row.get("pid")
        ident_s = _act_scrub(ident, 16)
        status_s = _act_scrub(row.get("status") or row.get("state") or "", 12)
        summary = row.get("summary")
        if summary in (None, ""):
            summary = row.get("label")
        if summary in (None, ""):
            summary = row.get("preview")
        if summary in (None, ""):
            summary = row.get("cmd")
        if summary in (None, ""):
            summary = row.get("sid") or ""
        summary_s = _act_scrub(summary, 72)
        bits = [kind.ljust(5), ident_s[:16].ljust(16), status_s[:12].ljust(12)]
        if summary_s:
            bits.append(summary_s)
        line = " ".join(bits).rstrip()
        return truncate(_scrub_secrets(line), lim)
    except Exception:
        return ""


def format_activity_rows(rows, width=78):
    """Format list of activity row dicts to display strings (safe/bounded)."""
    out = []
    try:
        if not isinstance(rows, (list, tuple)):
            return out
        for r in rows:
            if isinstance(r, dict):
                out.append(format_activity_row(r, width))
            elif isinstance(r, str):
                out.append(_act_scrub(r, width))
        return out
    except Exception:
        return out


def activity_row_styles(rows):
    """Parallel style list for activity rows (kind or status-based)."""
    out = []
    try:
        if not isinstance(rows, (list, tuple)):
            return out
        for r in rows:
            if not isinstance(r, dict):
                out.append("dim")
                continue
            st = str(r.get("status") or r.get("state") or "").strip().lower()
            kind = _act_kind_alias(r.get("kind"))
            if st in ("failed", "error", "cancelled", "canceled", "killed", "timeout"):
                out.append("del")
            elif st in ("done", "completed", "ok", "success", "succeeded"):
                out.append("add")
            else:
                out.append(kind)
        return out
    except Exception:
        return out


def activity_view(rows):
    """Return (text_lines, styles) for an activity row list."""
    return format_activity_rows(rows), activity_row_styles(rows)


def format_job_detail(resp, max_lines=80):
    """Format GET /jobs?id= response payload to bounded scrubbed lines."""
    try:
        pay = _act_payload(resp)
        if not isinstance(pay, dict):
            pay = {}
        try:
            cap = max(1, int(max_lines))
        except Exception:
            cap = 80
        lines = []
        jid = _act_first(pay, ("job_id", "id"))
        if jid:
            lines.append("job: %s" % _act_scrub(jid, 80))
        status = _act_first(pay, ("state", "status"))
        if status:
            lines.append("status: %s" % _act_scrub(status, 60))
        engine = pay.get("engine")
        if engine not in (None, ""):
            lines.append("engine: %s" % _act_scrub(engine, 60))
        if pay.get("steps") is not None:
            lines.append("steps: %s" % _act_scrub(pay.get("steps"), 30))
        if pay.get("sid") not in (None, ""):
            lines.append("sid: %s" % _act_scrub(pay.get("sid"), 80))
        if pay.get("timeout"):
            lines.append("timeout: %s" % _act_scrub(pay.get("timeout"), 20))
        err = pay.get("err")
        if err in (None, ""):
            err = pay.get("error")
        if err not in (None, ""):
            for ln in str(err).splitlines()[:10]:
                lines.append("err: %s" % _act_scrub(ln, 400))
        say = pay.get("say")
        if say in (None, ""):
            say = pay.get("result")
        if say not in (None, ""):
            say_s = str(say)
            slines = say_s.splitlines() or [say_s]
            room = max(0, cap - len(lines))
            for ln in slines[:room]:
                lines.append("say: %s" % _act_scrub(ln, 396))
            if len(slines) > room and room >= 0 and cap - len(lines) > 0:
                lines.append("... (+%d linija)" % max(0, len(slines) - room))
        if len(lines) > cap:
            lines = lines[:cap]
        return lines or ["(nema detalja)"]
    except Exception:
        return ["(nema detalja)"]


def format_process_detail(resp, max_lines=80):
    """Format POST /process action output (tail lines) to bounded lines."""
    try:
        pay = _act_payload(resp)
        if not isinstance(pay, dict):
            pay = {}
        try:
            cap = max(1, int(max_lines))
        except Exception:
            cap = 80
        lines = []
        head = []
        if pay.get("pid") is not None:
            head.append("pid=%s" % _act_scrub(pay.get("pid"), 20))
        st = _act_first(pay, ("status", "state"))
        if st not in (None, ""):
            head.append("status=%s" % _act_scrub(st, 30))
        if pay.get("rc") is not None:
            head.append("rc=%s" % _act_scrub(pay.get("rc"), 20))
        if pay.get("signal") not in (None, ""):
            head.append("signal=%s" % _act_scrub(pay.get("signal"), 20))
        if pay.get("waited_s") is not None:
            head.append("waited_s=%s" % _act_scrub(pay.get("waited_s"), 20))
        if pay.get("timeout"):
            head.append("timeout=true")
        if pay.get("lines") is not None:
            head.append("lines=%s" % _act_scrub(pay.get("lines"), 20))
        if head:
            lines.append("proc " + " ".join(head))
        err = pay.get("err")
        if err in (None, ""):
            err = pay.get("error")
        if err not in (None, ""):
            lines.append("err: %s" % _act_scrub(err, 400))
        tail = None
        for k in ("tail", "output", "log", "logs", "stdout", "stderr", "text"):
            if pay.get(k) not in (None, ""):
                tail = pay.get(k)
                break
        tlines = []
        if isinstance(tail, (list, tuple)):
            for x in tail:
                tlines.extend(str(x).splitlines() or [str(x)])
        elif tail is not None:
            tlines = str(tail).splitlines()
        if tlines:
            room = max(0, cap - len(lines))
            if room > 0:
                for ln in tlines[-room:]:
                    lines.append(_act_scrub(ln, 400))
            if len(tlines) > room and room > 0:
                pass
        elif not err:
            lines.append("(nema izlaza)")
        if len(lines) > cap:
            lines = lines[:cap]
        return lines or ["(nema izlaza)"]
    except Exception:
        return ["(nema izlaza)"]


def format_sub_detail(item, max_lines=60):
    """Format one subagent status record to bounded scrubbed lines."""
    try:
        it = item if isinstance(item, dict) else {}
        try:
            cap = max(1, int(max_lines))
        except Exception:
            cap = 60
        lines = []
        ident = _act_first(it, ("id", "bg_id", "sub_sid", "sub_id"))
        if ident:
            lines.append("sub: %s" % _act_scrub(ident, 80))
        st = _act_first(it, ("status", "state"))
        if st:
            lines.append("status: %s" % _act_scrub(st, 60))
        ps = _act_first(it, ("parent_sid", "sid"))
        if ps:
            lines.append("parent_sid: %s" % _act_scrub(ps, 80))
        role = it.get("role")
        if role not in (None, ""):
            lines.append("role: %s" % _act_scrub(role, 80))
        desc = _act_first(it, ("description", "task"))
        if desc not in (None, ""):
            lines.append("task: %s" % _act_scrub(desc, 300))
        err = it.get("err")
        if err in (None, ""):
            err = it.get("error")
        if err not in (None, ""):
            lines.append("err: %s" % _act_scrub(err, 400))
        say = it.get("say")
        if say not in (None, ""):
            lines.append("say:")
            slines = str(say).splitlines() or [str(say)]
            room = max(0, cap - len(lines))
            for ln in slines[:room]:
                lines.append(_act_scrub(ln, 400))
        return lines[:cap] or ["(nema detalja)"]
    except Exception:
        return ["(nema detalja)"]


def format_agent_detail(row):
    """Format local agent row info (no network) to bounded lines."""
    try:
        r = row if isinstance(row, dict) else {}
        lines = []
        ident = r.get("id") or r.get("sid") or ""
        if ident:
            lines.append("agent: %s" % _act_scrub(ident, 80))
        for key in ("status", "sid", "summary", "tool", "path", "ms", "last_ms"):
            v = r.get(key)
            if v not in (None, ""):
                lines.append("%s: %s" % (key, _act_scrub(v, 300)))
        return lines[:30] or ["(nema detalja)"]
    except Exception:
        return ["(nema detalja)"]


def _activity_detail_lines(value):
    """Normalize jobs_detail (str/list/None) -> list of display lines."""
    try:
        if isinstance(value, (list, tuple)):
            return [str(x) for x in value]
        if isinstance(value, str):
            return value.splitlines() if value.strip() else []
        return []
    except Exception:
        return []


# aliases (discoverable/testable names)
normalize_bg_rows = normalize_activity_rows
normalize_activity_list = normalize_activity_rows
format_activity_list = format_activity_rows
format_jobs_rows = format_activity_rows
format_job_detail_lines = format_job_detail
format_proc_detail = format_process_detail
format_process_detail_lines = format_process_detail
format_sub_detail_lines = format_sub_detail


def _one_line(value, limit=None):
    try:
        s = " ".join(str(value if value is not None else "").split())
    except Exception:
        s = ""
    s = _scrub_secrets(s)
    if limit is not None:
        s = truncate(s, int(limit))
    return s


_TOOL_ARG_KEYS = (
    "path", "file", "filepath", "filename", "target",
    "cmd", "command", "script", "query", "q", "pattern", "glob",
    "url", "uri", "symbol", "function", "name", "prompt", "text",
)


def tool_summary(name, args=None, ev=None):
    """Concise one-line argument preview for a tool call/card (pure)."""
    try:
        evd = ev if isinstance(ev, dict) else {}
        raw = args
        if raw is None:
            if evd.get("args") is not None:
                raw = evd.get("args")
            elif evd.get("preview") is not None:
                raw = evd.get("preview")
            elif evd.get("input") is not None:
                raw = evd.get("input")
            else:
                for k in ("path", "file", "cmd", "command", "query", "pattern", "url"):
                    if evd.get(k) is not None:
                        raw = {k: evd.get(k)}
                        break
        obj = raw
        if isinstance(raw, str):
            st = raw.strip()
            if st.startswith("{") or st.startswith("["):
                try:
                    obj = json.loads(st)
                except Exception:
                    obj = raw
        preview = ""
        if isinstance(obj, dict):
            for k in _TOOL_ARG_KEYS:
                if k in obj and obj[k] is not None:
                    v = obj[k]
                    if isinstance(v, (dict, list)):
                        try:
                            v = json.dumps(v, ensure_ascii=False)
                        except Exception:
                            v = str(v)
                    v = str(v)
                    if v.strip():
                        preview = v
                        break
            if not preview:
                try:
                    preview = json.dumps(obj, ensure_ascii=False, sort_keys=True)
                except Exception:
                    preview = str(obj)
        elif isinstance(obj, list):
            try:
                preview = json.dumps(obj, ensure_ascii=False)
            except Exception:
                preview = str(obj)
        elif obj is not None:
            preview = str(obj)
        preview = _one_line(preview)
        if len(preview) >= 2 and preview[0] in ("\"", "'") and preview[-1] == preview[0]:
            preview = preview[1:-1]
        return truncate(preview, 80)
    except Exception:
        return ""


def _fmt_tool_ms(ms):
    try:
        n = _as_int(ms, 0)
    except Exception:
        n = 0
    if n < 1000:
        return "%dms" % n
    return "%.1fs" % (n / 1000.0)


def _tool_expanded(tid, name, expanded_tools):
    if expanded_tools is None or expanded_tools is False:
        return False
    if expanded_tools is True:
        return True
    if callable(expanded_tools):
        try:
            return bool(expanded_tools(tid, name))
        except Exception:
            try:
                return bool(expanded_tools(tid))
            except Exception:
                return False
    if isinstance(expanded_tools, dict):
        return bool(expanded_tools.get(tid) or expanded_tools.get(name))
    if isinstance(expanded_tools, str):
        return expanded_tools in (tid, name)
    try:
        return ((bool(tid) and tid in expanded_tools)
                or (bool(name) and name in expanded_tools))
    except Exception:
        return False


def _entry_diff_text(ent):
    if not isinstance(ent, dict):
        return ""
    d = ent.get("diff")
    if d is None:
        d = ent.get("patch")
    if isinstance(d, dict):
        d = d.get("text") or d.get("diff") or ""
    return str(d or "")


def _entry_diff_stats(ent):
    """Return (files, add, del) for one tool entry from diff_files/diff."""
    add = 0
    dele = 0
    files = 0
    if not isinstance(ent, dict):
        return 0, 0, 0
    df = ent.get("diff_files")
    if isinstance(df, list) and df:
        for it in df:
            if isinstance(it, dict):
                files += 1
                add += _as_int(it.get("add", it.get("added", 0)))
                dele += _as_int(it.get("del", it.get("removed", 0)))
    if not files:
        dtext = _entry_diff_text(ent)
        if dtext:
            parsed = _parse_diff_files(dtext)
            if parsed:
                files = len(parsed)
                add = sum(_as_int(x.get("add")) for x in parsed)
                dele = sum(_as_int(x.get("del")) for x in parsed)
            else:
                lines = dtext.splitlines()
                add = sum(1 for l in lines
                          if l.startswith("+") and not l.startswith("+++"))
                dele = sum(1 for l in lines
                           if l.startswith("-") and not l.startswith("---"))
                files = 1 if (add or dele) else 0
    return files, add, dele


def _tool_result_summary(ent):
    """Concise result summary (first line + diff stats) for a tool card."""
    if not isinstance(ent, dict):
        return ""
    text = ent.get("text")
    if text is None or text == "":
        text = ent.get("output")
    if text is None:
        text = ent.get("progress")
    first = ""
    if text is not None:
        for ln in str(text).splitlines():
            s = _one_line(ln)
            if s:
                first = truncate(s, 64)
                break
    files, add, dele = _entry_diff_stats(ent)
    diff_s = ""
    if files or add or dele:
        diff_s = "+%d -%d" % (add, dele)
    if first and diff_s:
        return "%s (%s)" % (first, diff_s)
    return first or diff_s


def _tool_card_blocks(state, expanded_tools=None):
    out = []
    tools = state.get("tools") if isinstance(state, dict) else None
    items = []
    if isinstance(tools, dict):
        items = list(tools.items())
    elif isinstance(tools, list):
        items = [(str(i), t) for i, t in enumerate(tools)]
    for tid, ent in items:
        if not isinstance(ent, dict):
            continue
        tid = str(tid if tid is not None else ent.get("id") or "")
        name = str(ent.get("name") or tid or "tool")
        status = str(ent.get("status") or "")
        ok_attr = ent.get("ok")
        running = (status == "running" or
                   (status not in ("done", "error") and ok_attr is None))
        ms = _as_int(ent.get("ms", ent.get("duration_ms", 0)))
        raw_args = ent.get("preview")
        if raw_args is None:
            raw_args = ent.get("args")
        preview = tool_summary(name, raw_args, ent)
        if running:
            head = "… %s" % name
            prog = _one_line(ent.get("progress") or "", 60)
            extra = preview or prog
            line = (head + " " + extra).strip() if extra else head
            ok_flag = None
            kind_status = "running"
        else:
            ok_flag = bool(ok_attr) if ok_attr is not None else (status != "error")
            mark = "✓" if ok_flag else "✕"
            summ = _tool_result_summary(ent)
            if not summ:
                summ = preview
            parts = [mark, name]
            if preview:
                parts.append(preview)
            if summ and summ != preview:
                parts.append(summ)
            parts.append(_fmt_tool_ms(ms))
            line = " ".join(parts)
            kind_status = "ok" if ok_flag else "error"
        block = {
            "kind": "tool",
            "text": line,
            "id": tid,
            "name": name,
            "status": kind_status,
            "ms": ms,
            "preview": preview,
        }
        if _tool_expanded(tid, name, expanded_tools) or bool(ent.get("expanded")):
            detail = []
            if raw_args is not None:
                if isinstance(raw_args, (dict, list)):
                    try:
                        araw = json.dumps(raw_args, ensure_ascii=False)
                    except Exception:
                        araw = str(raw_args)
                else:
                    araw = str(raw_args)
                araw = _one_line(araw, 400)
                if araw:
                    detail.append("  args: " + araw)
            result_text = ent.get("text")
            if result_text is None or result_text == "":
                result_text = ent.get("output")
            if result_text:
                rl = [_scrub_secrets(x) for x in str(result_text).splitlines()]
                if len(rl) <= 8:
                    shown = rl
                else:
                    shown = rl[:4] + ["… %d lines …" % (len(rl) - 8)] + rl[-4:]
                for x in shown:
                    detail.append("  | " + truncate(x, 240))
            dtext = _entry_diff_text(ent)
            if dtext:
                df, da, dd = _entry_diff_stats(ent)
                detail.append("  diff: %d files +%d -%d" % (df, da, dd))
                dl = [_scrub_secrets(x) for x in dtext.splitlines()]
                shown_d = dl if len(dl) <= 6 else dl[:4] + ["…"] + dl[-1:]
                for x in shown_d:
                    detail.append("  " + truncate(x, 240))
            if detail:
                block["text"] = line + "\n" + "\n".join(detail)
        out.append(block)
    return out


def _state_files_map(state):
    """Normalized path -> {add, del} map merged from state.files."""
    out = {}
    if not isinstance(state, dict):
        return out
    files = state.get("files")
    if isinstance(files, dict):
        for path, meta in files.items():
            p = str(path or "").strip()
            if not p:
                continue
            if isinstance(meta, dict):
                add_v = meta.get("add", meta.get("added", 0))
                del_v = meta.get("del", meta.get("removed", 0))
            else:
                add_v, del_v = 0, 0
            cur = out.setdefault(p, {"path": p, "add": 0, "del": 0})
            cur["add"] += _as_int(add_v)
            cur["del"] += _as_int(del_v)
    elif isinstance(files, list):
        for it in files:
            if not isinstance(it, dict):
                continue
            p = str(it.get("path") or it.get("file") or "").strip()
            if not p:
                continue
            cur = out.setdefault(p, {"path": p, "add": 0, "del": 0})
            cur["add"] += _as_int(it.get("add", it.get("added", 0)))
            cur["del"] += _as_int(it.get("del", it.get("removed", 0)))
    return out


def collect_state_diffs(state):
    """Collect stored unified diffs from turn state -> [{path,diff,add,del}]."""
    out = []
    seen = set()
    if not isinstance(state, dict):
        return out
    files_map = _state_files_map(state)

    def _add(path, text):
        p = str(path or "").strip()
        t = str(text or "")
        if not t:
            return
        if not p:
            parsed = _parse_diff_files(t)
            if parsed:
                p = parsed[0]["path"]
        key = (p, t)
        if key in seen:
            return
        seen.add(key)
        files, add, dele = 0, 0, 0
        if p and p in files_map:
            add = _as_int(files_map[p].get("add"))
            dele = _as_int(files_map[p].get("del"))
        if not (add or dele):
            parsed = _parse_diff_files(t)
            if parsed:
                add = sum(_as_int(x.get("add")) for x in parsed)
                dele = sum(_as_int(x.get("del")) for x in parsed)
            else:
                lines = t.splitlines()
                add = sum(1 for l in lines
                          if l.startswith("+") and not l.startswith("+++"))
                dele = sum(1 for l in lines
                           if l.startswith("-") and not l.startswith("---"))
        out.append({"path": p or "?", "diff": t, "add": add, "del": dele})

    diffs = state.get("diffs")
    if isinstance(diffs, dict):
        for p, v in diffs.items():
            if isinstance(v, dict):
                _add(v.get("path") or p, v.get("diff") or v.get("text") or "")
            else:
                _add(p, v)
    elif isinstance(diffs, list):
        for it in diffs:
            if isinstance(it, dict):
                _add(it.get("path") or it.get("file"), it.get("diff") or it.get("text") or "")
            elif isinstance(it, str):
                _add("", it)
    if isinstance(state.get("files"), dict):
        for p, meta in state["files"].items():
            if isinstance(meta, dict):
                txt = meta.get("diff") or meta.get("patch") or ""
                if txt:
                    _add(meta.get("path") or p, txt)
    tools = state.get("tools")
    if isinstance(tools, dict):
        for tid, ent in tools.items():
            if not isinstance(ent, dict):
                continue
            txt = _entry_diff_text(ent)
            if not txt:
                continue
            p = str(ent.get("path") or ent.get("file") or "").strip()
            if not p:
                df = ent.get("diff_files")
                if isinstance(df, list):
                    for it in df:
                        if isinstance(it, dict) and (it.get("path") or it.get("file")):
                            p = str(it.get("path") or it.get("file"))
                            break
            _add(p, txt)
    if isinstance(state.get("events"), list):
        for ev in state["events"]:
            if not isinstance(ev, dict):
                continue
            t = _norm_event_type(ev)
            if t not in ("diff", "gama_diff", "tool_result"):
                continue
            d = ev.get("diff")
            if d is None:
                d = ev.get("patch")
            if isinstance(d, dict):
                d = d.get("text") or d.get("diff") or ""
            if d:
                p = str(ev.get("path") or ev.get("file") or "").strip()
                _add(p, d)
    return out


def _diff_stats_from_state(state, diffs=None):
    files_map = _state_files_map(state)
    if files_map:
        add = sum(_as_int(v.get("add")) for v in files_map.values())
        dele = sum(_as_int(v.get("del")) for v in files_map.values())
        return len(files_map), add, dele
    if diffs is None:
        diffs = collect_state_diffs(state)
    parsed_map = {}
    for ent in diffs or []:
        p = str(ent.get("path") or "?").strip()
        cur = parsed_map.setdefault(p, {"add": 0, "del": 0})
        cur["add"] += _as_int(ent.get("add"))
        cur["del"] += _as_int(ent.get("del"))
        if not (cur["add"] or cur["del"]):
            t = str(ent.get("diff") or "")
            pfiles = _parse_diff_files(t)
            if pfiles:
                cur["add"] += sum(_as_int(x.get("add")) for x in pfiles)
                cur["del"] += sum(_as_int(x.get("del")) for x in pfiles)
    if parsed_map:
        add = sum(v["add"] for v in parsed_map.values())
        dele = sum(v["del"] for v in parsed_map.values())
        return len(parsed_map), add, dele
    stats = state.get("diff_stats") if isinstance(state, dict) else None
    if isinstance(stats, dict) and _as_int(stats.get("files")):
        return (_as_int(stats.get("files")), _as_int(stats.get("add")),
                _as_int(stats.get("del", stats.get("removed", 0))))
    return 0, 0, 0


def diff_summary_line(state):
    """End-of-turn diff summary: 'N files changed +A -D' or ''."""
    try:
        if not isinstance(state, dict):
            return ""
        n, add, dele = _diff_stats_from_state(state)
        if n <= 0 and not add and not dele:
            return ""
        return "%d files changed +%d -%d" % (n, add, dele)
    except Exception:
        return ""


def _classify_diff_line(line):
    if line.startswith("+++ ") or line.startswith("--- ") or line.startswith("diff --git") \
            or line.startswith("Index:") or line.startswith("new file") \
            or line.startswith("deleted file") or line.startswith("rename "):
        return "header"
    if line.startswith("@@"):
        return "hunk"
    if line.startswith("+"):
        return "add"
    if line.startswith("-"):
        return "del"
    return "text"


def _diff_row_text(row):
    if isinstance(row, (tuple, list)) and row:
        return str(row[0])
    return str(row)


def _diff_row_style(row, text=None):
    t = _diff_row_text(row) if text is None else text
    if isinstance(row, (tuple, list)) and len(row) >= 2 and row[1]:
        return str(row[1])
    return _classify_diff_line(t)


def _diff_norm_rows(rows):
    out = []
    for r in rows or []:
        if isinstance(r, (tuple, list)):
            txt = str(r[0]) if r else ""
            sty = str(r[1]) if len(r) >= 2 and r[1] else _classify_diff_line(txt)
            out.append((txt, sty))
        else:
            txt = str(r)
            out.append((txt, _classify_diff_line(txt)))
    return out


def _diff_unquote_path(text):
    """Decode Git C-style quoted paths (e.g. "b/my file\303\251.txt") to plain text."""
    t = str(text or "").split("\t")[0].strip()
    if len(t) >= 2 and t[0] == '"' and t[-1] == '"':
        inner = t[1:-1]
        try:
            dec = bytes(inner, "utf-8").decode("unicode_escape")
            try:
                return dec.encode("latin-1").decode("utf-8")
            except Exception:
                return dec
        except Exception:
            return inner
    return t


def _diff_unescape_git(raw):
    """Unescape Git C-style quoted path content (octal bytes, tabs, quotes, backslashes)."""
    out = []
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if c == "\\" and i + 1 < n:
            d = raw[i + 1]
            if d in "01234567":
                j = i + 1
                cnt = 0
                val = 0
                while j < n and cnt < 3 and raw[j] in "01234567":
                    val = val * 8 + int(raw[j])
                    j += 1
                    cnt += 1
                out.append(chr(val))
                i = j
                continue
            mapping = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f",
                       "v": "\v", "a": "\a", '"': '"', "\\": "\\"}
            out.append(mapping.get(d, d))
            i += 2
            continue
        out.append(c)
        i += 1
    text = "".join(out)
    try:
        return text.encode("latin-1").decode("utf-8")
    except Exception:
        return text


def _diff_split_quoted(spec):
    """Parse one optional Git-quoted path token from spec -> (decoded_path, remainder)."""
    spec = str(spec or "").lstrip()
    if not spec.startswith('"'):
        return spec.strip(), ""
    out = []
    i = 1
    n = len(spec)
    while i < n:
        c = spec[i]
        if c == "\\" and i + 1 < n:
            out.append(c)
            out.append(spec[i + 1])
            i += 2
            continue
        if c == '"':
            return _diff_unescape_git("".join(out)), spec[i + 1:]
        out.append(c)
        i += 1
    return _diff_unescape_git("".join(out)), ""


def _diff_strip_ab(path):
    if path.startswith("a/") or path.startswith("b/"):
        return path[2:]
    return path


def _diff_path_from_plus(text):
    spec = text[4:] if text.startswith("+++ ") else text
    spec = str(spec or "").strip()
    if spec.startswith('"'):
        p, _rest = _diff_split_quoted(spec)
    else:
        p = spec.split("\t", 1)[0].rstrip()
    return _diff_strip_ab(p)


def _diff_path_from_minus(text):
    spec = text[4:] if text.startswith("--- ") else text
    spec = str(spec or "").strip()
    if spec.startswith('"'):
        p, _rest = _diff_split_quoted(spec)
    else:
        p = spec.split("\t", 1)[0].rstrip()
    return _diff_strip_ab(p)


def _diff_git_header_path(text):
    t = str(text or "")
    rest = t[len("diff --git "):].strip() if t.startswith("diff --git ") else t.strip()
    if rest.startswith('"'):
        p1, rem = _diff_split_quoted(rest)
        rem = rem.lstrip()
        if rem.startswith('"'):
            p2, _r2 = _diff_split_quoted(rem)
        else:
            p2 = rem.strip()
        cand = _diff_strip_ab(p2) if p2 else _diff_strip_ab(p1)
        if cand:
            return cand
    m = re.match(r"^a/(.+) b/(.+)$", rest)
    if m:
        return m.group(2)
    parts = rest.split()
    path = parts[-1] if len(parts) >= 4 else ""
    path = _diff_strip_ab(path)
    return path or "?"


def _diff_section_name_from_text(text):
    t = str(text or "")
    if t.startswith("diff --git "):
        return _diff_git_header_path(t)
    if t.startswith("+++ "):
        pp = _diff_path_from_plus(t)
        if pp and pp != "/dev/null":
            return pp
    return ""


class _DiffSection(dict):
    """Dict summary for a diff file section; also compares like its name."""

    def __eq__(self, other):
        if isinstance(other, str):
            return str(self.get("name") or self.get("path") or "") == other
        if isinstance(other, dict) and "path" not in other:
            return all(self.get(k) == v for k, v in other.items())
        return dict.__eq__(self, other)

    def __ne__(self, other):
        res = self.__eq__(other)
        if res is NotImplemented:
            return res
        return not res

    __hash__ = None


def diff_file_sections(rows):
    """Split unified diff rows into per-file sections.

    Accepts list of (text, style) or strings.  Returns list of
    {"name", "path", "start", "end", "add", "del"}; end is exclusive and
    header lines belong to the section.  Empty rows or rows without diff
    headers -> [].
    """
    if isinstance(rows, str):
        rows = rows.splitlines()
    else:
        try:
            rows = list(rows or [])
        except Exception:
            rows = []
    if not rows:
        return []
    texts = [_diff_row_text(r) for r in rows]
    starts = []
    i = 0
    n = len(texts)
    while i < n:
        t = texts[i]
        if t.startswith("diff --git "):
            name = _diff_section_name_from_text(t)
            if name and not (starts and starts[-1][1] == name):
                starts.append((i, name))
            i += 1
            continue
        if t.startswith("--- ") and i + 1 < n and texts[i + 1].startswith("+++ "):
            nxt = texts[i + 1]
            name = _diff_path_from_plus(nxt)
            if not name or name == "/dev/null":
                name = _diff_path_from_minus(t)
            if name and not (starts and starts[-1][1] == name):
                starts.append((i, name))
            i += 2
            continue
        if t.startswith("+++ "):
            name = _diff_section_name_from_text(t)
            if name and not (starts and starts[-1][1] == name):
                starts.append((i, name))
        i += 1

    def _count_range(st, en):
        add = dele = 0
        for j in range(st, en):
            txt = texts[j]
            sty = _diff_row_style(rows[j], txt)
            if txt.startswith("+++ ") or txt.startswith("--- "):
                continue
            if sty == "add":
                add += 1
            elif sty == "del":
                dele += 1
        return add, dele

    if not starts:
        return []
    out = []
    for k, (st, path) in enumerate(starts):
        en = starts[k + 1][0] if k + 1 < len(starts) else len(rows)
        add, dele = _count_range(st, en)
        out.append(_DiffSection({"name": path, "path": path, "start": st,
                                 "end": en, "add": add, "del": dele}))
    return out


def diff_file_names(rows):
    """Return just the file names/section labels for diff rows."""
    out = []
    for sec in diff_file_sections(rows):
        if isinstance(sec, dict):
            out.append(str(sec.get("name") or sec.get("path") or ""))
    return out


def filter_diff_rows_for_file(rows, sections, idx):
    """Bounds-safe slice of diff rows for section idx; invalid -> []."""
    try:
        if isinstance(rows, str):
            rows = rows.splitlines()
        else:
            rows = list(rows or [])
    except Exception:
        return []
    if not rows or not isinstance(sections, (list, tuple)) or not sections:
        return []
    try:
        i = int(idx)
    except Exception:
        return []
    if i < 0 or i >= len(sections):
        return []
    sec = sections[i] if isinstance(sections[i], dict) else {}
    n = len(rows)
    try:
        st = int(sec.get("start", 0))
        en = int(sec.get("end", n))
    except Exception:
        return []
    st = max(0, min(n, st))
    en = max(st, min(n, en))
    return rows[st:en]


def filter_diff_view(rows, idx=0):
    """Normalize diff rows and return only the selected file section."""
    norm = _diff_norm_rows(rows)
    secs = diff_file_sections(norm)
    if not secs:
        return norm
    try:
        i = int(idx)
    except Exception:
        i = 0
    i = max(0, min(len(secs) - 1, i))
    return filter_diff_rows_for_file(norm, secs, i)


def diff_title(sections, idx=0):
    """Overlay title with current file position/title and +add/-del counts."""
    secs = list(sections or [])
    if not secs:
        return "Diff pregled"
    try:
        i = int(idx)
    except Exception:
        i = 0
    i = max(0, min(len(secs) - 1, i))
    sec = secs[i] if isinstance(secs[i], dict) else {}
    name = sec.get("name") or sec.get("path") or "?"
    return "Diff pregled: %d/%d %s (+%d -%d)" % (
        i + 1, len(secs), name,
        _as_int(sec.get("add", 0)), _as_int(sec.get("del", 0)))


def diff_view_lines(state):
    """Overlay rows [(text, style_kind)]: file list + unified diff lines.

    Accepts a turn state dict or a raw unified diff string (safe for empty/bad).
    """
    rows = []
    try:
        if isinstance(state, str):
            if not state.strip():
                return []
            for ln in state.splitlines():
                clean = _scrub_secrets(ln)
                rows.append((clean, _classify_diff_line(clean)))
            return rows
        if not isinstance(state, dict):
            return []
        files_map = _state_files_map(state)
        diffs = collect_state_diffs(state)
        n, add, dele = _diff_stats_from_state(state, diffs)
        rows.append(("Diff: %d files changed +%d -%d" % (n, add, dele), "header"))
        for path in sorted(files_map):
            m = files_map[path]
            rows.append(("  %s +%d -%d" % (path, _as_int(m.get("add")),
                                           _as_int(m.get("del"))), "file"))
        if diffs:
            for ent in diffs:
                p = str(ent.get("path") or "")
                if p and p not in files_map:
                    rows.append(("  %s +%d -%d" % (p, _as_int(ent.get("add")),
                                                   _as_int(ent.get("del"))), "file"))
            for ent in diffs:
                txt = str(ent.get("diff") or "")
                if not txt:
                    continue
                for ln in txt.splitlines():
                    clean = _scrub_secrets(ln)
                    rows.append((clean, _classify_diff_line(clean)))
        elif files_map:
            rows.append(("  (nema diff teksta u stanju)", "dim"))
        elif n <= 0:
            rows.append(("nema promjena", "dim"))
    except Exception:
        if not rows:
            rows = [("nema promjena", "dim")]
    return rows


# aliases (kept simple/stable for callers)
format_diff_lines = diff_view_lines
diff_lines = diff_view_lines
format_diff_view = diff_view_lines
render_diff_view = diff_view_lines
diff_viewer_lines = diff_view_lines


def _expand_diag_list(items):
    out = []
    for e in items or []:
        if isinstance(e, dict) and isinstance(e.get("items"), list) and e["items"] \
                and not any(k in e for k in ("message", "msg", "text", "line")):
            out.extend(_diag_entries_from_raw(e, str(e.get("file") or e.get("path") or "")))
        else:
            out.append(e)
    return out


def _state_diags(state):
    if not isinstance(state, dict):
        return []
    for k in ("diagnostics", "diag", "diags"):
        v = state.get(k)
        if isinstance(v, list):
            if v:
                return _expand_diag_list(v)
        elif v:
            return _expand_diag_list([v])
    # fallback: diag events stored in events
    out = []
    evs = state.get("events")
    if isinstance(evs, list):
        for ev in evs:
            if isinstance(ev, dict) and _norm_event_type(ev) == "diag":
                out.extend(_diag_event_entries(ev))
    return out


def _diag_severity(e):
    if not isinstance(e, dict):
        return "error"
    sev = str(e.get("severity") or e.get("sev") or e.get("level") or "").lower()
    if "warn" in sev:
        return "warning"
    if "err" in sev or "fatal" in sev or sev in ("critical", "crit"):
        return "error"
    if sev in ("info", "hint", "note", "information"):
        return "info"
    if e.get("severity") is None and (e.get("warnings") is not None
                                       or e.get("errors") is not None):
        if _as_int(e.get("errors")) > 0:
            return "error"
        if _as_int(e.get("warnings")) > 0:
            return "warning"
    return "error"


def diag_counts(state_or_diags):
    """Return {'errors','warnings','info','total'} (accepts state or list)."""
    if isinstance(state_or_diags, dict):
        diags = _state_diags(state_or_diags)
    elif isinstance(state_or_diags, list):
        diags = state_or_diags
    else:
        diags = []
    errors = warnings = info = 0
    for e in diags:
        if isinstance(e, dict):
            sev = _diag_severity(e)
            if sev == "info":
                info += 1
                continue
            if sev == "warning":
                warnings += 1
                continue
            err_n = _as_int(e.get("errors")) if e.get("errors") is not None else 0
            warn_n = _as_int(e.get("warnings")) if e.get("warnings") is not None else 0
            if e.get("severity") is None and e.get("sev") is None and e.get("level") is None \
                    and err_n == 0 and warn_n > 0:
                warnings += warn_n
            else:
                errors += max(1, err_n)
                if warn_n > 0 and e.get("severity") is not None:
                    warnings += warn_n
        elif str(e or "").strip():
            errors += 1
    return {"errors": errors, "warnings": warnings, "info": info,
            "total": len(diags)}


def _diag_item_line(e):
    if not isinstance(e, dict):
        return _one_line(e, 200)
    f = str(e.get("file") or e.get("path") or "").strip()
    ln = e.get("line")
    col = e.get("col")
    msg = e.get("message")
    if msg is None:
        msg = e.get("msg")
    if msg is None:
        msg = e.get("text")
    if msg is None:
        msg = ""
    loc = f or "?"
    if ln is not None:
        loc += ":%s" % ln
        if col is not None:
            loc += ":%s" % col
    sev = _diag_severity(e)
    mark = "!" if sev == "error" else ("?" if sev == "warning" else "i")
    body = _one_line(msg, 180)
    if body:
        return "%s %s: %s" % (mark, loc, body)
    return "%s %s" % (mark, loc)


def _state_last_test(state):
    if not isinstance(state, dict):
        return None
    for k in ("last_test", "test", "tests", "test_summary"):
        v = state.get(k)
        if isinstance(v, dict) and v:
            return v
        if isinstance(v, str) and v.strip():
            return _parse_test_summary(v) or {"ok": None, "raw": v}
    return None


def _test_status_line(t):
    if not isinstance(t, dict):
        return ""
    ok = t.get("ok")
    passed = _as_int(t.get("passed", 0))
    failed = _as_int(t.get("failed", _as_int(t.get("failures", 0))))
    errors = _as_int(t.get("errors", 0))
    if ok is None:
        st = str(t.get("status") or t.get("state") or t.get("result") or "").strip().lower()
        if st in ("fail", "failed", "error", "errored", "red"):
            ok = False
        elif st in ("pass", "passed", "ok", "success", "green"):
            ok = True
    if ok is None:
        if failed or errors:
            ok = False
        elif passed:
            ok = True
    if ok is True:
        mark, word = "✓", "PASS"
    elif ok is False:
        mark, word = "✕", "FAIL"
    else:
        mark, word = "•", "TEST"
    line = "%s Tests: %s %d passed, %d failed" % (mark, word, passed, failed)
    if errors:
        line += ", %d errors" % errors
    tool = str(t.get("tool") or "").strip()
    if tool:
        line += " (%s)" % tool
    return line


def _test_tail_lines(t):
    if not isinstance(t, dict):
        return []
    out = []
    for k in ("failed_tests", "error_lines"):
        v = t.get(k)
        if isinstance(v, list):
            out.extend(str(x) for x in v if str(x or "").strip())
    tail = t.get("tail")
    if tail is None:
        tail = t.get("output")
    if tail is None:
        tail = t.get("raw")
    if tail is None:
        tail = t.get("text")
    if tail:
        tl = str(tail).splitlines()
        out.extend(tl[-8:])
    return out[:20]


def diag_lines(state):
    """Diagnostics/test panel rows (plain strings)."""
    try:
        diags = _state_diags(state)
        cnt = diag_counts(diags)
        rows = ["Diagnostics: %d errors, %d warnings"
                % (cnt["errors"], cnt["warnings"])]
        if not diags:
            rows.append("no diagnostics")
        else:
            for e in diags[:50]:
                rows.append("  " + _one_line(_diag_item_line(e), 220))
        t = _state_last_test(state)
        if t:
            rows.append(_test_status_line(t))
            for ln in _test_tail_lines(t):
                rows.append("  " + _one_line(ln, 220))
        else:
            rows.append("Tests: no test results")
        return rows
    except Exception:
        return ["Diagnostics: 0 errors, 0 warnings", "no diagnostics"]


def diag_view_lines(state):
    """Diagnostics panel rows [(text, style_kind)]."""
    rows = []
    try:
        diags = _state_diags(state)
        cnt = diag_counts(diags)
        rows.append(("Diagnostics: %d errors, %d warnings"
                     % (cnt["errors"], cnt["warnings"]), "header"))
        if not diags:
            rows.append(("no diagnostics", "dim"))
        else:
            for e in diags[:50]:
                sev = _diag_severity(e)
                rows.append(("  " + _one_line(_diag_item_line(e), 220),
                             "del" if sev == "error" else
                             ("hunk" if sev == "warning" else "text")))
        t = _state_last_test(state)
        if t:
            ok = t.get("ok")
            rows.append((_test_status_line(t),
                         "add" if ok is True else
                         ("del" if ok is False else "header")))
            for ln in _test_tail_lines(t):
                rows.append(("  " + _one_line(ln, 220), "dim"))
        else:
            rows.append(("Tests: no test results", "dim"))
    except Exception:
        if not rows:
            rows = [("no diagnostics", "dim")]
    return rows


def build_diag_lines(state):
    return diag_lines(state)


diagnostics_lines = diag_lines
format_diag_panel = diag_lines
diag_panel_lines = diag_lines
render_diag_panel = diag_lines
format_diagnostics = diag_lines


def format_tool_cards(state, expanded_tools=None):
    """One-line tool cards from turn state (pure, never raises)."""
    try:
        if not isinstance(state, dict):
            return []
        return [str(b.get("text") or "") for b in
                _tool_card_blocks(state, expanded_tools=expanded_tools)]
    except Exception:
        return []


tool_card_lines = format_tool_cards
render_tool_cards = format_tool_cards
tool_cards = format_tool_cards


def format_reasoning(state, expanded=None):
    """Reasoning block lines honoring state['reasoning_expanded'] (pure)."""
    try:
        if not isinstance(state, dict):
            return []
        st = state if expanded is None else dict(state)
        if expanded is not None:
            st["reasoning_expanded"] = bool(expanded)
        out = []
        for b in render_turn_blocks(st):
            if b.get("kind") == "reasoning":
                out.extend(str(b.get("text") or "").splitlines() or [""])
        return out
    except Exception:
        return []


reasoning_lines = format_reasoning
render_reasoning = format_reasoning


def format_diff_summary(state):
    """Per-file diff stats + end-of-turn summary lines (pure)."""
    rows = []
    try:
        if isinstance(state, dict):
            files_map = _state_files_map(state)
            for path in sorted(files_map):
                m = files_map[path]
                rows.append("%s +%d -%d" % (path, _as_int(m.get("add")),
                                            _as_int(m.get("del"))))
            ds = diff_summary_line(state)
            if ds:
                rows.append(ds)
        if not rows:
            rows.append("no changes")
    except Exception:
        return ["no changes"]
    return rows


diff_summary_lines = format_diff_summary
render_diff_summary = format_diff_summary


def render_turn_blocks(state, expanded_tools=None, reasoning_expanded=False):
    """Build structured transcript blocks for one turn state (pure, never raises)."""
    blocks = []
    try:
        if not isinstance(state, dict):
            return blocks
        # reasoning (collapsed by default; full text kept in state)
        reasoning = str(state.get("reasoning") or "")
        if reasoning.strip():
            rlines = reasoning.splitlines() or [reasoning]
            n = len(rlines)
            expanded = bool(reasoning_expanded) or bool(state.get("reasoning_expanded"))
            if expanded:
                blocks.append({"kind": "reasoning",
                               "text": "▾ Thinking… (%d lines)" % n})
                for ln in rlines[:400]:
                    blocks.append({"kind": "reasoning",
                                   "text": "  " + _scrub_secrets(ln)})
            else:
                blocks.append({"kind": "reasoning",
                               "text": "▸ Thinking… (%d lines)" % n})
        # plan metadata
        plan = state.get("plan")
        if isinstance(plan, dict):
            parts = []
            if str(plan.get("plan_id") or "").strip():
                parts.append(str(plan.get("plan_id")))
            if str(plan.get("mode") or "").strip():
                parts.append("mode=" + str(plan.get("mode")))
            if str(plan.get("plan_path") or "").strip():
                parts.append(str(plan.get("plan_path")))
            if parts:
                blocks.append({"kind": "plan",
                               "text": "[plan] " + _one_line(" · ".join(parts), 220)})
        # tool cards
        blocks.extend(_tool_card_blocks(state, expanded_tools=expanded_tools))
        # pending edits
        pending = state.get("pending")
        if isinstance(pending, list):
            for p in pending[:20]:
                if isinstance(p, dict):
                    label = p.get("path") or p.get("file") or p.get("id") or "edit"
                else:
                    label = p
                blocks.append({"kind": "pending",
                               "text": "[pending] " + truncate(_scrub_secrets(label), 160)})
        # diff summary line
        ds = diff_summary_line(state)
        if ds:
            blocks.append({"kind": "diff", "text": ds})
        # diagnostics summary + first items
        diags = _state_diags(state)
        if diags:
            cnt = diag_counts(diags)
            blocks.append({
                "kind": "diag",
                "text": "⚠ diagnostics: %d errors, %d warnings (/diag)"
                        % (cnt["errors"], cnt["warnings"]),
            })
            for e in diags[:3]:
                blocks.append({"kind": "diag",
                               "text": "  " + _one_line(_diag_item_line(e), 180)})
        # test summary
        t = _state_last_test(state)
        if t:
            blocks.append({"kind": "test", "text": _test_status_line(t)})
            for ln in _test_tail_lines(t)[:2]:
                blocks.append({"kind": "test",
                               "text": "  " + _one_line(ln, 180)})
        # assistant text (final or streaming) — never render raw secrets
        say = _scrub_secrets(str(state.get("say") or state.get("text") or ""))
        if say.strip():
            blocks.append({"kind": "assistant", "text": say})
    except Exception:
        return blocks
    return blocks


def format_state_lines(state, expanded_tools=None, reasoning_expanded=False):
    """Flatten turn state blocks to [(line, kind)] (pure, never raises)."""
    out = []
    try:
        for b in render_turn_blocks(state, expanded_tools=expanded_tools,
                                    reasoning_expanded=reasoning_expanded):
            kind = str(b.get("kind") or "text")
            text = str(b.get("text") or "")
            for ln in text.splitlines() or [""]:
                out.append((ln, kind))
    except Exception:
        pass
    return out


def _scrub_error(msg, token=""):
    s = str(msg or "")
    if token:
        try:
            s = s.replace(str(token), "***")
        except Exception:
            pass
    return s[:400]


def _stream_error_result(state, err, status=None):
    err = _scrub_error(err)
    if isinstance(state, dict):
        state["error"] = err
    out = {"ok": False, "state": state, "final": "", "error": err}
    if status:
        out["status"] = status
    return out


def _read_json_body(raw):
    try:
        if isinstance(raw, (bytes, bytearray)):
            raw = bytes(raw).decode("utf-8", "replace")
        return json.loads(str(raw or "").strip() or "{}")
    except Exception:
        return None


def stream_chat_events(prompt, sid, model=None, agent_mode="build",
                       token="", base="", timeout=600.0, on_event=None,
                       max_steps=None, files=None):
    """Single POST /chat_stream -> {ok, state, final, error?}.

    Never auto-resubmits the prompt; HTTP 4xx/429 and pre-SSE JSON errors
    return an error dict. Token is only sent in X-Token header and never
    logged or included in errors.
    """
    state = new_turn_state()
    base = base or os.environ.get("GAMA_HARNESS_URL") or DEFAULT_BASE
    ok_b, err_b = validate_base_url(base)
    if not ok_b:
        return _stream_error_result(state, err_b)
    payload = {
        "text": prompt,
        "sid": sid,
        "mode": "plan" if str(agent_mode or "").strip().lower() == "plan" else "act",
    }
    if model:
        payload["model"] = model
    if max_steps is not None:
        payload["max_steps"] = _as_int(max_steps, 0) or max_steps
    if files:
        try:
            file_list = [str(f) for f in files if str(f or "").strip()] if not isinstance(files, str) else [files]
        except Exception:
            file_list = [str(files)]
        if file_list:
            payload["files"] = file_list
    url = str(base).rstrip("/") + "/chat_stream"
    headers = {
        "X-Token": token or "",
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }
    try:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        resp = _stream_open(req, base, timeout)
    except urllib.error.HTTPError as e:
        status = getattr(e, "code", 0) or 0
        raw = ""
        try:
            raw = e.read(MAX_TEXT) if hasattr(e, "read") else ""
        except Exception:
            raw = ""
        obj = _read_json_body(raw)
        msg = ""
        if isinstance(obj, dict):
            msg = str(obj.get("err") or obj.get("error") or obj.get("say") or "")
        if not msg:
            try:
                raw_txt = bytes(raw).decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw or "")
            except Exception:
                raw_txt = ""
            msg = str(getattr(e, "reason", "") or raw_txt or ("HTTP %s" % status))
        return _stream_error_result(state, _scrub_error(msg, token), status=status)
    except Exception as e:
        return _stream_error_result(state, _scrub_error(str(e), token))

    err = ""
    events_count = 0
    parser = SSEBlockParser()
    deduper = SSEEventDeduper()

    def process_blocks(blocks):
        nonlocal err, events_count
        for block in blocks or []:
            ev = _sse_block_to_event(block)
            if ev is None:
                continue
            if not deduper.accept(ev):
                continue
            events_count += 1
            try:
                if on_event is not None:
                    on_event(ev)
            except Exception:
                pass
            try:
                reduce_turn_event(state, ev)
            except Exception:
                pass

    try:
        status = getattr(resp, "status", None)
        if status is None:
            status = getattr(resp, "code", 200)
        ctype = ""
        hdrs = getattr(resp, "headers", None)
        if hdrs is not None:
            try:
                ctype = hdrs.get("Content-Type") or hdrs.get("content-type") or ""
            except Exception:
                ctype = ""
        if status is not None and _as_int(status, 200) >= 400:
            raw = ""
            try:
                raw = resp.read(MAX_TEXT)
            except Exception:
                raw = ""
            obj = _read_json_body(raw)
            msg = ""
            if isinstance(obj, dict):
                msg = str(obj.get("err") or obj.get("error") or obj.get("say") or "")
            if not msg:
                msg = "HTTP %s" % status
            return _stream_error_result(state, _scrub_error(msg, token), status=_as_int(status, 0))
        if ctype and "text/event-stream" not in str(ctype).lower():
            raw = ""
            try:
                raw = resp.read(MAX_TEXT)
            except Exception:
                raw = ""
            obj = _read_json_body(raw)
            if isinstance(obj, dict):
                if obj.get("ok") is False or obj.get("err") or obj.get("error"):
                    msg = obj.get("err") or obj.get("error") or obj.get("say") or "stream error"
                    return _stream_error_result(state, _scrub_error(msg, token), status=_as_int(status, 0) or None)
                say = obj.get("say") or obj.get("answer") or obj.get("text")
                if say:
                    state["say"] = str(say)
                    state["text"] = str(say)
                    state["done"] = True
                    finalize_turn_state(state)
                    return {"ok": bool(obj.get("ok", True)), "state": state,
                            "final": str(say)}
            return _stream_error_result(
                state, _scrub_error("non-sse HTTP %s" % status, token),
                status=_as_int(status, 0) or None)
        if hasattr(resp, "read1"):
            while True:
                try:
                    chunk = resp.read1(4096)
                except TypeError:
                    chunk = resp.read(4096)
                if not chunk:
                    break
                process_blocks(parser.feed(chunk))
        elif hasattr(resp, "iter_lines"):
            try:
                iterator = resp.iter_lines()
            except TypeError:
                iterator = resp.iter_lines(decode_unicode=True)
            for line in iterator:
                if isinstance(line, (bytes, bytearray)):
                    process_blocks(parser.feed(bytes(line) + b"\n"))
                else:
                    process_blocks(parser.feed(str(line) + "\n"))
        else:
            while True:
                chunk = resp.read(4096)
                if not chunk:
                    break
                process_blocks(parser.feed(chunk))
        process_blocks(parser.flush())
    except urllib.error.HTTPError as e:
        status = getattr(e, "code", 0) or 0
        raw = ""
        try:
            raw = e.read(MAX_TEXT) if hasattr(e, "read") else ""
        except Exception:
            raw = ""
        obj = _read_json_body(raw)
        msg = ""
        if isinstance(obj, dict):
            msg = str(obj.get("err") or obj.get("error") or "")
        if not msg:
            msg = str(getattr(e, "reason", "") or ("HTTP %s" % status))
        err = _scrub_error(msg, token)
    except Exception as e:
        err = _scrub_error("read: %s" % str(e), token)
    finally:
        try:
            resp.close()
        except Exception:
            pass

    finalize_turn_state(state)
    final = str(state.get("say") or state.get("text") or "")
    if not err and state.get("error"):
        err = str(state.get("error"))
    if not err and events_count == 0:
        err = "sse bez dogadjaja"
    if err:
        state["error"] = str(err)
        return {"ok": False, "state": state, "final": final, "error": str(err)}
    ok = bool(state.get("done")) or bool(final)
    if ok:
        return {"ok": True, "state": state, "final": final}
    err = "stream bez odgovora"
    state["error"] = err
    return {"ok": False, "state": state, "final": final, "error": err}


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


def run_prompt(prompt, model=None, token="", base=DEFAULT_BASE, sid=None):
    _sid = str(sid).strip() if sid is not None else ""
    if not _sid:
        _sid = "tui-%d" % int(time.time())
    r = chat(prompt, _sid, model=model, token=token, base=base)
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



def state_dir():
    """XDG state dir for TUI (GAMA_TUI_STATE_DIR > XDG_STATE_HOME > ~/.local/state)."""
    env = os.environ.get("GAMA_TUI_STATE_DIR")
    if env:
        return env
    xdg = os.environ.get("XDG_STATE_HOME")
    if xdg:
        base = xdg
    else:
        base = os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "gama", "tui")


def sids_path():
    """Path to local session index (GAMA_TUI_SIDS > state_dir/sessions.json)."""
    env = os.environ.get("GAMA_TUI_SIDS")
    if env:
        return env
    return os.path.join(state_dir(), "sessions.json")


def _write_sids_to(store, path):
    tmp = ""
    try:
        p = str(path or "").strip()
        if not p:
            return False
        d = os.path.dirname(p) or "."
        os.makedirs(d, mode=0o700, exist_ok=True)
        try:
            os.chmod(d, 0o700)
        except Exception:
            pass
        tmp = "%s.tmp.%d.%d" % (p, os.getpid(), int(time.time() * 1000000))
        data = json.dumps(store, ensure_ascii=False)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(data)
                try:
                    f.flush()
                    os.fsync(f.fileno())
                except Exception:
                    pass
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
        if tmp:
            try:
                os.unlink(tmp)
            except Exception:
                pass
        return False


def _read_sids():
    """Local session index (dict sid -> {ts,log}); migrates legacy /tmp index once."""
    try:
        p = sids_path()
    except Exception:
        p = SIDS_FILE
    if p and os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}
    legacy = globals().get("SIDS_FILE") or "/tmp/gama_tui_sids.json"
    if legacy and os.path.exists(legacy):
        try:
            with open(legacy, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                try:
                    _write_sids_to(d, p)
                except Exception:
                    pass
                return d
        except Exception:
            pass
    return {}


def _write_sids(store):
    try:
        return _write_sids_to(store, sids_path())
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


def _session_ts_key(rec, keys=("ts", "updated_at", "last_ts", "mtime")):
    """Return first numeric timestamp found in rec/keys, or None."""
    if isinstance(rec, dict):
        for k in keys:
            if k in rec and rec.get(k) is not None:
                try:
                    return float(rec.get(k))
                except Exception:
                    continue
    elif isinstance(rec, (int, float)):
        try:
            return float(rec)
        except Exception:
            return None
    return None


def latest_session_sid(token="", base=DEFAULT_BASE):
    """Return most recent session sid from server, falling back to local index. Never raises."""
    try:
        r = list_sessions(token, base)
        items = r.get("items") if isinstance(r, dict) else None
        if isinstance(items, list):
            cands = []
            for it in items:
                if not isinstance(it, dict):
                    continue
                s = str(it.get("sid") or "").strip()
                if s:
                    cands.append((s, _session_ts_key(it)))
            if cands:
                timed = [c for c in cands if c[1] is not None]
                if timed:
                    best = max(timed, key=lambda c: c[1])
                    return best[0]
                return cands[0][0]
    except Exception:
        pass
    try:
        store = _read_sids()
        rows = []
        if isinstance(store, dict):
            for s, rec in store.items():
                s = str(s or "").strip()
                if not s:
                    continue
                v = _session_ts_key(rec, ("ts", "updated_at", "updated", "last_ts"))
                rows.append((s, v if v is not None else 0.0))
        if rows:
            rows.sort(key=lambda c: c[1], reverse=True)
            return rows[0][0]
    except Exception:
        pass
    return ""


def resolve_cli_session(continue_flag, session_arg, token="", base=DEFAULT_BASE,
                        local_sid=""):
    """Resolve explicit --session first, else --continue -> latest session.

    Returns (sid, err); err is non-empty only when --continue found no session.
    """
    try:
        s = str(session_arg or "").strip()
        if s:
            return (s, "")
        if continue_flag:
            sid = ""
            try:
                sid = latest_session_sid(token, base)
            except Exception:
                sid = ""
            if not sid:
                sid = str(local_sid or "").strip()
            if sid:
                return (str(sid).strip(), "")
            return ("", "greska: nema prethodne sesije za nastavak (--continue)")
    except Exception:
        return ("", "greska: nema prethodne sesije za nastavak (--continue)")
    return ("", "")


def session_history(sid, token="", base=DEFAULT_BASE):
    """GET /session?sid=... -> {ok, msgs:[{role,content}], err, + session meta}."""
    q = urllib.parse.urlencode({"sid": str(sid or "")})
    r = _http("GET", "/session?" + q, token=token, base=base, timeout=15)
    d = r.get("data") if isinstance(r.get("data"), dict) else {}
    msgs = d.get("msgs")
    if not isinstance(msgs, list):
        msgs = []
    out = {"ok": bool(r.get("ok")), "msgs": msgs,
           "status": r.get("status"), "err": r.get("err")}
    if isinstance(d, dict):
        for k in ("pending_edits", "active", "live", "name", "model_override",
                  "worktree", "subagent", "rewind"):
            if k in d:
                out[k] = d.get(k)
    return out


def _hist_steps_lines(steps, limit=30):
    """Render persisted tool steps as tool-card lines (pure, safe)."""
    out = []
    if not isinstance(steps, list):
        return out
    for st in steps[:limit]:
        if isinstance(st, str):
            if st.strip():
                out.append("✓ " + st.strip()[:120])
            continue
        if not isinstance(st, dict):
            continue
        name = str(st.get("tool") or st.get("name") or st.get("action") or "tool")
        ok = st.get("ok")
        mark = "✓" if ok is True or (ok is None and not st.get("err")) else "✕"
        bits = [mark, name]
        ms = st.get("ms")
        if ms is None:
            ms = st.get("elapsed_ms")
        if isinstance(ms, (int, float)) and not isinstance(ms, bool):
            bits.append(_fmt_tool_ms(ms))
        prev = st.get("preview") or st.get("cmd") or st.get("path") or st.get("args")
        if isinstance(prev, dict):
            try:
                prev = json.dumps(prev, ensure_ascii=False)
            except Exception:
                prev = str(prev)
        if prev:
            bits.append(_one_line(str(prev), 120))
        out.append(" ".join(bits))
    return out


def _receipts_summary_lines(msg):
    """Summarize persisted receipts/model of one assistant message."""
    if not isinstance(msg, dict):
        return []
    recs = msg.get("receipts")
    recs = [r for r in recs if isinstance(r, dict)] if isinstance(recs, list) else []
    model = str(msg.get("model") or "").strip()
    tokens = 0
    cost = 0.0
    has_tok = False
    has_cost = False
    for r in recs:
        if r.get("model"):
            model = str(r.get("model"))
        u = r.get("usage") if isinstance(r.get("usage"), dict) else {}
        for k in ("total_tokens", "tokens"):
            if isinstance(u.get(k), (int, float)) and not isinstance(u.get(k), bool):
                tokens += int(u.get(k)); has_tok = True; break
        else:
            p = u.get("prompt_tokens", u.get("input_tokens"))
            c = u.get("completion_tokens", u.get("output_tokens"))
            if isinstance(p, (int, float)) or isinstance(c, (int, float)):
                tokens += int(p or 0) + int(c or 0); has_tok = True
        for k in ("total_tokens", "tokens"):
            if not u and isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool):
                tokens += int(r.get(k)); has_tok = True; break
        cc = r.get("cost_usd")
        if cc is None:
            cc = u.get("cost_usd") if u.get("cost_usd") is not None else u.get("cost")
        if isinstance(cc, (int, float)) and not isinstance(cc, bool):
            cost += float(cc); has_cost = True
    if not recs and not model:
        return []
    bits = []
    if has_tok:
        bits.append("tokens=%d" % tokens)
    if has_cost:
        bits.append("cost=$%.4f" % cost)
    if model:
        bits.append("model=%s" % model)
    if not bits:
        bits.append("receipts=%d" % len(recs))
    return ["[receipts] " + " ".join(bits)]


def _live_partial_text(live):
    """Extract partial text from /session live payload (dict/str)."""
    if live is None:
        return ""
    if isinstance(live, str):
        return live[:4000]
    if not isinstance(live, dict):
        return ""
    for k in ("text", "say", "partial", "output", "delta", "content"):
        v = live.get(k)
        if isinstance(v, str) and v.strip():
            return v[:4000]
    tool = live.get("tool") or live.get("name")
    status = live.get("status") or live.get("phase") or ""
    if tool or status:
        return ("tool=%s " % tool if tool else "") + str(status or "")
    return ""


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
    def __init__(self, token, base, model=None, theme=None, config=None, config_path_=None,
                 sid=None):
        import curses
        self.curses = curses
        self.token = token
        self.base = base
        self.model = model or ""
        _sid_in = str(sid).strip() if sid is not None else ""
        self.sid = _sid_in or new_sid()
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
        self.agent_mode = normalize_agent_mode(self.config.get("agent_mode")) or "build"
        self.pending_edits = []
        self.pending_preview = None
        self.preview_open = False
        self.preview_lines = []
        self.approvals_open = False
        self.approvals_idx = 0
        self.plan_id = ""
        self.plan_path = ""
        self._plan_card_key = None
        self._pending_seen = False
        self.session_name = ""
        self.model_override = ""
        self.live_partial = ""
        self.shell_busy = False
        self.last_shell_cmd = ""
        self.shell_output = []
        self.shell_rc = None
        self.shell_proc = None
        self.term_tid = ""
        self.last_search_query = ""
        self.search_hits = []
        self.last_export_path = ""
        self.ctx_pct = None
        self.cost = None
        self.turn_start = None
        self.elapsed_s = None
        self.turn_state = None
        self._turn_seen = set()
        self._turn_live = False
        self._committed_turn_id = None
        self._dirty = False
        self.blocks = []
        self.tools_expanded = False
        self.expanded_tools = set()
        self.reasoning_expanded = False
        self.diff_open = False
        self.diff_file_idx = 0
        self.diff_scroll = 0
        self._diff_viewport_rows = 0
        self.diag_open = False
        self.jobs_open = False
        self.jobs_detail = []
        self.jobs_detail_id = ""
        self.jobs_items = []
        self.jobs_idx = 0
        self.jobs_scroll = 0
        self.jobs_loading = False
        self.jobs_error = ""
        self.jobs_msg = ""
        self._last_stream_error = ""
        self.palette_open = False
        self.palette_idx = 0
        self.palette_filter = ""
        self.sessions_open = False
        self.sessions = []
        self.sessions_idx = 0
        self.help_open = False
        self.running = True
        self.attachments = []
        self.lang = normalize_lang(self.config.get("lang")) or "bs"
        self._pending_attach_files = None

    def _lang(self):
        return normalize_lang(getattr(self, "lang", "")) or "bs"

    def status_state(self):
        """Stanje za statusline (model | sid | ctx% | cost | elapsed | approvals | fleet)."""
        return {
            "model": getattr(self, "model", "") or "auto",
            "sid": getattr(self, "sid", ""),
            "ctx_pct": getattr(self, "ctx_pct", None),
            "cost": getattr(self, "cost", None),
            "elapsed_s": getattr(self, "elapsed_s", None),
            "approvals": getattr(self, "approvals_count", 0),
            "fleet": getattr(self, "status", ""),
            "permission_mode": getattr(self, "permission_mode", ""),
            "agent_mode": normalize_agent_mode(getattr(self, "agent_mode", "")) or "build",
            "attachments": [a.get("filename") for a in (getattr(self, "attachments", None) or [])
                            if isinstance(a, dict) and a.get("filename")],
        }

    def update_statusline(self, approvals=None, ctx_pct=None, cost=None):
        if approvals is not None:
            self.approvals_count = approvals
        if ctx_pct is not None:
            self.ctx_pct = ctx_pct
        if cost is not None:
            self.cost = cost
        if getattr(self, "turn_start", None) is not None:
            self.elapsed_s = max(0, int(time.time() - self.turn_start))
        return render_statusline(self.status_state(), "concise")

    def _persist_config(self):
        cfg = load_config(self._cfg_path)
        cfg["theme"] = normalize_theme(getattr(self, "theme", None)) or cfg.get("theme") or DEFAULT_THEME
        _kb = getattr(self, "keybinds", None)
        cfg["keybinds"] = dict(_kb) if isinstance(_kb, dict) else (cfg.get("keybinds") or dict(KEYBIND_DEFAULTS))
        cfg["notify"] = bool(getattr(self, "notify", DEFAULT_NOTIFY))
        am = normalize_agent_mode(getattr(self, "agent_mode", "build"))
        if am:
            cfg["agent_mode"] = am
        cfg["lang"] = normalize_lang(getattr(self, "lang", "")) or "bs"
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
            # additive diff/viewer pairs (green/red); ignored if terminal has no colors
            try:
                curses.init_pair(7, self._color("green"), -1)
                curses.init_pair(8, self._color("red"), -1)
            except Exception:
                pass
            if stdscr is not None:
                stdscr.bkgd(" ", curses.color_pair(1))
        except Exception:
            pass

    def add(self, text, kind="text"):
        lines = getattr(self, "lines", None)
        if not isinstance(lines, list):
            lines = []
            self.lines = lines
        blocks = getattr(self, "blocks", None)
        if not isinstance(blocks, list):
            blocks = []
            self.blocks = blocks
        if not blocks and lines:
            blocks.extend({"kind": "text", "text": ln} for ln in list(lines))
        raw = str(text)
        for ln in raw.splitlines() or [""]:
            lines.append(ln)
        self.lines = lines[-2000:]
        blocks.append({"kind": str(kind or "text"), "text": raw})
        if len(blocks) > 2000:
            del blocks[:-2000]
        self.blocks = blocks
        self.scroll = 0
        self._dirty = True

    def _expanded_tools_value(self):
        exp = getattr(self, "expanded_tools", None)
        if isinstance(exp, (set, list, tuple)) and len(exp) > 0:
            if bool(getattr(self, "tools_expanded", False)):
                return True
            return exp
        return bool(getattr(self, "tools_expanded", False))

    def _turn_is_live(self, state):
        if not isinstance(state, dict):
            return False
        if bool(getattr(self, "_turn_live", False)):
            return True
        return getattr(self, "_committed_turn_id", None) != id(state)

    def _flatten_blocks(self, blocks):
        out = []
        for b in blocks or []:
            if isinstance(b, dict):
                kind = str(b.get("kind") or "text")
                text = str(b.get("text") or "")
            else:
                kind = "text"
                text = str(b or "")
            for ln in text.splitlines() or [""]:
                out.append((ln, kind))
        return out

    def display_styled_lines(self):
        """Transcript lines with kind/style metadata -> [(text, kind)]."""
        styled = []
        blocks = getattr(self, "blocks", None)
        if isinstance(blocks, list) and blocks:
            styled.extend(self._flatten_blocks(blocks))
        else:
            for ln in getattr(self, "lines", None) or []:
                styled.append((str(ln), "text"))
        state = getattr(self, "turn_state", None)
        live = self._turn_is_live(state)
        stream_text = str(getattr(self, "stream_text", "") or "")
        if live:
            styled.extend(format_state_lines(
                state,
                expanded_tools=self._expanded_tools_value(),
                reasoning_expanded=bool(getattr(self, "reasoning_expanded", False)),
            ))
            if stream_text and not str(state.get("text") or "").strip():
                for ln in stream_text.splitlines() or [""]:
                    styled.append((ln, "assistant"))
        elif stream_text:
            for ln in stream_text.splitlines() or [""]:
                styled.append((ln, "assistant"))
        return styled[-2000:]

    def display_lines(self):
        return [ln for ln, _kind in self.display_styled_lines()]

    def _fmt_approvals(self, r):
        if not r.get("ok"):
            return _scrub_secrets(
                "[approvals] lista nije dostupna (%s) - unesi: approve <id> / deny <id>"
                % (r.get("err") or r.get("status")))
        items = r.get("items") or []
        if not items:
            return "[approvals] nema pending zahtjeva"
        out = ["[approvals] pending (max 10):"]
        for it in items[:10]:
            out.append("  %s | %s | %s" % (
                it.get("id"), it.get("tool"), _scrub_secrets(it.get("rule") or "")))
        return "\n".join(out)

    def _approval_command(self, action, aid):
        act = str(action).lower()
        r = approve_action(act, aid, self.sid, token=self.token, base=self.base)
        return _scrub_secrets("[approve] %s %s -> %s" % (
            act, aid, truncate(json.dumps(r, ensure_ascii=False), 800)))

    # ---- pending edits / approvals UI ----
    def refresh_pending_edits(self, silent=False):
        """GET /pending_edits for current sid; update pending list + approvals_count."""
        try:
            r = list_pending_edits(getattr(self, "sid", ""),
                                   token=getattr(self, "token", ""),
                                   base=getattr(self, "base", DEFAULT_BASE))
        except Exception as e:
            r = {"ok": False, "status": 0, "err": str(e)[:300], "items": []}
        if not isinstance(r, dict):
            r = {"ok": False, "status": 0, "err": "invalid response", "items": []}
        if r.get("ok"):
            items = r.get("items") or []
            self.pending_edits = items
            self.approvals_count = len(items)
            try:
                self.update_statusline()
            except Exception:
                pass
            return r
        # legacy server fallback when /pending_edits route is absent
        if r.get("status") in (404, 405):
            lr = list_approvals(getattr(self, "token", ""),
                                getattr(self, "base", DEFAULT_BASE))
            if lr.get("ok"):
                items = lr.get("items") or []
                self.pending_edits = items
                self.approvals_count = len(items)
                return {"ok": True, "items": items, "count": len(items),
                        "legacy": True, "status": lr.get("status")}
        if not silent:
            self.add("[approvals] lista nije dostupna (%s)"
                     % _scrub_secrets(r.get("err") or r.get("status") or "greska"))
        return r

    def show_approvals(self):
        """Render pending edits list (or legacy approvals fallback)."""
        r = self.refresh_pending_edits(silent=True)
        if not r.get("ok"):
            # legacy list_approvals shape already tried on 404/405; show error
            self.add("[approvals] lista nije dostupna (%s)"
                     % _scrub_secrets(r.get("err") or r.get("status") or "greska"))
            return r
        items = r.get("items") or []
        if r.get("legacy"):
            self.add(_scrub_secrets(self._fmt_approvals(r)))
        else:
            self.add(format_pending_edits(items))
            self.approvals_open = True
            self.approvals_idx = 0
        return r

    def show_pending_edit(self, eid):
        """POST /pending_edit {id} -> preview full diff/cmd."""
        r = pending_edit_detail(eid, token=getattr(self, "token", ""),
                                base=getattr(self, "base", DEFAULT_BASE))
        if r.get("ok"):
            self.pending_preview = r
        lines = pending_edit_preview_lines(r)
        self.preview_lines = lines
        self.preview_open = True
        self.add("\n".join(lines))
        return r

    def approve_pending_edit(self, eid, action="allow", scope=None):
        """Apply allow/deny (+session/project scope) to pending edit; render result."""
        act = str(action or "allow").lower()
        if scope:
            act = str(scope).lower()
        r = decide_pending_edit(eid, act, getattr(self, "sid", ""),
                                token=getattr(self, "token", ""),
                                base=getattr(self, "base", DEFAULT_BASE))
        eid_s = str(eid or "")
        if r.get("conflict") or r.get("code") == 409 or r.get("status") == 409:
            self.add("[approve_edit] 409 CAS konflikt: %s"
                     % _scrub_secrets(r.get("err") or "file changed after proposal"))
            return r
        if not r.get("ok"):
            self.add("[approve_edit] greska (%s)"
                     % _scrub_secrets(r.get("err") or r.get("status") or "greska"))
            return r
        # success -> remove from local pending cache/count
        items = [it for it in (getattr(self, "pending_edits", None) or [])
                 if not (isinstance(it, dict) and str(it.get("id")) == eid_s)]
        self.pending_edits = items
        self.approvals_count = len(items)
        try:
            self.update_statusline()
        except Exception:
            pass
        if r.get("denied"):
            self.add("[approve_edit] odbijeno %s %s"
                     % (eid_s, _scrub_secrets(r.get("path") or "")))
        elif r.get("rc") is not None or r.get("out") is not None or r.get("cmd"):
            msg = "[approve_edit] cmd id=%s rc=%s" % (eid_s, r.get("rc"))
            out = _scrub_secrets(str(r.get("out") or ""))
            if out:
                msg += "\n" + out[-2000:]
            self.add(msg)
        else:
            self.add("[approve_edit] ok id=%s path=%s bytes=%s scope=%s"
                     % (eid_s, _scrub_secrets(r.get("path") or ""), r.get("bytes", "-"),
                        act if act in ("session", "project") else "once"))
        return r

    # aliases
    handle_approve_edit = approve_pending_edit
    decide_pending_edit = approve_pending_edit

    # ---- agent mode (plan/build) + plan actions ----
    def set_agent_mode(self, mode, persist=True):
        """Switch agent mode plan/build; persist optional config key."""
        canon = normalize_agent_mode(mode)
        if canon is None:
            self.add("[mode] nepoznat '%s' (koristi /plan on|off ili /build)"
                     % str(mode or ""))
            return None
        self.agent_mode = canon
        if persist:
            try:
                self._persist_config()
            except Exception:
                pass
        try:
            self.update_statusline()
        except Exception:
            pass
        self._dirty = True
        self.add("[mode] " + canon.upper())
        return canon

    def handle_plan_toggle(self, arg=""):
        cur = getattr(self, "agent_mode", "build")
        am = parse_agent_mode_arg(arg, cur)
        if am is None:
            self.add("[mode] nepoznat '%s' (koristi /plan on|off)" % str(arg or ""))
            return None
        return self.set_agent_mode(am)

    def _resolve_plan_id(self, arg=""):
        s = str(arg or "").strip()
        if s:
            return s.split()[0]
        pid = str(getattr(self, "plan_id", "") or "").strip()
        if pid:
            return pid
        state = getattr(self, "turn_state", None)
        if isinstance(state, dict):
            plan = state.get("plan")
            if isinstance(plan, dict) and str(plan.get("plan_id") or "").strip():
                return str(plan.get("plan_id")).strip()
            if str(state.get("plan_id") or "").strip():
                return str(state.get("plan_id")).strip()
        return ""

    def show_plan(self, plan_id=""):
        pid = self._resolve_plan_id(plan_id)
        if not pid:
            self.add("[plan] nema plan id (koristi /plan_show <id>)")
            return None
        r = get_plan(pid, token=getattr(self, "token", ""),
                     base=getattr(self, "base", DEFAULT_BASE))
        if not r.get("ok"):
            self.add("[plan] greska (%s)" % (r.get("err") or r.get("status") or "greska"))
            return r
        self.plan_id = str(r.get("plan_id") or pid)
        self.plan_path = str(r.get("path") or r.get("plan_path") or "")
        lines = plan_card_lines(self.plan_id, self.plan_path, r.get("plan") or "")
        self.add("\n".join(lines))
        return r

    plan_show = show_plan

    def build_plan(self, plan_id=""):
        pid = self._resolve_plan_id(plan_id)
        if not pid:
            self.add("[plan] nema plan id (koristi /plan_build <id>)")
            return None
        r = plan_action("build", pid, getattr(self, "sid", ""),
                        token=getattr(self, "token", ""),
                        base=getattr(self, "base", DEFAULT_BASE))
        if not r.get("ok"):
            self.add("[plan] build greska (%s)"
                     % (r.get("err") or r.get("status") or "greska"))
            return r
        self.agent_mode = "build"
        try:
            self._persist_config()
        except Exception:
            pass
        try:
            self.update_statusline()
        except Exception:
            pass
        self._dirty = True
        msg = "[plan] build %s -> mode=build" % (r.get("plan_id") or pid)
        if r.get("note"):
            msg += " · " + truncate(str(r.get("note")), 160)
        self.add(msg)
        return r

    plan_build = build_plan

    def reject_plan(self, plan_id=""):
        pid = self._resolve_plan_id(plan_id)
        if not pid:
            self.add("[plan] nema plan id (koristi /plan_reject <id>)")
            return None
        r = plan_action("reject", pid, getattr(self, "sid", ""),
                        token=getattr(self, "token", ""),
                        base=getattr(self, "base", DEFAULT_BASE))
        if not r.get("ok"):
            self.add("[plan] reject greska (%s)"
                     % (r.get("err") or r.get("status") or "greska"))
            return r
        mode = normalize_agent_mode(r.get("mode")) or "plan"
        self.agent_mode = mode
        try:
            self._persist_config()
        except Exception:
            pass
        try:
            self.update_statusline()
        except Exception:
            pass
        self._dirty = True
        self.add("[plan] reject %s -> mode=%s" % (r.get("plan_id") or pid, mode))
        return r

    plan_reject = reject_plan

    # ---- sessions parity ----
    def _persist_sid_safe(self):
        try:
            fn = getattr(self, "_persist_sid", None)
            if callable(fn):
                fn()
        except Exception:
            pass

    def search_sessions_cmd(self, query):
        q = str(query or "").strip()
        if not q:
            self.add("[search] upit je obavezan (npr. /search foo)")
            return None
        r = search_sessions(q, token=getattr(self, "token", ""),
                            base=getattr(self, "base", DEFAULT_BASE))
        if not r.get("ok"):
            self.add("[search] greska (%s)" % (r.get("err") or r.get("status") or "greska"))
            return r
        items = r.get("items") or []
        self.last_search_query = q
        self.search_hits = items
        out = ["[search] %d hitova za '%s':" % (len(items), q)]
        for it in items[:30]:
            if not isinstance(it, dict):
                continue
            label = it.get("name") or it.get("title") or it.get("last") or ""
            out.append("  %s | %s" % (it.get("sid"), truncate(str(label), 80)))
        if not items:
            out = ["[search] nema hitova za '%s'" % q]
        self.add("\n".join(out))
        if items:
            self.sessions = items
            self.sessions_idx = 0
            self.sessions_open = True
        return r

    def fork_session_cmd(self, arg=""):
        parts = str(arg or "").strip().split()
        sid = parts[0] if parts else str(getattr(self, "sid", "") or "")
        at_index = None
        if len(parts) > 1:
            try:
                at_index = int(parts[1])
            except Exception:
                self.add("[fork] at_index mora biti broj: %s" % parts[1])
                return None
        r = fork_session(sid, at_index=at_index,
                         token=getattr(self, "token", ""),
                         base=getattr(self, "base", DEFAULT_BASE))
        if not r.get("ok"):
            self.add("[fork] greska (%s)" % (r.get("err") or r.get("status") or "greska"))
            return r
        new_sid = str(r.get("sid") or r.get("new_sid") or "").strip()
        if not new_sid:
            self.add("[fork] greska (nema novog sid-a)")
            return r
        old = str(getattr(self, "sid", "") or "")
        self.sid = new_sid
        self.attachments = []
        self._pending_attach_files = []
        self.stream_text = ""
        self.scroll = 0
        self._turn_live = False
        self._committed_turn_id = None
        self._persist_sid_safe()
        n = r.get("count", r.get("messages", 0))
        self.add("[fork] %s -> %s (%s poruka)" % (old, new_sid, n))
        try:
            self.update_statusline()
        except Exception:
            pass
        return r

    def export_session_cmd(self, arg=""):
        parts = str(arg or "").strip().split()
        fmt = "json"
        path = ""
        if parts and parts[0].lower() in ("md", "markdown", "json", "html", "htm"):
            rawf = parts[0].lower()
            fmt = "md" if rawf in ("md", "markdown") else ("html" if rawf in ("html", "htm") else "json")
            path = " ".join(parts[1:]).strip()
        elif parts:
            path = " ".join(parts).strip()
        sid = str(getattr(self, "sid", "") or "")
        r = export_session(sid, fmt, token=getattr(self, "token", ""),
                           base=getattr(self, "base", DEFAULT_BASE))
        if not isinstance(r, dict) or not r.get("ok"):
            err = r.get("err") if isinstance(r, dict) else "invalid response"
            st = r.get("status") if isinstance(r, dict) else 0
            self.add("[export] greska (%s)" % (err or ("HTTP %s" % st if st else "greska")))
            return None
        data = r.get("data") if isinstance(r.get("data"), dict) else {}
        if data.get("ok") is False:
            self.add("[export] greska (%s)" % (data.get("err") or "greska"))
            return None
        content = export_format_content(data, fmt)
        if not path:
            safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", sid)[:120] or "session"
            path = os.path.join(state_dir(), "exports", "%s.%s" % (safe, fmt))
        out_path = write_export_file(path, content)
        if not out_path:
            self.add("[export] greska (ne mogu pisati %s)" % path)
            return None
        self.last_export_path = out_path
        self.add("[export] %s (%d bytes)" % (out_path, len(str(content).encode("utf-8"))))
        return out_path

    def rename_session_cmd(self, name):
        nm = str(name or "").strip()
        if not nm:
            self.add("[rename] ime je obavezno (npr. /rename Moj zadatak)")
            return None
        r = rename_session(getattr(self, "sid", ""), nm,
                           token=getattr(self, "token", ""),
                           base=getattr(self, "base", DEFAULT_BASE))
        if not r.get("ok"):
            self.add("[rename] greska (%s)" % (r.get("err") or r.get("status") or "greska"))
            return r
        self.session_name = str(r.get("name") or nm)
        self.add("[rename] %s" % self.session_name)
        return r

    def import_session_cmd(self, file_path):
        p = str(file_path or "").strip()
        if not p:
            self.add("[import] putanja je obavezna (npr. /import sesija.json)")
            return None
        r = import_session_file(p, sid="", token=getattr(self, "token", ""),
                                base=getattr(self, "base", DEFAULT_BASE))
        if not r.get("ok"):
            self.add("[import] greska (%s)" % (r.get("err") or r.get("status") or "greska"))
            return r
        new_sid = str(r.get("sid") or "").strip()
        if new_sid:
            self.sid = new_sid
            self.attachments = []
            self._pending_attach_files = []
            self.stream_text = ""
            self.scroll = 0
            self._turn_live = False
            self._committed_turn_id = None
            self._persist_sid_safe()
        cnt = r.get("count", r.get("messages", ""))
        self.add("[import] %s -> %s%s" % (p, new_sid or "-",
                                          (" (%s poruka)" % cnt) if cnt != "" else ""))
        try:
            self.update_statusline()
        except Exception:
            pass
        return r

    # ---- optional remote PTY (/term) ----
    def handle_term_command(self, name, arg=""):
        sub = str(name or "").strip().lower()
        rest = str(arg or "").strip()
        if sub in ("term", "term_open"):
            if sub == "term":
                parts = rest.split(None, 1)
                sub2 = parts[0].lower() if parts else "open"
                rest = parts[1].strip() if len(parts) > 1 else ""
                if sub2 in ("open", "input", "close", "send"):
                    sub = "term_" + ("input" if sub2 == "send" else sub2)
                else:
                    self.add("[term] nepoznata akcija '%s' (open|input|close)" % sub2)
                    return None
        if sub == "term_open":
            r = term_open(getattr(self, "sid", ""), cwd=os.getcwd(),
                          token=getattr(self, "token", ""),
                          base=getattr(self, "base", DEFAULT_BASE))
            if not r.get("ok"):
                err = r.get("err") or r.get("status") or "greska"
                prefix = "403 " if (r.get("status") == 403 or "403" in str(err)) else ""
                self.add("[term] %s%s" % (prefix, err))
                return r
            tid = str(r.get("tid") or r.get("id") or "").strip()
            self.term_tid = tid
            self.add("[term] otvoren tid=%s" % (tid or "-"))
            return r
        if sub == "term_input":
            tid = str(getattr(self, "term_tid", "") or "").strip()
            if not tid:
                self.add("[term] nema otvorenog terminala (/term open)")
                return None
            data = rest if rest.endswith("\n") else (rest + "\n" if rest else "\n")
            r = term_input(tid, data, token=getattr(self, "token", ""),
                           base=getattr(self, "base", DEFAULT_BASE))
            if not r.get("ok"):
                err = r.get("err") or r.get("status") or "greska"
                prefix = "403 " if (r.get("status") == 403 or "403" in str(err)) else ""
                self.add("[term] %s%s" % (prefix, err))
            return r
        if sub == "term_close":
            tid = str(getattr(self, "term_tid", "") or "").strip()
            if not tid:
                self.add("[term] nema otvorenog terminala (/term open)")
                return None
            r = term_close(tid, token=getattr(self, "token", ""),
                           base=getattr(self, "base", DEFAULT_BASE))
            self.term_tid = ""
            if not r.get("ok"):
                err = r.get("err") or r.get("status") or "greska"
                self.add("[term] greska (%s)" % err)
            else:
                self.add("[term] zatvoren %s" % tid)
            return r
        return None

    # ---- !cmd local shell (worker thread, streams lines to queue) ----
    def _last_shell_from_history(self):
        hist = getattr(self, "history", None)
        if not isinstance(hist, list):
            return ""
        for ent in reversed(hist):
            s = str(ent or "").strip()
            if s.startswith("!") and not s.startswith("!!") and len(s) > 1:
                return s[1:].strip()
        return ""

    def _queue_put(self, kind, val):
        q = getattr(self, "q", None)
        if q is not None:
            try:
                q.put((kind, val))
            except Exception:
                pass

    def handle_shell_input(self, text):
        """Handle '!cmd' / '!!'; starts worker thread (does not touch AI busy)."""
        last = getattr(self, "last_shell_cmd", "") or self._last_shell_from_history()
        cmd, err = resolve_bang_command(text, last)
        if err:
            self.add("[shell] " + err)
            return False
        return self.start_shell_command(cmd)

    def start_shell_command(self, cmd):
        cmd = str(cmd or "").strip()
        if not cmd:
            self.add("[shell] prazna shell komanda")
            return False
        if bool(getattr(self, "shell_busy", False)):
            self.add("[shell] vec se izvrsava: %s"
                     % truncate(_scrub_secrets(getattr(self, "last_shell_cmd", "")), 80))
            return False
        self.shell_busy = True
        self.last_shell_cmd = cmd
        self.shell_output = []
        self.shell_rc = None
        self.add("[shell] $ " + _scrub_secrets(cmd))
        threading.Thread(target=self._shell_worker, args=(cmd,), daemon=True).start()
        return True

    def _shell_worker(self, cmd):
        t0 = time.time()
        timeout = shell_timeout()
        rc = None
        err = ""
        lines = []
        proc = None
        try:
            _popen_kw = {}
            if os.name != "nt":
                _popen_kw["start_new_session"] = True
            proc = subprocess.Popen(
                cmd, shell=True, cwd=os.getcwd(),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1, errors="replace", **_popen_kw)
            self.shell_proc = proc
            deadline = t0 + timeout
            stream = proc.stdout

            def _emit(ln):
                s = str(ln).rstrip("\r\n")
                lines.append(s)
                try:
                    self.shell_output.append(s)
                except Exception:
                    pass
                self._queue_put("shell_line", s)

            if stream is not None:
                if os.name != "nt" and hasattr(select, "select"):
                    while True:
                        if time.time() > deadline:
                            err = "timeout nakon %.0fs" % timeout
                            _kill_proc_tree(proc)
                            break
                        try:
                            ready, _, _ = select.select([stream], [], [], 0.1)
                        except Exception:
                            ready = [stream]
                        if ready:
                            line = stream.readline()
                            if not line:
                                break
                            _emit(line)
                        elif proc.poll() is not None:
                            try:
                                rest = stream.read() or ""
                            except Exception:
                                rest = ""
                            for ln in rest.splitlines():
                                _emit(ln)
                            break
                else:
                    for line in stream:
                        if time.time() > deadline:
                            err = "timeout nakon %.0fs" % timeout
                            _kill_proc_tree(proc)
                            break
                        _emit(line)
            try:
                rem = max(0.1, deadline - time.time())
                rc = proc.wait(timeout=rem)
            except subprocess.TimeoutExpired:
                if not err:
                    err = "timeout nakon %.0fs" % timeout
                _kill_proc_tree(proc)
                try:
                    rc = proc.wait(timeout=2)
                except Exception:
                    rc = None
            except Exception:
                try:
                    rc = proc.poll()
                except Exception:
                    rc = None
        except Exception as e:
            err = "greska: %s" % str(e)[:300]
        finally:
            try:
                if proc is not None and proc.stdout is not None:
                    proc.stdout.close()
            except Exception:
                pass
            self.shell_proc = None
            self.shell_rc = rc
            self.shell_busy = False
            dur = time.time() - t0
            self._queue_put("shell_done", {
                "cmd": cmd, "rc": rc, "error": err, "dur_s": dur,
                "out": "\n".join(lines[-2000:]),
            })

    def run_shell_sync(self, cmd, timeout=None):
        """Synchronous local shell helper (tests/headless) -> {ok,rc,out,error}."""
        cmd = str(cmd or "").strip()
        if not cmd:
            return {"ok": False, "rc": None, "out": "", "error": "prazna komanda"}
        to = shell_timeout() if timeout is None else timeout
        try:
            _pkw = {}
            if os.name != "nt":
                _pkw["start_new_session"] = True
            p = subprocess.Popen(
                cmd, shell=True, cwd=os.getcwd(),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, errors="replace", **_pkw)
            try:
                out, _ = p.communicate(timeout=to)
                rc = p.returncode
                err = ""
            except subprocess.TimeoutExpired:
                _kill_proc_tree(p)
                try:
                    out, _ = p.communicate(timeout=2)
                except Exception:
                    out = ""
                rc = None
                err = "timeout nakon %.0fs" % to
            out = str(out or "")
            self.shell_output = out.splitlines()
            self.shell_rc = rc
            self.last_shell_cmd = cmd
            return {"ok": rc == 0 and not err, "rc": rc, "out": out, "error": err}
        except Exception as e:
            return {"ok": False, "rc": None, "out": "", "error": str(e)[:300]}

    def handle_input(self, text):
        """Dispatch one entered input line (shell/slash/approval/AI) — testable."""
        raw = str(text or "").strip()
        if not raw:
            return False
        self.add("> " + (_scrub_secrets(raw) if is_shell_input(raw) else raw), kind="user")
        try:
            self.history = append_history(getattr(self, "history", []), raw, HISTORY_MAX)
            _save_history(raw)
            self.hist_idx = len(self.history)
            self.hist_draft = ""
        except Exception:
            pass
        if is_shell_input(raw):
            return self.handle_shell_input(raw)
        try:
            if self.handle_slash(raw):
                return True
        except Exception as e:
            self.add("[greska] %s" % str(e)[:300])
            return True
        _cmd = _parse_approval_command(raw)
        if _cmd is not None:
            self.add(self._approval_command(_cmd[0], _cmd[1]))
            return True
        if not bool(getattr(self, "busy", False)):
            try:
                atts = getattr(self, "attachments", None) or []
                files = [str(a.get("filename")) for a in atts
                         if isinstance(a, dict) and a.get("filename")]
            except Exception:
                files = []
            self._pending_attach_files = list(files) if files else None
            if files:
                self.attachments = []
            self.busy = True
            self.turn_start = time.time()
            self.turn_state = new_turn_state()
            self._turn_live = True
            self._committed_turn_id = None
            self.reasoning_expanded = False
            self.expanded_tools = set()
            self._turn_seen = set()
            self._last_stream_error = ""
            self._pending_seen = False
            self.stream_text = ""
            self._dirty = True
            threading.Thread(target=self.worker, args=(raw,), daemon=True).start()
        return True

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

    def _clear_transcript(self):
        self.lines = []
        self.blocks = []
        self.stream_text = ""
        self.scroll = 0
        self._turn_live = False
        self._committed_turn_id = None
        self._dirty = True

    def toggle_tools(self, target=None):
        """Toggle expanded tool cards (all with no target, or one id/name)."""
        if target:
            exp = getattr(self, "expanded_tools", None)
            if not isinstance(exp, set):
                exp = set(exp or [])
                self.expanded_tools = exp
            tgt = str(target)
            if tgt in exp:
                exp.discard(tgt)
                return False
            exp.add(tgt)
            return True
        self.tools_expanded = not bool(getattr(self, "tools_expanded", False))
        self._dirty = True
        return self.tools_expanded

    def toggle_tool_cards(self, target=None):
        return self.toggle_tools(target)

    def toggle_reasoning(self):
        """Toggle reasoning expanded/collapsed state."""
        val = not bool(getattr(self, "reasoning_expanded", False))
        self.reasoning_expanded = val
        state = getattr(self, "turn_state", None)
        if isinstance(state, dict):
            state["reasoning_expanded"] = val
        self._dirty = True
        return val

    def toggle_reason(self):
        return self.toggle_reasoning()

    def sync_turn_statusline(self):
        """Sync self.ctx_pct/self.cost from current turn_state (guarded)."""
        state = getattr(self, "turn_state", None)
        if isinstance(state, dict):
            self._sync_turn_metrics(state)
        return self.status_state()

    def diff_all_view(self):
        """All diff overlay rows (metadata + all file sections)."""
        wt_lines = getattr(self, "worktree_diff_lines", None)
        if wt_lines is not None:
            return diff_view_lines("\n".join(str(x) for x in wt_lines))
        state = getattr(self, "turn_state", None)
        return diff_view_lines(state if isinstance(state, dict) else {})

    def diff_view(self):
        """Rows of the currently selected diff file (or all rows if unsectioned)."""
        raw = self.diff_all_view()
        secs = diff_file_sections(raw)
        if not secs:
            return raw
        idx = _as_int(getattr(self, "diff_file_idx", 0), 0)
        idx = max(0, min(len(secs) - 1, idx))
        self.diff_file_idx = idx
        return filter_diff_rows_for_file(raw, secs, idx)

    def diff_view_file(self):
        """Rows of the currently selected file section (no scroll)."""
        raw = self.diff_all_view()
        secs = diff_file_sections(raw)
        if not secs:
            return raw
        idx = _as_int(getattr(self, "diff_file_idx", 0), 0)
        idx = max(0, min(len(secs) - 1, idx))
        self.diff_file_idx = idx
        return filter_diff_rows_for_file(raw, secs, idx)

    def diff_sections(self):
        return diff_file_sections(self.diff_all_view())

    def diff_files(self):
        """Section summaries for current diff_view()."""
        return self.diff_sections()

    def diff_file_count(self):
        return len(self.diff_sections())

    def current_diff_file(self):
        """Name of selected diff file, or '' when there is no diff."""
        secs = self.diff_sections()
        if not secs:
            return ""
        idx = _as_int(getattr(self, "diff_file_idx", 0), 0)
        idx = max(0, min(len(secs) - 1, idx))
        self.diff_file_idx = idx
        sec = secs[idx] if isinstance(secs[idx], dict) else {}
        return str(sec.get("name") or sec.get("path") or "")

    def diff_select_file(self, idx):
        """Select file section by index (clamped), reset scroll, return name."""
        secs = self.diff_sections()
        count = len(secs)
        if count <= 0:
            self.diff_file_idx = 0
            self.diff_scroll = 0
            self._dirty = True
            return ""
        try:
            i = int(idx)
        except Exception:
            i = 0
        i = max(0, min(count - 1, i))
        self.diff_file_idx = i
        self.diff_scroll = 0
        self._dirty = True
        sec = secs[i] if isinstance(secs[i], dict) else {}
        return str(sec.get("name") or sec.get("path") or "")

    def diff_move_file(self, delta):
        """Move selected file by delta (clamped), reset scroll, return name."""
        return self.move_diff_file(delta)[2]

    def _diff_cur_info(self):
        secs = self.diff_sections()
        count = len(secs)
        if count <= 0:
            self.diff_file_idx = 0
            return (0, 0, "")
        idx = _as_int(getattr(self, "diff_file_idx", 0), 0)
        idx = max(0, min(count - 1, idx))
        self.diff_file_idx = idx
        sec = secs[idx] if isinstance(secs[idx], dict) else {}
        path = str(sec.get("name") or sec.get("path") or "")
        return (idx, count, path)

    def move_diff_file(self, delta):
        secs = self.diff_sections()
        count = len(secs)
        if count <= 0:
            self.diff_file_idx = 0
            self.diff_scroll = 0
            self._dirty = True
            return (0, 0, "")
        cur = max(0, min(count - 1, _as_int(getattr(self, "diff_file_idx", 0), 0)))
        idx = max(0, min(count - 1, cur + _as_int(delta, 0)))
        self.diff_file_idx = idx
        self.diff_scroll = 0
        self._dirty = True
        sec = secs[idx] if isinstance(secs[idx], dict) else {}
        return (idx, count, str(sec.get("name") or sec.get("path") or ""))

    def jump_diff_file(self, target):
        secs = self.diff_sections()
        count = len(secs)
        if count <= 0:
            return None
        if isinstance(target, str):
            t = target.strip()
            low = t.lower()
            if low == "next":
                return self.move_diff_file(1)
            if low == "prev":
                return self.move_diff_file(-1)
            idx = None
            try:
                idx = int(t)
            except Exception:
                idx = None
            if idx is not None:
                idx = max(0, min(count - 1, idx))
                self.diff_file_idx = idx
                self.diff_scroll = 0
                self._dirty = True
                sec = secs[idx] if isinstance(secs[idx], dict) else {}
                return (idx, count, str(sec.get("name") or sec.get("path") or ""))
            for i, sec in enumerate(secs):
                nm = str((sec or {}).get("name") or (sec or {}).get("path") or "")
                if low in nm.lower():
                    self.diff_file_idx = i
                    self.diff_scroll = 0
                    self._dirty = True
                    return (i, count, nm)
            return None
        try:
            idx = int(target)
        except Exception:
            return None
        idx = max(0, min(count - 1, idx))
        self.diff_file_idx = idx
        self.diff_scroll = 0
        self._dirty = True
        sec = secs[idx] if isinstance(secs[idx], dict) else {}
        return (idx, count, str(sec.get("name") or sec.get("path") or ""))

    def diff_scroll_by(self, delta):
        """Adjust diff scroll offset within current file's visible range."""
        rows = self.diff_view_file()
        n = len(rows)
        cur = max(0, _as_int(getattr(self, "diff_scroll", 0), 0))
        try:
            d = int(delta)
        except Exception:
            d = 0
        val = max(0, cur + d)
        self.diff_scroll = val
        self._dirty = True
        return val

    def scroll_diff(self, delta):
        return self.diff_scroll_by(delta)

    def diff_visible_lines(self, max_rows):
        """Rows of current file section for current scroll, bounded by max_rows."""
        try:
            mr = int(max_rows)
        except Exception:
            mr = 0
        if mr <= 0:
            return []
        rows = self.diff_view_file()
        n = len(rows)
        self._diff_viewport_rows = mr
        scroll = max(0, _as_int(getattr(self, "diff_scroll", 0), 0))
        scroll = max(0, min(scroll, max(0, n - mr)))
        self.diff_scroll = scroll
        return rows[scroll:scroll + mr]

    def _open_diff_overlay_state(self):
        self.diff_open = True
        self.diag_open = False
        self._dirty = True

    def handle_diff_command(self, arg):
        """Handle '/diff <sub>' args (files|list|next|prev|file X|scroll N)."""
        raw = str(arg or "").strip()
        if not raw:
            return self.open_diff()
        parts = raw.split(None, 1)
        sub = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if sub in ("files", "list"):
            secs = self.diff_sections()
            if not secs:
                self.add("[diff] files: (nema)")
                self.add("[diff] nema datoteka u diffu")
                return True
            for i, sec in enumerate(secs[:20]):
                nm = str(sec.get("name") or sec.get("path") or "?")
                self.add("[diff] %d/%d %s (+%d -%d)" % (
                    i + 1, len(secs), nm,
                    _as_int(sec.get("add", 0)), _as_int(sec.get("del", 0))))
            if len(secs) > 20:
                self.add("[diff] ... +%d vise" % (len(secs) - 20))
            return True
        if sub == "next":
            info = self.jump_diff_file("next")
            if info is None:
                self.add("[diff] nema datoteka u diffu")
                return True
            self._open_diff_overlay_state()
            return True
        if sub == "prev":
            info = self.jump_diff_file("prev")
            if info is None:
                self.add("[diff] nema datoteka u diffu")
                return True
            self._open_diff_overlay_state()
            return True
        if sub == "file":
            if not rest:
                self.add("[diff] koristi: /diff file <ime|index>")
                return True
            info = self.jump_diff_file(rest)
            if info is None:
                self.add("[diff] nema datoteke: %s" % rest)
                return True
            self._open_diff_overlay_state()
            return True
        if sub == "scroll":
            try:
                delta = int(rest)
            except Exception:
                self.add("[diff] koristi: /diff scroll <broj>")
                return True
            self.scroll_diff(delta)
            self._open_diff_overlay_state()
            return True
        self.add("[diff] koristi: /diff [files|list|next|prev|file X|scroll N]")
        return True

    def open_diff(self):
        self.worktree_diff_lines = None
        self.diff_file_idx = 0
        self.diff_scroll = 0
        self.diff_open = True
        self.diag_open = False
        self._dirty = True
        return True

    def open_worktree_diff(self, lines):
        self.worktree_diff_lines = list(lines or [])
        self.diff_file_idx = 0
        self.diff_scroll = 0
        self.diff_open = True
        self.diag_open = False
        self._dirty = True
        return True

    def close_diff(self):
        self.diff_open = False
        self.worktree_diff_lines = None
        self._dirty = True

    def toggle_diff(self):
        if bool(getattr(self, "diff_open", False)):
            self.close_diff()
            return False
        self.open_diff()
        return True

    def toggle_diff_viewer(self):
        return self.toggle_diff()

    def diag_view(self):
        state = getattr(self, "turn_state", None)
        return diag_view_lines(state if isinstance(state, dict) else {})

    def diag_lines(self):
        state = getattr(self, "turn_state", None)
        return diag_lines(state if isinstance(state, dict) else {})

    def build_diff_lines(self):
        return self.diff_view()

    def build_diag_lines(self):
        return self.diag_view()

    def open_diag(self):
        self.diag_open = True
        self.diff_open = False
        self._dirty = True
        return True

    def close_diag(self):
        self.diag_open = False
        self._dirty = True

    def toggle_diag(self):
        if bool(getattr(self, "diag_open", False)):
            self.close_diag()
            return False
        self.open_diag()
        return True

    def toggle_diagnostics(self):
        return self.toggle_diag()

    # ---- background jobs / processes overlay (batch 189) ----
    def _jobs_ctx(self):
        return (getattr(self, "token", "") or "",
                getattr(self, "base", DEFAULT_BASE) or DEFAULT_BASE)

    def _jobs_add(self, text):
        try:
            fn = getattr(self, "add", None)
            if callable(fn):
                fn(text)
        except Exception:
            pass

    def _jobs_dispatch_async(self, fn):
        """Run a jobs overlay network action without blocking the curses UI thread."""
        if getattr(self, "stdscr", None) is None or getattr(self, "_in_jobs_async", False):
            return fn()
        if getattr(self, "_jobs_async_busy", False):
            self.jobs_msg = "[jobs] prethodna akcija se izvrsava..."
            self._dirty = True
            return None
        self._jobs_async_busy = True
        self._dirty = True

        def _w():
            try:
                self._in_jobs_async = True
                fn()
            except Exception as _e:
                self.jobs_msg = _scrub_secrets("[jobs] greska: %s" % str(_e)[:160], 200)
            finally:
                self._in_jobs_async = False
                self._jobs_async_busy = False
                self._dirty = True

        threading.Thread(target=_w, daemon=True, name="tui-jobs").start()
        return None

    def _load_jobs_rows(self):
        """Fetch /agents/status + /jobs fail-safe; return (rows, err_text)."""
        tok, base = self._jobs_ctx()
        st_res = None
        jb_res = None
        errs = []
        try:
            st_res = get_agents_status(tok, base)
        except Exception as e:
            st_res = {"ok": False, "err": str(e)[:160]}
        st_ok = (isinstance(st_res, dict) and bool(st_res.get("ok"))
                 and not (isinstance(st_res.get("data"), dict)
                          and st_res["data"].get("ok") is False))
        if not st_ok:
            errs.append(_api_result_err(st_res))
        try:
            jb_res = list_bg_jobs(tok, base)
        except Exception as e:
            jb_res = {"ok": False, "err": str(e)[:160]}
        jb_ok = isinstance(jb_res, dict) and bool(jb_res.get("ok"))
        if not jb_ok:
            # legacy fallback (raw GET /jobs) only when get_bg_jobs was overridden
            jb_fn = globals().get("get_bg_jobs")
            if callable(jb_fn) and jb_fn is not _GET_BG_JOBS_ORIG:
                try:
                    jb2 = jb_fn(tok, base)
                except Exception:
                    jb2 = None
                if isinstance(jb2, dict) and jb2.get("ok"):
                    jb_res = jb2
                    jb_ok = True
                else:
                    errs.append(_api_result_err(jb_res))
            else:
                errs.append(_api_result_err(jb_res))
        rows = normalize_activity_rows(st_res if st_ok else {},
                                       jb_res if jb_ok else {})
        err = "; ".join(e for e in errs if e)[:300]
        return rows, err

    def refresh_jobs(self):
        """Reload live activity rows from /agents/status + /jobs (never raises)."""
        prev_id = ""
        try:
            sel = self.jobs_selected()
            if isinstance(sel, dict):
                prev_id = str(sel.get("id") or "")
        except Exception:
            prev_id = ""
        self.jobs_loading = True
        self._dirty = True
        try:
            rows, err = self._load_jobs_rows()
        except Exception as e:
            rows, err = [], _act_scrub(str(e), 160)
        self.jobs_loading = False
        self.jobs_items = rows if isinstance(rows, list) else []
        self.jobs_error = err or ""
        self.jobs_msg = (_scrub_secrets("[jobs] greska: %s" % self.jobs_error, 200)
                         if self.jobs_error else "")
        idx = _as_int(getattr(self, "jobs_idx", 0), 0)
        if prev_id and self.jobs_items:
            for i, it in enumerate(self.jobs_items):
                if isinstance(it, dict) and str(it.get("id") or "") == prev_id:
                    idx = i
                    break
        if self.jobs_items:
            self.jobs_idx = min(max(idx, 0), len(self.jobs_items) - 1)
        else:
            self.jobs_idx = 0
        self.jobs_scroll = max(0, _as_int(getattr(self, "jobs_scroll", 0), 0))
        self._dirty = True
        return self.jobs_items

    def open_jobs(self):
        """Open jobs/process overlay and load live rows synchronously (fail-safe)."""
        self.jobs_open = True
        self.diff_open = False
        self.diag_open = False
        self.jobs_detail = []
        self.jobs_detail_id = ""
        self.jobs_scroll = 0
        self.jobs_idx = 0
        self.jobs_error = ""
        self.jobs_msg = ""
        try:
            rows = self.refresh_jobs()
        except Exception as e:
            self.jobs_items = []
            self.jobs_error = _act_scrub(str(e), 200)
            rows = []
        if getattr(self, "jobs_error", ""):
            self._jobs_add("[jobs] greska: %s"
                           % truncate(_scrub_secrets(str(self.jobs_error)), 300))
        elif not rows:
            self._jobs_add("[jobs] nema aktivnosti")
        self._dirty = True
        return True

    def close_jobs(self):
        self.jobs_open = False
        self.jobs_detail = []
        self.jobs_detail_id = ""
        self.jobs_scroll = 0
        self.jobs_idx = 0
        self.jobs_loading = False
        self.jobs_error = ""
        self.jobs_msg = ""
        self._dirty = True

    def jobs_selected(self):
        items = getattr(self, "jobs_items", None)
        if not isinstance(items, list) or not items:
            try:
                self.jobs_idx = 0
            except Exception:
                pass
            return None
        idx = min(max(_as_int(getattr(self, "jobs_idx", 0), 0), 0), len(items) - 1)
        try:
            self.jobs_idx = idx
        except Exception:
            pass
        row = items[idx]
        return row if isinstance(row, dict) else None

    def move_jobs(self, delta):
        items = getattr(self, "jobs_items", None)
        n = len(items) if isinstance(items, list) else 0
        if n:
            cur = _as_int(getattr(self, "jobs_idx", 0), 0)
            self.jobs_idx = min(max(cur + _as_int(delta, 0), 0), n - 1)
        else:
            self.jobs_idx = 0
        self._dirty = True
        return self.jobs_idx

    def jobs_move(self, delta):
        return self.move_jobs(delta)

    def scroll_jobs(self, delta):
        detail = _activity_detail_lines(getattr(self, "jobs_detail", None))
        if detail:
            mx = max(0, len(detail) - 1)
        else:
            items = getattr(self, "jobs_items", None)
            mx = max(0, len(items) - 1) if isinstance(items, list) else 0
        cur = _as_int(getattr(self, "jobs_scroll", 0), 0)
        self.jobs_scroll = min(max(cur + _as_int(delta, 0), 0), mx)
        self._dirty = True
        return self.jobs_scroll

    @staticmethod
    def _proc_pid(it):
        if not isinstance(it, dict):
            return None
        return it.get("pid") if it.get("pid") is not None else it.get("id")

    def show_job_detail(self, item=None):
        """Load detail for selected/given row into jobs_detail (bounded)."""
        it = item if isinstance(item, dict) else self.jobs_selected()
        if not it:
            self.jobs_msg = "(nema odabrane stavke)"
            self._jobs_add("[jobs] nema odabrane stavke")
            return False
        tok, base = self._jobs_ctx()
        kind = str(it.get("kind") or "").strip().lower()
        ident = str(it.get("id") if it.get("id") is not None else (it.get("pid") or ""))
        if kind == "proc":
            pid = self._proc_pid(it)
            try:
                r = process_action_api("output", pid=pid, tail=200, timeout=10,
                                       token=tok, base=base, sid=getattr(self, "sid", ""))
            except Exception as e:
                r = {"ok": False, "err": str(e)[:160]}
            lines = format_process_detail(r)
        elif kind == "sub":
            try:
                r = get_subagents_status(tok, base)
            except Exception as e:
                r = {"ok": False, "err": str(e)[:160]}
            items = []
            if isinstance(r, dict):
                if isinstance(r.get("items"), list):
                    items = r.get("items")
                else:
                    d = r.get("data") if isinstance(r.get("data"), dict) else r
                    if isinstance(d, dict):
                        items = _act_items(d.get("active")) + _act_items(d.get("background"))
            found = None
            for x in items or []:
                if not isinstance(x, dict):
                    continue
                keys = [str(x.get(k)) for k in ("id", "bg_id", "sub_sid", "sub_id")
                        if x.get(k) is not None]
                if ident and ident in keys:
                    found = x
                    break
            if found is None and isinstance(r, dict) and not _api_result_ok(r):
                lines = ["greska: %s" % _api_result_err(r)]
            else:
                lines = format_sub_detail(found if isinstance(found, dict) else it)
        elif kind == "agent":
            lines = format_agent_detail(it)
        else:
            try:
                r = get_bg_job(ident, tok, base)
            except Exception as e:
                r = {"ok": False, "err": str(e)[:160]}
            if not _api_result_ok(r):
                lines = format_job_detail(r)
                if not any(str(x).startswith("err:") for x in lines):
                    lines = ["greska: %s" % _api_result_err(r)] + lines
            else:
                lines = format_job_detail(r)
        lines = _activity_detail_lines(lines)
        self.jobs_detail = lines or ["(nema detalja)"]
        self.jobs_detail_id = ident
        self.jobs_scroll = 0
        self._dirty = True
        return True

    def jobs_show_detail(self, item=None):
        return self.show_job_detail(item)

    def _cancel_item(self, it):
        tok, base = self._jobs_ctx()
        kind = str((it or {}).get("kind") or "").strip().lower() if isinstance(it, dict) else ""
        ident = it.get("id") if isinstance(it, dict) else ""
        if kind == "sub":
            return cancel_subagent_api(ident, token=tok, base=base)
        if kind == "proc":
            return process_action_api("kill", pid=self._proc_pid(it), token=tok,
                                      base=base, sid=getattr(self, "sid", ""))
        if kind == "agent":
            return None
        return cancel_bg_job(ident, token=tok, base=base)

    def jobs_cancel_selected(self):
        it = self.jobs_selected()
        if not it:
            self.jobs_msg = "(nema odabrane stavke)"
            self._jobs_add("[jobs] nema odabrane stavke")
            return False
        kind = str(it.get("kind") or "").strip().lower()
        ident = it.get("id") if it.get("id") is not None else it.get("pid")
        if kind == "agent":
            self.jobs_msg = _scrub_secrets(
                "[jobs] agent nema cancel (sid=%s)" % (ident or ""), 200)
            self._jobs_add(self.jobs_msg)
            return False
        try:
            r = self._cancel_item(it)
        except Exception as e:
            r = {"ok": False, "err": str(e)[:160]}
        ok = _api_result_ok(r)
        err = "" if ok else _api_result_err(r)
        self.jobs_msg = _scrub_secrets("[jobs] cancel %s %s: %s" % (
            kind, ident, "ok" if ok else (err or "greska")), 200)
        self._jobs_add(self.jobs_msg)
        if ok:
            try:
                self.jobs_open  # noqa
            except Exception:
                pass
        if getattr(self, "jobs_open", False):
            try:
                self.refresh_jobs()
            except Exception:
                pass
        return bool(ok)

    def cancel_selected_job(self):
        return self.jobs_cancel_selected()

    def _jobs_wait_job_id(self, ident, timeout_s, tok, base):
        t0 = time.time()
        deadline = t0 + timeout_s
        steps = max(1, min(40, int(timeout_s / 0.25) + 1)) if timeout_s > 0 else 1
        last = None
        timed_out = False
        for i in range(steps):
            try:
                r = get_bg_job(ident, tok, base)
            except Exception as e:
                r = {"ok": False, "err": str(e)[:160]}
            last = r
            if not _api_result_ok(r):
                break
            pay = _act_payload(r)
            st = str(pay.get("state") or pay.get("status") or "").lower()
            if not st or st in _DONE_BG_STATES or st not in _ACTIVE_BG_STATES:
                break
            if time.time() >= deadline:
                timed_out = True
                break
            if i + 1 >= steps:
                timed_out = True
                break
            time.sleep(0.25)
        return last if last is not None else {"ok": False, "err": "no response"}, timed_out

    def _jobs_wait_sub_id(self, ident, timeout_s, tok, base):
        deadline = time.time() + timeout_s
        steps = max(1, min(40, int(timeout_s / 0.25) + 1)) if timeout_s > 0 else 1
        last_item = {"id": ident, "status": "?"}
        timed_out = False
        api_ok = False
        final = False
        for i in range(steps):
            try:
                r = get_subagents_status(tok, base)
            except Exception as e:
                r = {"ok": False, "err": str(e)[:160]}
            if isinstance(r, dict) and r.get("ok"):
                api_ok = True
                items = []
                if isinstance(r.get("items"), list):
                    items = r.get("items")
                else:
                    d = r.get("data") if isinstance(r.get("data"), dict) else r
                    if isinstance(d, dict):
                        items = _act_items(d.get("active")) + _act_items(d.get("background"))
                found = None
                for x in items or []:
                    if not isinstance(x, dict):
                        continue
                    keys = [str(x.get(k)) for k in ("id", "bg_id", "sub_sid", "sub_id")
                            if x.get(k) is not None]
                    if ident and ident in keys:
                        found = x
                        break
                if found is None:
                    last_item = {"id": ident, "status": "done"}
                    final = True
                    break
                last_item = found
                st = str(found.get("status") or found.get("state") or "").lower()
                if not st or st in _DONE_BG_STATES or st not in _ACTIVE_BG_STATES:
                    final = True
                    break
            else:
                break
            if time.time() >= deadline:
                timed_out = True
                break
            if i + 1 >= steps:
                timed_out = True
                break
            time.sleep(0.25)
        return last_item, timed_out, api_ok, final

    def jobs_wait_selected(self, timeout=10):
        """Wait on selected proc/job/subagent (bounded <=10s default)."""
        it = self.jobs_selected()
        if not it:
            self.jobs_msg = "(nema odabrane stavke)"
            self._jobs_add("[jobs] nema odabrane stavke")
            return False
        try:
            tmo = float(timeout)
        except Exception:
            tmo = 10.0
        if tmo != tmo:  # NaN
            tmo = 10.0
        tmo = max(0.0, min(10.0, tmo))
        tok, base = self._jobs_ctx()
        kind = str(it.get("kind") or "").strip().lower()
        ident = str(it.get("id") if it.get("id") is not None else (it.get("pid") or ""))
        if kind == "agent":
            self.jobs_msg = _scrub_secrets(
                "[jobs] agent nema wait (sid=%s)" % (ident or ""), 200)
            self._jobs_add(self.jobs_msg)
            return False
        if kind == "proc":
            wait_s = max(1, int(round(tmo))) if tmo > 0 else 1
            try:
                r = process_action_api("wait", pid=self._proc_pid(it), tail=100,
                                       timeout=wait_s, token=tok, base=base,
                                       sid=getattr(self, "sid", ""))
            except Exception as e:
                r = {"ok": False, "err": str(e)[:160]}
            self.jobs_detail = format_process_detail(r)
            self.jobs_detail_id = ident
            self.jobs_scroll = 0
            ok = _api_result_ok(r)
            err = "" if ok else _api_result_err(r)
            self.jobs_msg = _scrub_secrets("[jobs] wait proc %s: %s" % (
                ident, "ok" if ok else (err or "greska")), 200)
            self._jobs_add(self.jobs_msg)
            self._dirty = True
            return bool(ok)
        if kind == "sub":
            try:
                last_item, timed_out, api_ok, final = self._jobs_wait_sub_id(
                    ident, tmo, tok, base)
            except Exception:
                last_item, timed_out, api_ok, final = (
                    {"id": ident, "status": "greska"}, False, False, False)
            self.jobs_detail = format_sub_detail(last_item)
            self.jobs_detail_id = ident
            self.jobs_scroll = 0
            st = str((last_item or {}).get("status") or "")
            self.jobs_msg = _scrub_secrets("[jobs] wait sub %s: %s%s" % (
                ident, st or "?", " (timeout)" if timed_out else ""), 200)
            self._jobs_add(self.jobs_msg)
            self._dirty = True
            return bool(api_ok and final and not timed_out)
        # job
        try:
            last, timed_out = self._jobs_wait_job_id(ident, tmo, tok, base)
        except Exception as e:
            last, timed_out = {"ok": False, "err": str(e)[:160]}, False
        self.jobs_detail = format_job_detail(last)
        self.jobs_detail_id = ident
        self.jobs_scroll = 0
        pay = _act_payload(last)
        st = str(pay.get("state") or pay.get("status") or "")
        ok = _api_result_ok(last) and not timed_out
        if ok:
            for row in getattr(self, "jobs_items", None) or []:
                if isinstance(row, dict) and str(row.get("id") or "") == ident and st:
                    row["status"] = st
                    row["state"] = st
                    try:
                        row["text"] = format_activity_row(row, 78)
                        row["line"] = row["text"]
                    except Exception:
                        pass
        self.jobs_msg = _scrub_secrets("[jobs] wait job %s: %s%s" % (
            ident, st or "?", " (timeout)" if timed_out else ""), 200)
        self._jobs_add(self.jobs_msg)
        self._dirty = True
        return bool(ok)

    def wait_selected_job(self, timeout=10):
        return self.jobs_wait_selected(timeout)

    def handle_jobs_command(self, arg=""):
        raw = str(arg or "").strip()
        try:
            parts = shlex.split(raw) if raw else []
        except Exception:
            parts = raw.split()
        sub = parts[0].lower() if parts else ""
        rest = parts[1:]
        usage = ("[jobs] koristi: /jobs [refresh|next|prev|detail|log|cancel|wait]"
                 " ili /jobs show <id> | logs <pid> | kill <pid>")
        tok, base = self._jobs_ctx()
        if sub in ("", "open", "list", "ls"):
            self.open_jobs()
            return True
        if sub in ("refresh", "r"):
            self.jobs_open = True
            self.refresh_jobs()
            if getattr(self, "jobs_error", ""):
                self._jobs_add("[jobs] greska: %s"
                               % truncate(_scrub_secrets(str(self.jobs_error)), 300))
            return True
        if sub in ("next", "n"):
            self.jobs_move(1)
            return True
        if sub in ("prev", "p", "back", "previous"):
            self.jobs_move(-1)
            return True
        if sub in ("first", "top", "g"):
            self.jobs_move(-10 ** 9)
            return True
        if sub in ("last", "bottom", "G"):
            self.jobs_move(10 ** 9)
            return True
        if sub in ("show", "detail", "l", "enter"):
            if rest:
                jid = rest[0]
                try:
                    r = get_bg_job(jid, tok, base)
                except Exception as e:
                    r = {"ok": False, "err": str(e)[:160]}
                self._jobs_add("[jobs] " + "\n".join(format_job_detail(r)))
                return True
            self.jobs_show_detail()
            return True
        if sub in ("log", "logs", "output", "tail"):
            if rest:
                r = process_action_api("output", pid=rest[0], tail=100,
                                       timeout=10, token=tok, base=base,
                                       sid=getattr(self, "sid", ""))
                self._jobs_add("[jobs] " + "\n".join(format_process_detail(r)))
                return True
            self.jobs_show_detail()
            return True
        if sub == "kill":
            if not rest or not str(rest[0]).isdigit():
                self._jobs_add("[jobs] koristi: /jobs kill <pid>")
                return True
            r = process_action_api("kill", pid=int(rest[0]), token=tok, base=base,
                                       sid=getattr(self, "sid", ""))
            ok = _api_result_ok(r)
            self._jobs_add(_scrub_secrets("[jobs] kill %s: %s" % (
                rest[0], "ok" if ok else _api_result_err(r)), 200))
            return True
        if sub in ("cancel", "c", "stop"):
            if rest:
                jid = rest[0]
                known = None
                items = getattr(self, "jobs_items", None)
                if isinstance(items, list):
                    for i in items:
                        if isinstance(i, dict) and str(i.get("id") or "") == jid:
                            known = i
                            break
                if known is None:
                    if jid.isdigit():
                        known = {"kind": "proc", "id": jid, "pid": int(jid)}
                    else:
                        known = {"kind": "job", "id": jid}
                try:
                    r = self._cancel_item(known)
                except Exception as e:
                    r = {"ok": False, "err": str(e)[:160]}
                ok = _api_result_ok(r)
                self._jobs_add(_scrub_secrets("[jobs] cancel %s: %s" % (
                    jid, "ok" if ok else _api_result_err(r)), 200))
                if ok and getattr(self, "jobs_open", False):
                    try:
                        self.refresh_jobs()
                    except Exception:
                        pass
                return True
            self.jobs_cancel_selected()
            return True
        if sub in ("wait", "w"):
            if rest:
                target = rest[0]
                secs = 10.0
                if len(rest) > 1:
                    try:
                        secs = float(rest[1])
                    except Exception:
                        secs = 10.0
                secs = max(0.0, min(10.0, secs))
                items = getattr(self, "jobs_items", None)
                idx = -1
                if isinstance(items, list):
                    for i, it in enumerate(items):
                        if not isinstance(it, dict):
                            continue
                        vals = [str(it.get(k)) for k in ("id", "pid") if it.get(k) is not None]
                        if target in vals:
                            idx = i
                            break
                if idx >= 0:
                    self.jobs_idx = idx
                    self.jobs_wait_selected(secs)
                    return True
                if target.isdigit():
                    r = process_action_api(
                        "wait", pid=int(target), tail=100,
                        timeout=max(1, int(round(secs))) if secs > 0 else 1,
                        token=tok, base=base, sid=getattr(self, "sid", ""))
                    self._jobs_add("[jobs] " + "\n".join(format_process_detail(r)))
                    return True
                last, timed_out = self._jobs_wait_job_id(target, secs, tok, base)
                self._jobs_add("[jobs] " + "\n".join(format_job_detail(last)))
                return True
            self.jobs_wait_selected()
            return True
        self._jobs_add(usage)
        return True

    def restore_session(self, sid):
        """Set sid and return log: server GET /session, otherwise local index.

        Enriched parity resume: reasoning collapsed, tool steps, receipts summary,
        pending_edits count, active/live partial, name and model_override.
        """
        sid = str(sid or "").strip()
        if not sid:
            return False
        self.sid = sid
        self.attachments = []
        self._pending_attach_files = []
        self.stream_text = ""
        self.scroll = 0
        self._turn_live = False
        self._committed_turn_id = None
        self.live_partial = ""
        h = session_history(sid, token=getattr(self, "token", ""),
                            base=getattr(self, "base", DEFAULT_BASE))
        if not isinstance(h, dict):
            h = {}
        msgs = h.get("msgs") or []
        meta_lines = []
        # reset per-session pending cache before applying this session's data
        self.approvals_count = 0
        self.pending_edits = []
        # pending edits count (server may return int or list of items)
        if "pending_edits" in h:
            _pe = h.get("pending_edits")
            if isinstance(_pe, list):
                self.pending_edits = list(_pe)
                pend = len(_pe)
            elif isinstance(_pe, dict):
                _pei = _pe.get("items")
                if isinstance(_pei, list):
                    self.pending_edits = list(_pei)
                    pend = len(_pei)
                else:
                    try:
                        pend = int(_pe.get("count") or 0)
                    except Exception:
                        pend = 0
            else:
                try:
                    pend = int(_pe or 0)
                except Exception:
                    pend = 0
            self.approvals_count = pend
            if pend > 0:
                meta_lines.append("[sesija] pending_edits: %d" % pend)
        # name / model_override
        if h.get("name"):
            self.session_name = str(h.get("name"))
            meta_lines.append("[sesija] name: " + self.session_name)
        if h.get("model_override"):
            self.model_override = str(h.get("model_override"))
            meta_lines.append("[sesija] model_override: " + self.model_override)
        # active / live partial
        live_txt = _live_partial_text(h.get("live"))
        if live_txt:
            self.live_partial = live_txt
            meta_lines.append("[live] " + truncate(live_txt, 2000))
        elif h.get("active"):
            meta_lines.append("[sesija] aktivna (live)")
        if msgs:
            old_lines = []
            new_blocks = []
            for m in msgs:
                if not isinstance(m, dict):
                    continue
                content = str(m.get("content") or "")
                role = str(m.get("role") or "")
                kind = "user" if role == "user" else "assistant"
                if role != "user":
                    reasoning = str(m.get("reasoning") or "")
                    if reasoning.strip():
                        nlines = len(reasoning.splitlines() or [reasoning])
                        rtext = "▸ Thinking… (%d lines)" % nlines
                        old_lines.append(rtext)
                        new_blocks.append({"kind": "reasoning", "text": rtext})
                    for sl in _hist_steps_lines(m.get("steps")):
                        old_lines.append(sl)
                        new_blocks.append({"kind": "tool", "text": sl})
                if content:
                    text = ("> " if role == "user" else "") + content
                    old_lines.extend(text.splitlines() or [""])
                    new_blocks.append({"kind": kind, "text": text})
                for rl in _receipts_summary_lines(m):
                    old_lines.append(rl)
                    new_blocks.append({"kind": "dim", "text": rl})
            self.lines = old_lines
            self.blocks = new_blocks
            if meta_lines:
                self.add("\n".join(meta_lines))
            self.add("[sesija] ucitana " + sid)
        else:
            log = local_sid_log(sid)
            self.lines = list(log) if log else []
            self.blocks = [{"kind": "text", "text": ln} for ln in (log or [])]
            if meta_lines:
                self.add("\n".join(meta_lines))
            self.add("[sesija] " + sid + (" (lokalni log)" if log else ""))
        self._persist_sid_safe()
        try:
            self.update_statusline()
        except Exception:
            pass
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

    _NETWORK_SLASH_CMDS = frozenset((
        "approvals", "approve_edit", "deny_edit", "pending_edit", "approve", "deny",
        "plan_show", "plan_build", "plan_reject", "search", "fork", "export",
        "rename", "import", "term", "term_open", "term_input", "term_close",
        "status", "stop", "undo", "permissions", "attach", "worktree", "jobs",
    ))

    def handle_slash(self, text):
        """Execute slash command; network commands run off the UI thread in curses."""
        parsed = parse_slash_command(text)
        if parsed is None:
            return False
        name, _arg = parsed
        # Keep synchronous behavior for headless tests/App.__new__ (no stdscr).
        if (getattr(self, "stdscr", None) is not None and name in self._NETWORK_SLASH_CMDS
                and not getattr(self, "_in_async_slash", False)):
            if getattr(self, "_async_slash_busy", False):
                self.add("[async] prethodna mrežna komanda se izvršava...")
                return True
            self._async_slash_busy = True
            self._dirty = True

            def _worker_slash(_t=text):
                try:
                    self._in_async_slash = True
                    self._handle_slash_impl(_t)
                except Exception as _we:
                    try:
                        self.add("[async] greska: %s" % _scrub_secrets(str(_we)[:160]))
                    except Exception:
                        pass
                finally:
                    self._in_async_slash = False
                    self._async_slash_busy = False
                    self._dirty = True

            threading.Thread(target=_worker_slash, daemon=True).start()
            return True
        return self._handle_slash_impl(text)

    def _handle_slash_impl(self, text):
        """Execute slash command synchronously; return True if recognized."""
        parsed = parse_slash_command(text)
        if parsed is None:
            return False
        name, arg = parsed
        if name == "clear":
            self._clear_transcript()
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
        elif name == "tools":
            if arg:
                self.toggle_tools(arg.strip())
            else:
                self.toggle_tools()
            self.add("[tools] " + ("expanded" if (getattr(self, "tools_expanded", False)
                                                  or bool(getattr(self, "expanded_tools", None)))
                                   else "collapsed"))
        elif name == "reasoning":
            on = self.toggle_reasoning()
            self.add("[reasoning] " + ("expanded" if on else "collapsed"))
        elif name == "diff":
            self.handle_diff_command(arg)
        elif name == "diag":
            self.open_diag()
        elif name == "jobs":
            self.handle_jobs_command(arg)
        elif name == "approvals":
            self.show_approvals()
        elif name in ("approve_edit", "deny_edit"):
            parsed_ae = parse_approve_edit_command(text)
            if parsed_ae is None:
                self.add("[approve_edit] koristi: /approve_edit <id> [session|project] ili /deny_edit <id>")
            elif parsed_ae[0] == "invalid_scope":
                self.add("[approve_edit] nepoznat scope '%s' (once|session|project)" % parsed_ae[2])
            else:
                act, eid, scope = parsed_ae
                self.approve_pending_edit(eid, act, scope or None)
        elif name == "pending_edit":
            eid = str(arg or "").strip()
            if not eid:
                self.add("[pending_edit] koristi: /pending_edit <id>")
            else:
                self.show_pending_edit(eid)
        elif name in ("approve", "deny"):
            aid = str(arg or "").strip()
            if not aid:
                self.add("[approve] koristi: /approve <id> ili /deny <id>")
            else:
                self.add(self._approval_command(name, aid))
        elif name == "plan":
            self.handle_plan_toggle(arg)
        elif name == "build":
            self.set_agent_mode("build")
        elif name == "plan_show":
            self.show_plan(arg)
        elif name == "plan_build":
            self.build_plan(arg)
        elif name == "plan_reject":
            self.reject_plan(arg)
        elif name == "search":
            self.search_sessions_cmd(arg)
        elif name == "fork":
            self.fork_session_cmd(arg)
        elif name == "export":
            self.export_session_cmd(arg)
        elif name == "rename":
            self.rename_session_cmd(arg)
        elif name == "import":
            self.import_session_cmd(arg)
        elif name in ("term", "term_open", "term_input", "term_close"):
            self.handle_term_command(name, arg)
        elif name == "attach":
            self._attach_command(arg)
        elif name == "detach":
            self._detach_command(arg)
        elif name == "attachments":
            self._attachments_list()
        elif name == "lang":
            if str(arg or "").strip():
                self.set_lang(arg)
            else:
                self.add(tr("lang_current", self._lang(), code=self._lang()))
        elif name == "worktree":
            self.handle_worktree(arg)
        return True

    def handle_worktree(self, arg=""):
        """Handle '/worktree [status|diff|test [cmd]|merge [confirm] [cleanup]|reject|remove]'."""
        raw = str(arg or "").strip()
        try:
            toks = shlex.split(raw) if raw else []
        except Exception:
            toks = raw.split()
        sub = (toks[0].lower() if toks else "status")
        rest = toks[1:]
        token = getattr(self, "token", "") or ""
        base = getattr(self, "base", DEFAULT_BASE)
        sid = getattr(self, "sid", "") or ""

        def _scr(s, lim=400):
            try:
                t = _scrub_secrets(str(s or ""))
            except Exception:
                t = str(s or "")
            return truncate(t, lim)

        def _err_txt(r, pay=None):
            if isinstance(pay, dict) and pay.get("err"):
                return _scr(pay.get("err"))
            e = str((r or {}).get("err") or "")
            try:
                j = json.loads(e)
                if isinstance(j, dict) and j.get("err"):
                    return _scr(j.get("err"))
            except Exception:
                pass
            if e:
                return _scr(e)
            return "HTTP %s" % (r or {}).get("status", "?")

        def _payload(r):
            if not isinstance(r, dict):
                return None
            d = r.get("data")
            if isinstance(d, dict):
                return d
            e = r.get("err")
            if isinstance(e, str) and e.startswith("{"):
                try:
                    j = json.loads(e)
                    if isinstance(j, dict):
                        return j
                except Exception:
                    pass
            return None

        if sub in ("", "status"):
            r = worktree_action(sid, "status", token=token, base=base)
            pay = _payload(r)
            if not isinstance(pay, dict) or not r.get("ok"):
                self.add("[worktree] greska: %s" % _err_txt(r, pay))
                return r
            wpath = str(pay.get("worktree") or "")
            branch = str(pay.get("branch") or "")
            repo = str(pay.get("repo") or "")
            self.add("[worktree] %s branch=%s repo=%s"
                     % (_scr(wpath or "(none)", 240), _scr(branch or "-", 100),
                        _scr(repo or "-", 240)))
            gi = pay.get("git")
            if isinstance(gi, dict):
                if gi.get("ok"):
                    cnt = gi.get("counts") if isinstance(gi.get("counts"), dict) else {}
                    if gi.get("clean"):
                        self.add(truncate(_scr("[worktree] git: clean (%s)" % (gi.get("branch") or "-")), 240))
                    else:
                        self.add(_scr("[worktree] git: changed total=%s staged=%s unstaged=%s untracked=%s"
                                      % (cnt.get("total", len(gi.get("changes") or [])),
                                         cnt.get("staged", 0), cnt.get("unstaged", 0),
                                         cnt.get("untracked", 0)), 240))
                        for ch in (gi.get("changes") or [])[:12]:
                            if isinstance(ch, dict):
                                self.add("  %s %s" % (_scr(ch.get("status") or "  ", 4),
                                                      _scr(ch.get("path") or "", 200)))
                else:
                    self.add("[worktree] git greska: %s" % _scr(gi.get("err") or "git error"))
            return pay
        if sub == "diff":
            r = worktree_action(sid, "diff", token=token, base=base)
            pay = _payload(r)
            if not isinstance(pay, dict) or not r.get("ok") or pay.get("ok") is False:
                self.add("[worktree] greska: %s" % _err_txt(r, pay))
                return r
            lines = str(pay.get("diff") or "").splitlines()[:400]
            self.worktree_diff_lines = lines
            self.open_worktree_diff(lines)
            files = pay.get("files") if isinstance(pay.get("files"), list) else []
            stat = str(pay.get("stat") or "")
            plus = minus = 0
            try:
                mi = re.search(r"(\d+) insertions?", stat)
                md = re.search(r"(\d+) deletions?", stat)
                plus = int(mi.group(1)) if mi else 0
                minus = int(md.group(1)) if md else 0
            except Exception:
                pass
            self.add(_scr("[worktree] diff: %d files, +%d -%d" % (len(files), plus, minus), 240))
            return pay
        if sub == "test":
            _parts = raw.split(None, 1) if raw else []
            cmd_s = (_parts[1].strip() if len(_parts) > 1 else "")
            kw = {}
            if cmd_s:
                kw["cmd"] = cmd_s
            r = worktree_action(sid, "test", token=token, base=base, **kw)
            pay = _payload(r)
            if not isinstance(pay, dict) or "rc" not in pay:
                self.add("[worktree] greska: %s" % _err_txt(r, pay))
                return r
            to_s = " (timeout)" if pay.get("timeout") else ""
            self.add(_scr("[worktree] test rc=%s ms=%s%s"
                          % (pay.get("rc"), pay.get("ms", 0), to_s), 200))
            out_tail = str(pay.get("stdout_tail") or "").splitlines()
            err_tail = str(pay.get("stderr_tail") or "").splitlines()
            for ln in out_tail[-40:]:
                self.add(_scr(ln, 400))
            for ln in err_tail[-20:]:
                self.add(_scr(ln, 400))
            return pay
        if sub == "merge":
            low = [x.lower() for x in rest]
            cleanup = ("cleanup" in low) or ("--cleanup" in low)
            r = worktree_action(sid, "merge", token=token, base=base, cleanup=cleanup)
            pay = _payload(r)
            if isinstance(pay, dict) and pay.get("ok") and pay.get("merged"):
                self.add(_scr("[worktree] merged %s" % (pay.get("commit") or "?"), 200))
                if pay.get("cleaned"):
                    self.add("[worktree] cleanup: worktree uklonjen")
                return pay
            if isinstance(pay, dict) and pay.get("ok") and not pay.get("merged"):
                self.add(_scr("[worktree] %s" % (pay.get("note") or "nothing to merge"), 200))
                return pay
            if isinstance(pay, dict) and pay.get("conflict"):
                files = pay.get("files") if isinstance(pay.get("files"), list) else []
                self.add(_scr("[worktree] conflict: %s" % (", ".join(str(f) for f in files[:10])
                                                           or _err_txt(r, pay)), 300))
                return pay
            if isinstance(pay, dict) and pay.get("dirty"):
                self.add("[worktree] dirty: %s" % _scr(pay.get("err") or "repo has uncommitted changes"))
                return pay
            self.add("[worktree] greska: %s" % _err_txt(r, pay))
            return r
        if sub in ("reject", "remove"):
            r = worktree_action(sid, "reject", token=token, base=base)
            pay = _payload(r)
            if isinstance(pay, dict) and pay.get("ok"):
                self.add(_scr("[worktree] rejected %s" % (pay.get("removed") or ""), 240))
                return pay
            self.add("[worktree] greska: %s" % _err_txt(r, pay))
            return r
        self.add("[worktree] koristi: /worktree [status|diff|test [cmd]|merge [confirm] [cleanup]|reject|remove]")
        return None

    def _attach_command(self, arg=""):
        lg = self._lang()
        path_arg = str(arg or "").strip()
        if len(path_arg) >= 2 and path_arg[0] == path_arg[-1] and path_arg[0] in ("'", '"'):
            path_arg = path_arg[1:-1].strip()
        if not path_arg:
            self.add(tr("attach_usage", lg))
            return None
        token = getattr(self, "token", "") or ""
        r = upload_attachment(path_arg, getattr(self, "sid", ""),
                              token=token,
                              base=getattr(self, "base", DEFAULT_BASE))
        if not isinstance(r, dict):
            r = {"ok": False, "err": "invalid response"}
        if r.get("ok"):
            fn = str(r.get("filename") or "")
            att = dict(r)
            att["filename"] = fn
            try:
                att.setdefault("size", 0)
                att["size"] = int(att.get("size") or 0)
            except Exception:
                att["size"] = 0
            att.setdefault("mime_type", "application/octet-stream")
            att["is_image"] = bool(att.get("is_image",
                                           str(att.get("mime_type", "")).startswith("image/")))
            att["is_audio"] = bool(att.get("is_audio",
                                           str(att.get("mime_type", "")).startswith("audio/")))
            cur = getattr(self, "attachments", None)
            if not isinstance(cur, list):
                cur = []
            cur = [a for a in cur
                   if not (isinstance(a, dict) and a.get("filename") == fn)]
            cur.append(att)
            self.attachments = cur
            self.add(tr("attach_ok", lg, filename=fn, size=att.get("size", 0),
                        mime=att.get("mime_type", "")))
            return att
        err = str(r.get("err") or "upload failed")
        err = _scrub_error(err, token)
        try:
            err = _scrub_secrets(err)
        except Exception:
            pass
        self.add(tr("attach_err", lg, err=err))
        return None

    def _detach_command(self, arg=""):
        lg = self._lang()
        cur = getattr(self, "attachments", None)
        if not isinstance(cur, list):
            cur = []
        name = str(arg or "").strip()
        if not name or name.lower() == "all":
            n = len(cur)
            self.attachments = []
            if n:
                self.add(tr("detach_all", lg, n=n))
            else:
                self.add(tr("detach_none", lg))
            return n
        keep = [a for a in cur
                if not (isinstance(a, dict) and a.get("filename") == name)]
        if len(keep) < len(cur):
            self.attachments = keep
            self.add(tr("detach_removed", lg, name=name))
            return 1
        self.add(tr("detach_missing", lg, name=name))
        return 0

    def _attachments_list(self):
        lg = self._lang()
        cur = getattr(self, "attachments", None)
        if not isinstance(cur, list) or not cur:
            self.add(tr("attachments_none", lg))
            return []
        self.add(tr("attachments_header", lg, n=len(cur)))
        rows = []
        for a in cur:
            if not isinstance(a, dict):
                continue
            line = "  - %s (%s B, %s)" % (
                a.get("filename") or "?", a.get("size", 0),
                a.get("mime_type") or "?")
            rows.append(line)
            self.add(line)
        return rows

    def set_lang(self, name):
        lg = normalize_lang(name)
        if not lg:
            self.add(tr("lang_invalid", self._lang(), val=str(name or "").strip()))
            return None
        self.lang = lg
        try:
            self._persist_config()
        except Exception:
            pass
        self.add(tr("lang_set", lg, code=lg))
        return lg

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
        return palette_commands(self.palette_filter, lang=self._lang())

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
            self.handle_slash("/approvals")
        elif cid == "plan":
            self.handle_slash("/plan")
        elif cid == "build":
            self.handle_slash("/build")
        elif cid == "plan_show":
            self.handle_slash("/plan_show")
        elif cid == "plan_build":
            self.handle_slash("/plan_build")
        elif cid == "plan_reject":
            self.handle_slash("/plan_reject")
        elif cid == "search_sessions":
            self.handle_slash("/search " + str(getattr(self, "last_search_query", "") or ""))
        elif cid == "fork_session":
            self.handle_slash("/fork")
        elif cid == "export_session":
            self.handle_slash("/export")
        elif cid == "attach":
            self.handle_slash("/attach")
        elif cid == "attachments":
            self.handle_slash("/attachments")
        elif cid == "lang":
            self.handle_slash("/lang " + ("en" if self._lang() == "bs" else "bs"))
        elif cid == "worktree":
            self.handle_slash("/worktree")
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
            self._clear_transcript()
        elif cid == "help":
            self.help_open = True
        elif cid == "tools":
            self.toggle_tools()
        elif cid == "reasoning":
            self.toggle_reasoning()
        elif cid == "diff":
            self.open_diff()
        elif cid == "diag":
            self.open_diag()
        elif cid == "jobs":
            self.handle_slash("/jobs")
        elif cid == "quit":
            self.running = False
            return False
        return True

    def new_session(self):
        self._persist_sid()
        self.sid = new_sid()
        self.attachments = []
        self._pending_attach_files = []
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
        """Single stream_chat_events POST per send (no duplicate chat() fallback)."""
        def on_event(ev):
            self.q.put(("sse", ev))

        pm = str(getattr(self, "permission_mode", "") or "").strip().lower()
        if hasattr(self, "agent_mode"):
            agent_mode = normalize_agent_mode(getattr(self, "agent_mode", "build")) or "build"
        else:
            agent_mode = "plan" if pm == "plan" else "build"
        files = getattr(self, "_pending_attach_files", None)
        if files is None:
            try:
                cur_atts = getattr(self, "attachments", None) or []
                files = [str(a.get("filename")) for a in cur_atts
                         if isinstance(a, dict) and a.get("filename")]
                if files:
                    self.attachments = []
            except Exception:
                files = []
        if isinstance(files, str):
            files = [files]
        try:
            files = [str(f) for f in (files or []) if str(f or "").strip()]
        except Exception:
            files = []
        self._pending_attach_files = None
        try:
            stream_kw = {
                "model": (getattr(self, "model", None) or None),
                "agent_mode": agent_mode,
                "token": getattr(self, "token", ""),
                "base": getattr(self, "base", ""),
                "on_event": on_event,
            }
            if files:
                stream_kw["files"] = files
            r = stream_chat_events(
                text, getattr(self, "sid", ""),
                **stream_kw
            )
        except Exception as e:
            msg = "greška: %s" % e
            self.q.put(("error", msg))
            self.q.put(("turn_done", {"ok": False, "state": new_turn_state(),
                                      "final": "", "error": msg}))
            return
        if not isinstance(r, dict):
            r = {"ok": False, "state": new_turn_state(), "final": "",
                 "error": "invalid response"}
        err = r.get("error")
        if err or r.get("ok") is False:
            self.q.put(("error", str(err or "stream error")))
        self.q.put(("turn_done", r))

    def _turn_seen_set(self):
        s = getattr(self, "_turn_seen", None)
        if not isinstance(s, set):
            s = set()
            self._turn_seen = s
        return s

    def _sync_turn_metrics(self, state):
        """Update ctx_pct/cost/statusline from reducer state (guarded)."""
        if not isinstance(state, dict):
            return
        ctx = state.get("ctx_pct")
        if isinstance(ctx, (int, float)) and not isinstance(ctx, bool):
            self.ctx_pct = ctx
        cost = state.get("cost_usd")
        has_cost = False
        if cost is not None:
            try:
                has_cost = _as_float(cost) > 0
            except Exception:
                has_cost = False
        if not has_cost:
            receipts = state.get("receipts")
            if isinstance(receipts, list) and receipts:
                has_cost = True
            usage = state.get("usage")
            if isinstance(usage, dict) and ("cost_usd" in usage or "cost" in usage):
                has_cost = True
            if not has_cost:
                for e in state.get("events") or []:
                    if not isinstance(e, dict):
                        continue
                    t = _norm_event_type(e)
                    if t in ("result_meta", "done", "step_receipt"):
                        if e.get("cost_usd") is not None:
                            has_cost = True
                            break
                        eu = e.get("usage")
                        if isinstance(eu, dict) and (eu.get("cost_usd") is not None
                                                     or eu.get("cost") is not None):
                            has_cost = True
                            break
        if has_cost and cost is not None:
            try:
                self.cost = _as_float(cost, _as_float(getattr(self, "cost", 0.0)))
            except Exception:
                pass
        try:
            fn = getattr(self, "update_statusline", None)
            if callable(fn):
                kw = {}
                if isinstance(ctx, (int, float)) and not isinstance(ctx, bool):
                    kw["ctx_pct"] = ctx
                if has_cost and cost is not None:
                    kw["cost"] = getattr(self, "cost", None)
                if kw:
                    fn(**kw)
        except Exception:
            pass

    def _apply_turn_event(self, ev):
        """Reduce one SSE event into current turn state; structured blocks render it."""
        if not isinstance(ev, dict):
            return False
        state = getattr(self, "turn_state", None)
        if not isinstance(state, dict):
            state = new_turn_state()
            self.turn_state = state
        if getattr(self, "_committed_turn_id", None) == id(state):
            # new live events after a committed turn instance
            self._committed_turn_id = None
        self._turn_live = True
        handled = reduce_turn_event(state, ev)
        try:
            self.stream_text = str(state.get("text") or "")[-STREAM_CAP:]
        except Exception:
            pass
        try:
            self._sync_turn_metrics(state)
        except Exception:
            pass
        try:
            t = _norm_event_type(ev)
            if t in ("edit_pending", "pending_edit", "approval_request", "pending"):
                self._pending_seen = True
            if t == "phase":
                ph = str(state.get("phase") or "")
                key = "phase:" + ph
                if ph and key not in self._turn_seen_set():
                    self._turn_seen_set().add(key)
                    self.add("[phase] " + ph)
            elif t == "error":
                self._show_turn_error(ev)
        except Exception:
            pass
        self._dirty = True
        return handled

    def _show_turn_error(self, val):
        if isinstance(val, dict):
            msg = val.get("error") or val.get("err") or val.get("message") or ""
        else:
            msg = val
        msg = str(msg or "greska").strip() or "greska"
        if msg == getattr(self, "_last_stream_error", ""):
            return
        self._last_stream_error = msg
        self.add("[greska] " + truncate(msg, 400))

    def _commit_blocks(self, blocks, final=""):
        """Append structured turn blocks to committed transcript (blocks + lines)."""
        if not blocks:
            return
        lines = getattr(self, "lines", None)
        if not isinstance(lines, list):
            lines = []
            self.lines = lines
        cur = getattr(self, "blocks", None)
        if not isinstance(cur, list):
            cur = []
            self.blocks = cur
        for b in blocks:
            if not isinstance(b, dict):
                continue
            kind = str(b.get("kind") or "text")
            text = str(b.get("text") or "")
            # preserve old no-duplicate-final behavior
            if (kind == "assistant" and final and text == final
                    and lines and lines[-1] == final):
                continue
            cur.append({"kind": kind, "text": text})
            for ln in text.splitlines() or [""]:
                lines.append(ln)
        self.blocks = cur[-2000:]
        self.lines = lines[-2000:]

    def _finish_turn(self, stdscr=None, result=None, commit_final=True):
        state = getattr(self, "turn_state", None)
        res_state = result.get("state") if isinstance(result, dict) else None
        if isinstance(res_state, dict):
            state = res_state
        if isinstance(state, dict):
            finalize_turn_state(state)
            # reasoning defaults to collapsed at turn end
            state["reasoning_expanded"] = False
            self.reasoning_expanded = False
            self.turn_state = state
        final = ""
        if isinstance(result, dict):
            final = str(result.get("final") or "")
            if not final and isinstance(result.get("state"), dict):
                st = result["state"]
                final = str(st.get("say") or st.get("text") or "")
        if not final and isinstance(state, dict):
            final = str(state.get("say") or state.get("text") or "")
        if isinstance(state, dict):
            try:
                self._sync_turn_metrics(state)
            except Exception:
                pass
        committed_now = False
        if commit_final:
            already = (isinstance(state, dict) and
                       getattr(self, "_committed_turn_id", None) == id(state))
            if not already:
                if isinstance(state, dict) and final and not (state.get("say") or state.get("text")):
                    state["say"] = final
                    state["text"] = final
                if isinstance(state, dict):
                    blocks = render_turn_blocks(
                        state,
                        expanded_tools=self._expanded_tools_value(),
                        reasoning_expanded=False,
                    )
                    self._commit_blocks(blocks, final=final)
                    self._committed_turn_id = id(state)
                else:
                    lines = getattr(self, "lines", None)
                    stream_text = str(getattr(self, "stream_text", "") or "")
                    if final:
                        if not (isinstance(lines, list) and lines and lines[-1] == final):
                            self.add(final)
                    elif stream_text:
                        self.add(stream_text)
                self.stream_text = ""
                committed_now = True
            elif result is not None:
                self.stream_text = ""
        else:
            # legacy done/reply paths already appended stream/reply text
            self._turn_live = False
            if isinstance(state, dict):
                self._committed_turn_id = id(state)
        self._turn_live = False
        self.busy = False
        self._dirty = True
        try:
            self._persist_sid()
        except Exception:
            pass
        ctx = state.get("ctx_pct") if isinstance(state, dict) else None
        cost = state.get("cost_usd") if isinstance(state, dict) else None
        try:
            kw = {}
            if isinstance(ctx, (int, float)) and not isinstance(ctx, bool):
                kw["ctx_pct"] = ctx
            if cost is not None:
                cur_cost = getattr(self, "cost", None)
                if _as_float(cost) > 0 or cur_cost is not None:
                    kw["cost"] = _as_float(cost)
            if kw:
                self.update_statusline(**kw)
            else:
                self.update_statusline()
        except Exception:
            pass
        if isinstance(result, dict) and result.get("error"):
            self._show_turn_error(result.get("error"))
        # plan card when turn_done carries plan_id/plan_path
        try:
            plan = {}
            if isinstance(state, dict) and isinstance(state.get("plan"), dict):
                plan = state.get("plan")
            pid = str(plan.get("plan_id") or
                      (state.get("plan_id") if isinstance(state, dict) else "") or
                      (result.get("plan_id") if isinstance(result, dict) else "") or "").strip()
            ppath = str(plan.get("plan_path") or
                        (state.get("plan_path") if isinstance(state, dict) else "") or
                        (result.get("plan_path") if isinstance(result, dict) else "") or "").strip()
            if pid or ppath:
                self.plan_id = pid
                self.plan_path = ppath
                key = (pid, ppath)
                if getattr(self, "_plan_card_key", None) != key:
                    self._plan_card_key = key
                    ptext = str(plan.get("plan") or plan.get("text") or "") if isinstance(plan, dict) else ""
                    self.add("\n".join(plan_card_lines(pid, ppath, ptext)), kind="plan")
        except Exception:
            pass
        # refresh pending edits on turn_done if pending events seen
        try:
            sp = state.get("pending") if isinstance(state, dict) else None
            if getattr(self, "_pending_seen", False) or (isinstance(sp, list) and sp):
                self._pending_seen = False
                fn = getattr(self, "refresh_pending_edits", None)
                if callable(fn):
                    fn(silent=True)
        except Exception:
            pass
        try:
            self._maybe_beep(stdscr)
        except Exception:
            pass

    def _drain_queue(self, stdscr=None):
        q = getattr(self, "q", None)
        if q is None:
            return
        try:
            while True:
                try:
                    kind, val = q.get_nowait()
                except Exception:
                    break
                if kind == "chunk":
                    self.stream_text = str(getattr(self, "stream_text", "") or "") + str(val or "")
                    self._dirty = True
                elif kind == "sse":
                    self._apply_turn_event(val)
                elif kind == "done":
                    if getattr(self, "stream_text", ""):
                        self.add(self.stream_text)
                    self.stream_text = ""
                    self._finish_turn(stdscr, None, commit_final=False)
                elif kind == "reply":
                    if getattr(self, "stream_text", ""):
                        self.add(self.stream_text)
                        self.stream_text = ""
                    self.add(val)
                    self._finish_turn(stdscr, None, commit_final=False)
                elif kind == "turn_done":
                    self._finish_turn(stdscr, val)
                elif kind == "error":
                    self._show_turn_error(val)
                    self.busy = False
                    self._turn_live = False
                    self._dirty = True
                elif kind == "status":
                    if isinstance(val, dict):
                        try:
                            self.update_statusline(ctx_pct=val.get("ctx_pct"),
                                                   cost=val.get("cost"))
                        except Exception:
                            pass
                elif kind == "shell_line":
                    self.add(_scrub_secrets(str(val)), kind="shell")
                elif kind == "shell_done":
                    if isinstance(val, dict):
                        self.shell_busy = False
                        self.shell_rc = val.get("rc")
                        self.add(_scrub_secrets(format_shell_result(
                            val.get("rc"), val.get("out") or "",
                            val.get("error") or "", val.get("dur_s"))))
                self._dirty = True
        except queue.Empty:
            pass
        except Exception:
            pass
        try:
            if bool(getattr(self, "busy", False)):
                fn = getattr(self, "update_statusline", None)
                if callable(fn):
                    fn()
        except Exception:
            pass

    def _overlay_attr(self, style, cp, curses):
        A_BOLD = getattr(curses, "A_BOLD", 0)
        try:
            hc = getattr(curses, "has_colors", None)
            colors_ok = bool(hc()) if callable(hc) else True
        except Exception:
            colors_ok = False
        if not colors_ok:
            return 0
        if style == "add":
            a = cp(7) or cp(2)
            return (a | A_BOLD) if a else 0
        if style == "del":
            a = cp(8) or cp(6)
            return (a | A_BOLD) if a else 0
        if style in ("hunk", "header", "file"):
            a = cp(2)
            return (a | A_BOLD) if a else A_BOLD
        if style == "dim":
            return cp(3) or getattr(curses, "A_DIM", 0)
        if style == "job":
            a = cp(6) or cp(3)
            return (a | A_BOLD) if a else 0
        if style == "sub":
            a = cp(2)
            return (a | A_BOLD) if a else A_BOLD
        if style == "proc":
            return cp(3) or getattr(curses, "A_DIM", 0)
        if style in ("agent", "text"):
            return cp(1) or 0
        return cp(1) or 0

    def _line_attr(self, kind, line, cp, curses):
        """Per-line curses attr for structured transcript line (color-safe)."""
        A_BOLD = getattr(curses, "A_BOLD", 0)
        A_DIM = getattr(curses, "A_DIM", 0)
        try:
            if kind == "user":
                return (cp(2) | A_BOLD) if cp(2) else A_BOLD
            if kind == "reasoning":
                return (cp(3) | A_DIM) if cp(3) else A_DIM
            if kind == "tool":
                s = str(line or "")
                if s.startswith("✓"):
                    a = cp(7) or cp(2)
                    return (a | A_BOLD) if a else 0
                if s.startswith("✕"):
                    a = cp(8) or cp(6)
                    return (a | A_BOLD) if a else 0
                if s.startswith("…"):
                    return cp(3) | A_DIM
                if s.startswith("  "):
                    return cp(3) or A_DIM
                return cp(5) or cp(1) or 0
            if kind == "diff":
                a = cp(2)
                return (a | A_BOLD) if a else 0
            if kind == "diag":
                s = str(line or "")
                if s.startswith("!"):
                    return (cp(8) or cp(6)) | A_BOLD
                return cp(6) or cp(3) or 0
            if kind == "test":
                s = str(line or "")
                if s.startswith("✓"):
                    a = cp(7) or cp(2)
                    return (a | A_BOLD) if a else 0
                if s.startswith("✕"):
                    a = cp(8) or cp(6)
                    return (a | A_BOLD) if a else 0
                return cp(3) or A_DIM
            if kind == "plan":
                a = cp(2)
                return (a | A_BOLD) if a else A_BOLD
            if kind == "pending":
                return (cp(3) | A_DIM) if cp(3) else A_DIM
            if kind in ("add", "diff_add"):
                return self._overlay_attr("add", cp, curses)
            if kind in ("del", "diff_del"):
                return self._overlay_attr("del", cp, curses)
            if kind in ("hunk", "header", "file"):
                return self._overlay_attr(kind, cp, curses)
            if kind == "dim":
                return self._overlay_attr("dim", cp, curses)
            if kind == "assistant":
                return cp(1) or 0
        except Exception:
            return 0
        return cp(1) or 0

    def _draw_overlay(self, stdscr, title, rows, selected=-1, styles=None):
        """Modal overlay (palette/help/diff/diag) over content; curses-safe."""
        curses = getattr(self, "curses", None)
        if curses is None:
            try:
                import curses
            except Exception:
                return
        try:
            h, w = stdscr.getmaxyx()
        except Exception:
            return
        if h <= 0 or w <= 0:
            return

        def cp(n):
            try:
                fn = getattr(curses, "color_pair", None)
                return fn(n) if callable(fn) else 0
            except Exception:
                return 0

        def put(yy, xx, text, attr=0, width=None):
            try:
                if yy < 0 or yy >= h or xx < 0 or xx >= w:
                    return
                maxw = w - xx
                if width is not None:
                    maxw = min(maxw, width)
                if maxw <= 0:
                    return
                t = truncate(str(text), max(1, maxw))
                stdscr.addnstr(yy, xx, t, max(0, maxw - 1) or len(t), attr)
            except Exception:
                pass

        try:
            bw = max(12, min(w - 2, 78)) if w > 4 else w
            bw = min(bw, w)
            bh = max(3, min(len(rows) + 4, h)) if h > 2 else h
            x = max(0, (w - bw) // 2)
            y = max(0, (h - bh) // 2)
            for i in range(bh):
                put(y + i, 0, " " * max(0, w - 1), cp(1), max(0, w - 1))
            title_line = "+" + title + "-" * max(0, bw - len(title) - 3) + "+"
            put(y, x, title_line, (cp(2) | getattr(curses, "A_BOLD", 0)),
                max(0, bw - 1))
            for i in range(1, bh - 1):
                put(y + i, x, "|", cp(1), 1)
                if x + bw - 2 < w:
                    put(y + i, x + bw - 2, "|", cp(1), 1)
            put(y + bh - 1, x, "-" * max(0, bw - 1), cp(1), max(0, bw - 1))
            max_rows = max(0, bh - 3)
            for i, r in enumerate(rows[:max_rows]):
                yy = y + 1 + i
                style = None
                if isinstance(styles, (list, tuple)) and i < len(styles):
                    style = styles[i]
                if i == selected:
                    attr = cp(4) | getattr(curses, "A_BOLD", 0)
                elif style:
                    attr = self._overlay_attr(style, cp, curses)
                else:
                    attr = cp(1)
                put(yy, x + 2, r, attr, max(0, bw - 4))
        except Exception:
            pass

    def draw(self, stdscr):
        curses = getattr(self, "curses", None)
        if curses is None:
            try:
                import curses
            except Exception:
                return
        try:
            h, w = stdscr.getmaxyx()
        except Exception:
            return
        if h <= 0 or w <= 0:
            return

        def cp(n):
            try:
                fn = getattr(curses, "color_pair", None)
                return fn(n) if callable(fn) else 0
            except Exception:
                return 0

        def put(yy, xx, text, attr=0, width=None):
            try:
                if yy < 0 or yy >= h or xx < 0 or xx >= w:
                    return
                maxw = w - xx
                if width is not None:
                    maxw = min(maxw, width)
                if maxw <= 0:
                    return
                t = truncate(str(text), max(1, maxw))
                stdscr.addnstr(yy, xx, t, max(0, maxw - 1) or len(t), attr)
            except Exception:
                pass

        A_BOLD = getattr(curses, "A_BOLD", 0)
        A_DIM = getattr(curses, "A_DIM", 0)
        A_REVERSE = getattr(curses, "A_REVERSE", 0)
        try:
            stdscr.erase()
            status = getattr(self, "status", "")
            sid = str(getattr(self, "sid", "") or "")
            model = getattr(self, "model", "") or "auto"
            theme = getattr(self, "theme", "")
            head = "GAMA TUI · %s · sid=%s · model=%s · tema=%s" % (
                status, sid[-10:], model, theme)
            pm = getattr(self, "permission_mode", "")
            if pm:
                head += " · perm=%s" % pm
            am = normalize_agent_mode(getattr(self, "agent_mode", "")) or "build"
            head += " · %s" % am.upper()
            sname = str(getattr(self, "session_name", "") or "").strip()
            if sname:
                head += " · name=%s" % truncate(sname, 24)
            mo = str(getattr(self, "model_override", "") or "").strip()
            if mo:
                head += " · override=%s" % truncate(mo, 24)
            put(0, 0, head, cp(2) | A_BOLD, max(0, w - 1))
            logh = max(2, h - 5)
            styled = self.display_styled_lines()
            scroll = max(0, _as_int(getattr(self, "scroll", 0), 0))
            visible = styled[max(0, len(styled) - logh - scroll):
                             len(styled) - scroll] if scroll else styled[-logh:]
            for i, (ln, kind) in enumerate(visible[-logh:]):
                attr = self._line_attr(kind, ln, cp, curses)
                put(1 + i, 0, ln, attr, max(0, w - 1))
            put(h - 4, 0, "-" * max(0, w - 1), cp(3), max(0, w - 1))
            # input with horizontal scroll around cursor (arrows/Home/End)
            inp = str(getattr(self, "input", "") or "")
            avail = max(1, w - 3)
            cur = min(max(_as_int(getattr(self, "cursor", 0), 0), 0), len(inp))
            start = cur - avail + 1 if cur >= avail else 0
            start = max(0, start)
            view = inp[start:start + avail]
            prompt = "> " + view
            put(h - 3, 0, prompt, cp(2) | A_BOLD, max(0, w - 1))
            overlays = (bool(getattr(self, "help_open", False))
                        or bool(getattr(self, "sessions_open", False))
                        or bool(getattr(self, "palette_open", False))
                        or bool(getattr(self, "diff_open", False))
                        or bool(getattr(self, "diag_open", False))
                        or bool(getattr(self, "jobs_open", False))
                        or bool(getattr(self, "approvals_open", False))
                        or bool(getattr(self, "preview_open", False)))
            if not overlays and h - 3 >= 0:
                col = 2 + (cur - start)
                try:
                    stdscr.move(h - 3, max(0, min(col, w - 2)))
                except Exception:
                    pass
            kb = getattr(self, "keybinds", None)
            if not isinstance(kb, dict) or not kb:
                kb = KEYBIND_DEFAULTS
            foot = ("Enter pošalji · %s paleta · %s pomoć · %s model · %s nova"
                    " · %s stats · %s approvals · %s sesije · %s tema"
                    " · %s alati · %s misli · %s diff · PgUp/PgDn"
                    % (kb.get("palette", "^P"), kb.get("help", "?"),
                       kb.get("model", "F2"), kb.get("new", "F3"),
                       kb.get("stats", "F4"), kb.get("approvals", "F5"),
                       kb.get("sessions", "F6"), kb.get("theme", "^T"),
                       kb.get("tools", "^O"), kb.get("reasoning", "^R"),
                       kb.get("diff", "d")))
            put(h - 2, 0, foot, cp(3) | A_DIM, max(0, w - 1))
            stat = render_statusline(self.status_state(), "concise")
            attr = cp(4) if bool(getattr(self, "busy", False)) else cp(3)
            put(h - 1, 0, stat, attr | A_REVERSE, max(0, w - 1))
            if getattr(self, "jobs_open", False):
                items = getattr(self, "jobs_items", None)
                if not isinstance(items, list):
                    items = []
                detail = _activity_detail_lines(getattr(self, "jobs_detail", None))
                try:
                    bw = max(12, min(w - 2, 78)) if w > 4 else w
                    nrows_hint = len(detail) if detail else max(1, len(items))
                    bh = max(3, min(nrows_hint + 4, h)) if h > 2 else h
                    max_rows = max(0, bh - 3)
                except Exception:
                    bw = max(12, min(w - 2, 78)) if w > 4 else w
                    max_rows = 10
                sc = max(0, _as_int(getattr(self, "jobs_scroll", 0), 0))
                if detail:
                    title = "Detalj: %s (Esc nazad)" % truncate(
                        _scrub_secrets(str(getattr(self, "jobs_detail_id", "") or "?")), 40)
                    if max_rows > 0:
                        sc = max(0, min(sc, max(0, len(detail) - max_rows)))
                    else:
                        sc = 0
                    self.jobs_scroll = sc
                    rows = detail[sc:sc + max_rows] if max_rows > 0 else []
                    if not rows:
                        rows = list(detail[:max_rows]) if (max_rows > 0 and detail) else []
                    if not rows:
                        rows = ["(nema detalja)"]
                    self._draw_overlay(stdscr, title, rows, -1)
                else:
                    title = "Poslovi / procesi (%d)" % len(items)
                    if items:
                        idx = _as_int(getattr(self, "jobs_idx", 0), 0)
                        idx = min(max(idx, 0), len(items) - 1)
                        self.jobs_idx = idx
                        if max_rows > 0:
                            sc = max(0, min(sc, max(0, len(items) - max_rows)))
                            if idx < sc:
                                sc = idx
                            elif idx >= sc + max_rows:
                                sc = idx - max_rows + 1
                            sc = max(0, min(sc, max(0, len(items) - max_rows)))
                        else:
                            sc = 0
                        self.jobs_scroll = sc
                        all_texts = format_activity_rows(items)
                        all_styles = activity_row_styles(items)
                        if max_rows > 0:
                            rows = all_texts[sc:sc + max_rows]
                            styles = all_styles[sc:sc + max_rows]
                        else:
                            rows = []
                            styles = []
                        if not rows:
                            rows = all_texts[:max_rows] if max_rows > 0 else []
                            styles = all_styles[:max_rows] if max_rows > 0 else []
                            sc = 0
                            self.jobs_scroll = 0
                        sel = (idx - sc) if (0 <= idx - sc < len(rows)) else -1
                        if not rows:
                            rows = ["(nema aktivnosti)"]
                            styles = ["dim"]
                            sel = -1
                        self._draw_overlay(stdscr, title, rows, sel,
                                           styles=styles)
                    else:
                        err = str(getattr(self, "jobs_error", "") or "").strip()
                        rows = ["(nema aktivnosti)"]
                        styles = ["dim"]
                        if err:
                            rows.append("greska: %s" % truncate(
                                _scrub_secrets(err), max(8, (bw or 78) - 12)))
                            styles.append("del")
                        self.jobs_scroll = 0
                        self._draw_overlay(stdscr, title, rows, -1,
                                           styles=styles)
            elif getattr(self, "preview_open", False):
                rows = list(getattr(self, "preview_lines", None) or ["(nema)"])
                self._draw_overlay(stdscr, "Pending edit (Esc zatvori)", rows, -1)
            elif getattr(self, "approvals_open", False):
                rows = []
                for it in getattr(self, "pending_edits", None) or []:
                    if not isinstance(it, dict):
                        continue
                    target = it.get("path") or it.get("cmd") or it.get("rule") or ""
                    if it.get("kind") == "cmd":
                        target = "cmd: " + str(target)
                    rows.append("%-18s %-6s %s" % (
                        truncate(it.get("id"), 18),
                        truncate(it.get("kind") or it.get("tool") or "edit", 6),
                        truncate(_scrub_secrets(target), 40)))
                if not rows:
                    rows = ["(nema pending izmjena)"]
                self._draw_overlay(
                    stdscr, "Pending edits (a/s/P/d, Enter=preview)", rows,
                    _as_int(getattr(self, "approvals_idx", 0), 0))
            elif getattr(self, "help_open", False):
                self._draw_overlay(stdscr, "Pomoc / tipke",
                                   list(help_lines(self._lang())), -1)
            elif getattr(self, "sessions_open", False):
                rows = []
                for it in getattr(self, "sessions", None) or []:
                    it = it or {}
                    rows.append("%-30s %s" % (
                        truncate(it.get("sid"), 30),
                        truncate(it.get("title") or it.get("last") or "", 30)))
                if not rows:
                    rows = ["(nema sesija)"]
                self._draw_overlay(stdscr, "Sesije (F6)", rows,
                                   _as_int(getattr(self, "sessions_idx", 0), 0))
            elif getattr(self, "palette_open", False):
                items = self.palette_items()
                rows = ["%-26s %s" % (c[1], c[2]) for c in items] or ["(nema komande)"]
                self._draw_overlay(stdscr, "Komandna paleta", rows,
                                   _as_int(getattr(self, "palette_idx", 0), 0))
            elif getattr(self, "diff_open", False):
                all_rows = self.diff_all_view()
                sections = self.diff_sections()
                didx = _as_int(getattr(self, "diff_file_idx", 0), 0)
                if sections:
                    didx = max(0, min(len(sections) - 1, didx))
                    self.diff_file_idx = didx
                title = diff_title(sections, didx) if sections else "Diff pregled"
                cur_rows = self.diff_view_file()
                m = len(cur_rows)
                try:
                    bw = max(12, min(w - 2, 78)) if w > 4 else w
                    bh = max(3, min((m if m > 0 else 1) + 4, h)) if h > 2 else h
                    max_rows = max(0, bh - 3)
                except Exception:
                    max_rows = 10
                vis = self.diff_visible_lines(max_rows) if m else []
                scroll = max(0, _as_int(getattr(self, "diff_scroll", 0), 0))
                if scroll > 0:
                    title += " (scroll %d)" % scroll
                if not vis:
                    if not all_rows:
                        vis = [("nema promjena", "dim")]
                    elif not sections:
                        vis = all_rows[:max_rows] if max_rows > 0 else []
                rows = [r[0] for r in vis]
                styles = [r[1] for r in vis]
                self._draw_overlay(stdscr, title, rows, -1, styles=styles)
            elif getattr(self, "diag_open", False):
                view = self.diag_view()
                rows = [r[0] for r in view]
                styles = [r[1] for r in view]
                self._draw_overlay(stdscr, "Dijagnostika / testovi", rows, -1,
                                   styles=styles)
            try:
                stdscr.refresh()
            except Exception:
                pass
            self._dirty = False
        except Exception:
            pass

    def handle_key(self, ch, curses_mod=None):
        """Testable key handling for new Batch B toggles/overlays (no curses init).

        Returns True when the key was consumed.
        """
        cm = curses_mod if curses_mod is not None else getattr(self, "curses", None)
        if cm is None:
            try:
                import curses as cm
            except Exception:
                cm = None
        kb = getattr(self, "keybinds", None)
        if not isinstance(kb, dict) or not kb:
            kb = KEYBIND_DEFAULTS
        try:
            action = keybind_action(ch, kb, cm) if cm is not None else None
        except Exception:
            action = None
        # jobs / processes overlay (batch 189) — before diff/other overlays
        if bool(getattr(self, "jobs_open", False)):
            up = getattr(cm, "KEY_UP", None) if cm is not None else None
            down = getattr(cm, "KEY_DOWN", None) if cm is not None else None
            pgup = getattr(cm, "KEY_PPAGE", None) if cm is not None else None
            pgdn = getattr(cm, "KEY_NPAGE", None) if cm is not None else None
            enter = getattr(cm, "KEY_ENTER", None) if cm is not None else None
            detail = bool(_activity_detail_lines(getattr(self, "jobs_detail", None)))
            if isinstance(ch, str) and ch == "\x1b":
                if detail:
                    self.jobs_detail = []
                    self.jobs_detail_id = ""
                    self.jobs_scroll = 0
                    self._dirty = True
                else:
                    self.close_jobs()
            elif isinstance(ch, str) and ch == "q":
                self.close_jobs()
            elif isinstance(ch, str) and ch in ("r",):
                self._jobs_dispatch_async(self.refresh_jobs)
            elif (isinstance(ch, str) and ch == "j") or (down is not None and ch == down):
                self.scroll_jobs(1) if detail else self.jobs_move(1)
            elif (isinstance(ch, str) and ch == "k") or (up is not None and ch == up):
                self.scroll_jobs(-1) if detail else self.jobs_move(-1)
            elif (pgdn is not None and ch == pgdn) or (isinstance(ch, str) and ch in (" ", "\x04")):
                self.scroll_jobs(10) if detail else self.jobs_move(10)
            elif (pgup is not None and ch == pgup) or (isinstance(ch, str) and ch == "b"):
                self.scroll_jobs(-10) if detail else self.jobs_move(-10)
            elif isinstance(ch, str) and ch == "g":
                if detail:
                    self.jobs_scroll = 0
                else:
                    self.jobs_move(-10 ** 9)
                self._dirty = True
            elif isinstance(ch, str) and ch == "G":
                if detail:
                    lines = _activity_detail_lines(getattr(self, "jobs_detail", None))
                    self.jobs_scroll = max(0, len(lines) - 1)
                else:
                    items = getattr(self, "jobs_items", None)
                    if isinstance(items, list) and items:
                        self.jobs_idx = len(items) - 1
                self._dirty = True
            elif (isinstance(ch, str) and ch in ("\n", "\r", "l")) or (enter is not None and ch == enter):
                self._jobs_dispatch_async(self.jobs_show_detail)
            elif isinstance(ch, str) and ch == "c":
                self._jobs_dispatch_async(self.jobs_cancel_selected)
            elif isinstance(ch, str) and ch == "w":
                self._jobs_dispatch_async(lambda: self.jobs_wait_selected(10))
            return True
        # pending edit preview overlay
        if bool(getattr(self, "preview_open", False)):
            if isinstance(ch, str) and ch in ("\x1b", "q", "\n", "\r"):
                self.preview_open = False
                self._dirty = True
            return True
        # approvals / pending edits overlay
        if bool(getattr(self, "approvals_open", False)):
            items = getattr(self, "pending_edits", None) or []
            if isinstance(ch, str) and ch in ("\x1b", "q"):
                self.approvals_open = False
                self._dirty = True
                return True
            up = getattr(cm, "KEY_UP", None) if cm is not None else None
            down = getattr(cm, "KEY_DOWN", None) if cm is not None else None
            if (up is not None and ch == up) or (isinstance(ch, str) and ch == "k"):
                if items:
                    self.approvals_idx = (max(0, _as_int(getattr(self, "approvals_idx", 0), 0)) - 1) % len(items)
                return True
            if (down is not None and ch == down) or (isinstance(ch, str) and ch == "j"):
                if items:
                    self.approvals_idx = (max(0, _as_int(getattr(self, "approvals_idx", 0), 0)) + 1) % len(items)
                return True
            if not items:
                return True
            idx = min(max(_as_int(getattr(self, "approvals_idx", 0), 0), 0), len(items) - 1)
            cur = items[idx] if isinstance(items[idx], dict) else {}
            eid = str(cur.get("id") or "")
            if isinstance(ch, str) and ch in ("\n", "\r"):
                if eid:
                    self.show_pending_edit(eid)
                return True
            if isinstance(ch, str) and ch in ("a", "s", "P", "d"):
                if not eid:
                    return True
                act = {"a": "allow", "s": "session", "P": "project", "d": "deny"}[ch]
                self.approve_pending_edit(eid, act)
                left = getattr(self, "pending_edits", None) or []
                if not left:
                    self.approvals_open = False
                else:
                    self.approvals_idx = min(idx, len(left) - 1)
                return True
            return True
        # diff / diag overlays
        if bool(getattr(self, "diff_open", False)):
            up = getattr(cm, "KEY_UP", None) if cm is not None else None
            down = getattr(cm, "KEY_DOWN", None) if cm is not None else None
            pgup = getattr(cm, "KEY_PPAGE", None) if cm is not None else None
            pgdn = getattr(cm, "KEY_NPAGE", None) if cm is not None else None
            home = getattr(cm, "KEY_HOME", None) if cm is not None else None
            end = getattr(cm, "KEY_END", None) if cm is not None else None
            if isinstance(ch, str) and ch in ("\x1b", "q"):
                self.close_diff()
            elif isinstance(ch, str) and ch in ("n", "]"):
                self.diff_move_file(1)
            elif isinstance(ch, str) and ch in ("p", "["):
                self.diff_move_file(-1)
            elif (down is not None and ch == down) or (isinstance(ch, str) and ch == "j"):
                self.diff_scroll_by(1)
            elif (up is not None and ch == up) or (isinstance(ch, str) and ch == "k"):
                self.diff_scroll_by(-1)
            elif (pgdn is not None and ch == pgdn) or (isinstance(ch, str) and ch in (" ", "\x04")):
                self.diff_scroll_by(10)
            elif (pgup is not None and ch == pgup) or (isinstance(ch, str) and ch == "b"):
                self.diff_scroll_by(-10)
            elif (home is not None and ch == home) or (isinstance(ch, str) and ch == "g"):
                self.diff_scroll_by(-10 ** 9)
            elif (end is not None and ch == end) or (isinstance(ch, str) and ch == "G"):
                self.diff_scroll = max(0, len(self.diff_view()) - 1)
                self._dirty = True
            elif action == "diff":
                self.close_diff()
            return True
        if bool(getattr(self, "diag_open", False)):
            if isinstance(ch, str) and ch in ("\x1b", "q"):
                self.close_diag()
            elif action == "diag":
                self.close_diag()
            return True
        # let run() keep handling existing overlays
        if (bool(getattr(self, "help_open", False))
                or bool(getattr(self, "sessions_open", False))
                or bool(getattr(self, "palette_open", False))):
            return False
        inp = getattr(self, "input", "")
        typing = isinstance(ch, str) and ch.isprintable() and bool(inp)
        if not typing and action in ("tools", "reasoning", "diff", "diag"):
            return bool(self._dispatch_key(action))
        return False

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
            self._clear_transcript()
        elif action == "help":
            self.help_open = True
        elif action == "tools":
            self.toggle_tools()
        elif action == "reasoning":
            self.toggle_reasoning()
        elif action == "diff":
            self.open_diff()
        elif action == "diag":
            self.open_diag()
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
            self._drain_queue(stdscr)
            self.draw(stdscr)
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
            if self.handle_key(ch, curses):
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
                    self.handle_input(text)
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
    ap.add_argument("-c", "--continue", dest="continue_", action="store_true",
                    help="nastavi najnoviju sesiju (latest session)")
    ap.add_argument("-s", "--session", dest="session", default="",
                    help="eksplicitni session id za nastavak (resume)")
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
    resume_sid, _res_err = resolve_cli_session(
        a.continue_, a.session, token=tok, base=a.base)
    if _res_err:
        print(_res_err, file=sys.stderr)
        return 1
    if a.prompt:
        return run_prompt(a.prompt, model=a.model or None, token=tok, base=a.base,
                          sid=resume_sid or None)
    try:
        import curses
    except Exception:
        print("curses nije dostupan", file=sys.stderr)
        return 2
    app = App(tok, a.base, a.model or None, sid=resume_sid or None)
    if resume_sid:
        try:
            app.restore_session(resume_sid)
        except Exception:
            pass
    try:
        curses.wrapper(app.run)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
