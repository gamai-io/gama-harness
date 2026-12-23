"""Registry of slash commands for the GAMA harness (Claude parity).

Contract:
    handle(text, ctx) -> None | dict
      - None when text is not a slash command.
      - dict {ok, say, ...} for known commands.
    ctx is a dict with callables (see HANDLERS) + optional fields "sid"/"session_id"/"cwd".
    handler(ctx, args) takes a list of arguments (shlex); args.raw keeps the original text.

Registry:
    SLASH["/name"] = (min_args, handler, description)
"""

from __future__ import annotations

import json
import shlex
from collections.abc import Callable
from typing import Any

Ctx = dict[str, Any]


class Args(list):
    """Argument list with the original text after the command."""

    def __init__(self, items: Any = (), raw: str = ""):
        super().__init__(items)
        self.raw = raw


Handler = Callable[[Ctx, Args], dict]


class _Unavailable(Exception):
    pass


def _fn(ctx: Ctx, key: str):
    fn = ctx.get(key)
    if not callable(fn):
        raise _Unavailable(key)
    return fn


def _sid(ctx: Ctx) -> str:
    return str(ctx.get("sid") or ctx.get("session_id") or "default")


def _wrap(value: Any, say: str) -> dict:
    if isinstance(value, dict):
        out = dict(value)
        out.setdefault("ok", True)
        out.setdefault("say", say)
        return out
    if value is None:
        return {"ok": True, "say": say}
    text = ", ".join(str(v) for v in value) if isinstance(value, (list, tuple)) else str(value)
    return {"ok": True, "say": text or say}


def _call(ctx: Ctx, key: str, *args: Any, say: str = "") -> dict:
    return _wrap(_fn(ctx, key)(*args), say)


def _h_help(ctx: Ctx, args: Args) -> dict:
    return {"ok": True, "say": help_text(), "table": HELP_TABLE}


def _h_clear(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "clear", _sid(ctx), say="Kontekst je obrisan.")


def _h_compact(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "compact", _sid(ctx), say="Kontekst je sazet.")


def _h_model(ctx: Ctx, args: Args) -> dict:
    sid = _sid(ctx)
    if args:
        name = " ".join(args)
        return _call(ctx, "set_model", sid, name, say="Model: %s" % name)
    getter = ctx.get("model_get")
    if callable(getter):
        return _wrap(getter(sid), "Model nije postavljen.")
    return {"ok": True, "say": "Navedi model: /model <ime>."}


def _h_models(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "models", say="Lista modela.")


def _h_status(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "stats", say="Status.")


def _h_stats(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "stats", say="Statistika.")


def _h_cost(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "cost", _sid(ctx), say="Potrosnja.")


def _h_context(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "context", _sid(ctx), say="Kontekst.")


def _h_mcp(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "mcp_list", say="MCP serveri.")


def _h_permissions(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "permissions", say="Dozvole.")


def _h_allow(ctx: Ctx, args: Args) -> dict:
    subject = " ".join(args)
    return _call(ctx, "allow", subject, say="Dozvoljeno: %s" % subject)


def _h_deny(ctx: Ctx, args: Args) -> dict:
    subject = " ".join(args)
    return _call(ctx, "deny", subject, say="Zabranjeno: %s" % subject)


def _h_undo(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "undo", _sid(ctx), say="Undo.")


def _h_redo(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "redo", _sid(ctx), say="Redo.")


def _h_rewind(ctx: Ctx, args: Args) -> dict:
    n = 1
    if args:
        try:
            n = int(args[0])
        except ValueError:
            return {"ok": False, "say": "Broj koraka mora biti cijeli broj."}
        if n < 1:
            return {"ok": False, "say": "Broj koraka mora biti >= 1."}
    return _call(ctx, "rewind", _sid(ctx), n, say="Vraceno %d koraka." % n)


def _h_stop(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "stop", _sid(ctx), say="Zaustavljeno.")


def _h_sessions(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "sessions", say="Sesije.")


def _h_session(ctx: Ctx, args: Args) -> dict:
    sid = " ".join(args) if args else _sid(ctx)
    return _call(ctx, "session", sid, say="Sesija: %s" % sid)


def _h_new(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "new_session", say="Nova sesija.")


def _h_resume(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "resume", " ".join(args), say="Sesija nastavljena.")


def _h_rename(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "rename", _sid(ctx), " ".join(args), say="Preimenovano.")


def _h_fork(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "fork", _sid(ctx), say="Sesija razdvojena.")


def _h_export(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "export", _sid(ctx), say="Sesija izvezena.")


def _h_share(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "share", _sid(ctx), say="Sesija podijeljena.")


def _h_import(ctx: Ctx, args: Args) -> dict:
    raw = getattr(args, "raw", "") or " ".join(args)
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return {"ok": False, "say": "Neispravan JSON za /import."}
    return _call(ctx, "import_session", data, say="Sesija uvezena.")


def _h_theme(ctx: Ctx, args: Args) -> dict:
    if args:
        name = " ".join(args)
        return _call(ctx, "theme_set", name, say="Tema: %s" % name)
    return _call(ctx, "theme_get", say="Trenutna tema.")


DEFAULT_KEYBINDS = "Ctrl+C stop, Ctrl+L clear, Ctrl+O compact, Ctrl+R redo, Ctrl+Z undo, F1 help"


def _h_keybinds(ctx: Ctx, args: Args) -> dict:
    fn = ctx.get("keybinds")
    if callable(fn):
        return _wrap(fn(), "Precice.")
    return {"ok": True, "say": DEFAULT_KEYBINDS, "keybinds": DEFAULT_KEYBINDS}


def _h_output_style(ctx: Ctx, args: Args) -> dict:
    if args:
        style = " ".join(args)
        return _call(ctx, "output_style_set", style, say="Stil izlaza: %s" % style)
    return _call(ctx, "output_style_get", say="Trenutni stil izlaza.")


def _h_notify(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "notify", " ".join(args), say="Notifikacija poslana.")


def _h_skills(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "skills", say="Skillovi.")


def _h_plugins(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "plugins", say="Pluginovi.")


def _h_hooks(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "hooks", say="Hookovi.")


def _h_tools(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "tools", say="Alati.")


def _h_fleet(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "fleet", say="Flota.")


def _h_jobs(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "jobs", say="Poslovi.")


def _h_inbox(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "inbox", say="Inbox.")


def _h_init(ctx: Ctx, args: Args) -> dict:
    cwd = " ".join(args) if args else str(ctx.get("cwd") or ".")
    try:
        r = _fn(ctx, "init")(cwd)
    except _Unavailable:
        return {"ok": False, "say": "nije dostupno"}
    if isinstance(r, dict):
        return r
    return {"ok": True, "say": "Init: %s" % cwd}


def _h_memory(ctx: Ctx, args: Args) -> dict:
    q = " ".join(args)
    try:
        r = _fn(ctx, "memory")(q)
    except _Unavailable:
        return {"ok": False, "say": "nije dostupno"}
    if isinstance(r, dict):
        out = dict(r)
        if out.get("ok") and not out.get("say"):
            out["say"] = str(out.get("text") or "")[:4000] or "(nema rezultata u memoriji)"
        return out
    return {"ok": True, "say": str(r)[:4000]}


def _h_test(ctx: Ctx, args: Args) -> dict:
    cmd = " ".join(args).strip()
    try:
        r = _fn(ctx, "test")(cmd)
    except _Unavailable:
        return {"ok": False, "say": "nije dostupno"}
    if isinstance(r, dict):
        out = dict(r)
        txt = str(out.get("out") or out.get("say") or out.get("err") or "")[-3000:]
        out.setdefault("say", "Tests rc=%s\n%s" % (out.get("rc"), txt))
        return out
    return {"ok": True, "say": str(r)[:4000]}


def _h_agents(ctx: Ctx, args: Args) -> dict:
    try:
        types = _fn(ctx, "agents")()
    except _Unavailable:
        return {"ok": False, "say": "nije dostupno"}
    lines = []
    for t in (types or []):
        if isinstance(t, dict):
            lines.append("- %s: %s (tools: %s)" % (t.get("type"), t.get("use"), ", ".join(t.get("tools") or [])))
    return {"ok": True, "say": "Subagents (%d):\n%s" % (len(lines), "\n".join(lines)), "agents": types}


def _h_commands(ctx: Ctx, args: Args) -> dict:
    return _h_help(ctx, args)


def _h_opencode(ctx: Ctx, args: Args) -> dict:
    prompt = " ".join(args).strip()
    if not prompt:
        return {"ok": False, "say": "Usage: /opencode <prompt>"}
    try:
        r = _fn(ctx, "opencode")(prompt)
    except _Unavailable:
        return {"ok": False, "say": "opencode CLI nije dostupan"}
    if isinstance(r, dict):
        out = dict(r)
        if not out.get("say"):
            out["say"] = str(out.get("stdout") or out.get("err") or "")[:4000]
        return out
    return {"ok": True, "say": str(r)[:4000]}


def _h_eval(ctx: Ctx, args: Args) -> dict:
    quick = any(a.lower() in ("quick", "--quick", "-q") for a in args)
    return _call(ctx, "eval", quick, say="Eval pokrenut." + (" (quick)" if quick else ""))


def _h_release(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "release", say="Release.")


def _h_demo(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "demo", say="Demo.")


def _h_acp(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "acp", say="ACP.")


def _h_tui(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "tui", say="TUI.")


def _h_health(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "health", say="Health.")


def _h_version(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "version", say="Verzija.")


def _h_whoami(ctx: Ctx, args: Args) -> dict:
    return _call(ctx, "whoami", say="Identitet.")


SLASH: dict[str, tuple[int, Handler, str]] = {
    "/help": (0, _h_help, "Lista svih slash komandi"),
    "/clear": (0, _h_clear, "Obrisi kontekst sesije"),
    "/compact": (0, _h_compact, "Sazmi kontekst sesije"),
    "/model": (0, _h_model, "Prikazi ili postavi model"),
    "/models": (0, _h_models, "Lista dostupnih modela"),
    "/status": (0, _h_status, "Status harnessa"),
    "/stats": (0, _h_stats, "Statistika upotrebe"),
    "/cost": (0, _h_cost, "Potrosnja sesije"),
    "/context": (0, _h_context, "Popunjenost konteksta"),
    "/mcp": (0, _h_mcp, "Lista MCP servera"),
    "/permissions": (0, _h_permissions, "Pregled dozvola"),
    "/allow": (1, _h_allow, "Dozvoli alat ili akciju"),
    "/deny": (1, _h_deny, "Zabrani alat ili akciju"),
    "/undo": (0, _h_undo, "Vrati zadnju izmjenu"),
    "/redo": (0, _h_redo, "Ponovi vracenu izmjenu"),
    "/rewind": (0, _h_rewind, "Vrati sesiju N koraka"),
    "/stop": (0, _h_stop, "Zaustavi aktivni posao"),
    "/sessions": (0, _h_sessions, "Lista sesija"),
    "/session": (0, _h_session, "Prikazi sesiju"),
    "/new": (0, _h_new, "Nova sesija"),
    "/resume": (1, _h_resume, "Nastavi sesiju"),
    "/rename": (1, _h_rename, "Preimenuj sesiju"),
    "/fork": (0, _h_fork, "Razdvoji sesiju"),
    "/export": (0, _h_export, "Izvezi sesiju"),
    "/share": (0, _h_share, "Podijeli sesiju"),
    "/import": (1, _h_import, "Uvezi sesiju iz JSON-a"),
    "/theme": (0, _h_theme, "Prikazi ili postavi temu"),
    "/keybinds": (0, _h_keybinds, "Lista precica"),
    "/output-style": (0, _h_output_style, "Prikazi ili postavi stil izlaza"),
    "/notify": (1, _h_notify, "Posalji notifikaciju"),
    "/skills": (0, _h_skills, "Lista skillova"),
    "/plugins": (0, _h_plugins, "Lista pluginova"),
    "/hooks": (0, _h_hooks, "Lista hookova"),
    "/tools": (0, _h_tools, "Lista alata"),
    "/fleet": (0, _h_fleet, "Stanje flote"),
    "/jobs": (0, _h_jobs, "Lista poslova"),
    "/inbox": (0, _h_inbox, "Notifikacijski inbox"),
    "/init": (0, _h_init, "Inicijalizuj radni folder"),
    "/memory": (1, _h_memory, "Pretrazi GAMA Brain memoriju"),
    "/test": (0, _h_test, "Pokreni testove u radnom folderu"),
    "/agents": (0, _h_agents, "Lista dostupnih subagenata"),
    "/commands": (0, _h_commands, "Lista slash komandi"),
    "/opencode": (1, _h_opencode, "Pokreni OpenCode CLI sa zadatkom"),
    "/eval": (0, _h_eval, "Pokreni eval"),
    "/release": (0, _h_release, "Release info"),
    "/demo": (0, _h_demo, "Pokreni demo"),
    "/acp": (0, _h_acp, "ACP status"),
    "/tui": (0, _h_tui, "TUI status"),
    "/health": (0, _h_health, "Health check"),
    "/version": (0, _h_version, "Verzija harnessa"),
    "/whoami": (0, _h_whoami, "Ko sam ja"),
}

EXAMPLES = {
    "/help": "/help",
    "/clear": "/clear",
    "/compact": "/compact",
    "/model": "/model deepseek-flash",
    "/models": "/models",
    "/status": "/status",
    "/stats": "/stats",
    "/cost": "/cost",
    "/context": "/context",
    "/mcp": "/mcp",
    "/permissions": "/permissions",
    "/allow": "/allow shell",
    "/deny": "/deny mail",
    "/undo": "/undo",
    "/redo": "/redo",
    "/rewind": "/rewind 3",
    "/stop": "/stop",
    "/sessions": "/sessions",
    "/session": "/session s1",
    "/new": "/new",
    "/resume": "/resume s1",
    "/rename": "/rename moj-posao",
    "/fork": "/fork",
    "/export": "/export",
    "/share": "/share",
    "/import": '/import {"messages": []}',
    "/theme": "/theme dark",
    "/keybinds": "/keybinds",
    "/output-style": "/output-style concise",
    "/notify": "/notify build zavrsen",
    "/skills": "/skills",
    "/plugins": "/plugins",
    "/hooks": "/hooks",
    "/tools": "/tools",
    "/fleet": "/fleet",
    "/jobs": "/jobs",
    "/inbox": "/inbox",
    "/init": "/init /opt/gama-harness/projekat",
    "/memory": "/memory pdv bih",
    "/eval": "/eval quick",
    "/release": "/release",
    "/demo": "/demo",
    "/acp": "/acp",
    "/tui": "/tui",
    "/health": "/health",
    "/version": "/version",
    "/whoami": "/whoami",
}

HELP_TABLE: list[dict[str, str]] = [
    {"name": name, "description": desc, "example": EXAMPLES.get(name, name)}
    for name, (_min_args, _handler, desc) in sorted(SLASH.items())
]


def help_text() -> str:
    width = max(len(row["name"]) for row in HELP_TABLE)
    lines = ["Dostupne komande:"]
    for row in HELP_TABLE:
        lines.append("  %-*s  %s  (npr. %s)" % (width, row["name"], row["description"], row["example"]))
    return "\n".join(lines)


def handle(text: str, ctx: Ctx | None = None) -> dict | None:
    if not isinstance(text, str):
        return None
    compact = text.strip()
    if not compact.startswith("/") or len(compact) < 2:
        return None
    head, _, rest = compact.partition(" ")
    name = head[1:].lower()
    if not name:
        return None
    entry = SLASH.get("/" + name)
    if entry is None:
        return {"ok": False, "say": "Nepoznata komanda: /%s (vidi /help)" % name}
    min_args, handler, _desc = entry
    try:
        argv = Args(shlex.split(rest), rest)
    except ValueError:
        argv = Args(rest.split(), rest)
    if len(argv) < min_args:
        return {"ok": False, "say": "Komanda /%s zahtijeva najmanje %d argument(a)." % (name, min_args)}
    try:
        out = handler(dict(ctx or {}), argv)
    except _Unavailable:
        return {"ok": False, "say": "nije dostupno"}
    except Exception as exc:
        return {"ok": False, "say": "Greska u /%s: %s" % (name, exc)}
    if not isinstance(out, dict):
        return {"ok": True, "say": str(out)}
    out.setdefault("ok", True)
    out.setdefault("command", "/" + name)
    return out
