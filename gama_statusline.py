#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""STATUSLINE_OUTPUT_STYLES_V1: statusline + output styles za TUI/UI/CLI."""
import json
import os
import re

CONTEXT_WINDOWS = {
    "gpt-4o": 128000,
    "gpt-4o-mini": 128000,
    "claude-3-5-sonnet": 200000,
    "claude-sonnet-4": 200000,
    "claude-opus-4": 200000,
    "deepseek-chat": 64000, "deepseek-flash": 1048576,
    "deepseek-reasoner": 64000,
    "qwen": 131072,
    "qwen3": 131072,
    "default": 32768,
}

STYLES = ("concise", "detailed", "minimal", "json", "plain", "markdown")
SEGMENTS = ("model", "sid", "ctx", "cost", "elapsed", "tools", "approvals", "fleet", "git")


def _ctx_window(model):
    m = str(model or "").lower()
    for key, val in CONTEXT_WINDOWS.items():
        if key != "default" and key in m:
            return val
    try:  # CTX_ENV_V1: isti prozor kao harness (GAMA_CONTEXT_DEFAULT)
        _e = int(os.environ.get("GAMA_CONTEXT_DEFAULT") or 0)
    except Exception:
        _e = 0
    return _e or CONTEXT_WINDOWS["default"]


def ctx_pct(state):
    try:
        if state.get("ctx_pct") is not None:
            return float(state.get("ctx_pct"))
        used = float(state.get("tokens") or 0)
        mx = float(state.get("max_tokens") or _ctx_window(state.get("model")))
        if mx <= 0:
            return 0.0
        return max(0.0, min(100.0, used * 100.0 / mx))
    except Exception:
        return 0.0


def render(state, style="concise", color=False):
    state = state if isinstance(state, dict) else {}
    if style == "json":
        return json.dumps({k: state.get(k) for k in SEGMENTS}, ensure_ascii=False, sort_keys=True)

    def seg(name):
        if name == "model":
            return str(state.get("model") or "auto")
        if name == "sid":
            s = str(state.get("sid") or "")
            return ("…" + s[-10:]) if len(s) > 10 else s
        if name == "ctx":
            if state.get("tokens") is None and state.get("ctx_pct") is None:
                return "ctx --"
            return "ctx %.0f%%" % ctx_pct(state)
        if name == "cost":
            try:
                return "$%.4f" % float(state.get("cost_usd", state.get("cost", 0)) or 0)
            except Exception:
                return "$0.0000"
        if name == "elapsed":
            try:
                v = float(state.get("elapsed_s") or 0)
                return ("%ds" % int(v)) if abs(v - int(v)) < 0.05 else ("%.1fs" % v)
            except Exception:
                return "0s"
        if name == "tools":
            try:
                return "tools %d" % int(state.get("tools") or 0)
            except Exception:
                return "tools 0"
        if name == "approvals":
            try:
                return "appr %d" % int(state.get("approvals") or 0)
            except Exception:
                return "appr 0"
        if name == "fleet":
            if state.get("fleet_online") is None:
                fv = state.get("fleet")
                return ("fleet " + str(fv)) if fv not in (None, "") else "fleet ?"
            try:
                return "fleet %d" % int(state.get("fleet_online") or 0)
            except Exception:
                return "fleet ?"
        if name == "git":
            return str(state.get("git_branch") or "-")
        return ""

    plans = {
        "minimal": ("model", "sid"),
        "concise": ("model", "sid", "ctx", "cost", "elapsed", "approvals", "fleet"),
        "detailed": SEGMENTS,
    }
    try:
        if str(os.environ.get("GAMA_PROFILE", "") or "").strip().lower() in ("external", "") or str(os.environ.get("GAMA_PUBLIC", "0")).strip().lower() in ("1", "true", "on", "yes"):
            plans = {
                "minimal": ("model", "sid"),
                "concise": ("model", "sid", "ctx", "cost", "elapsed", "approvals"),
                "detailed": tuple(x for x in SEGMENTS if x != "fleet"),
            }
    except Exception:
        pass
    parts = [seg(n) for n in plans.get(style, plans["concise"])]
    parts = [p for p in parts if p]
    out = " | ".join(parts)
    if color:
        out = "\x1b[2m" + out + "\x1b[0m"
    return out


_CODE_RE = re.compile(r"(```.*?```|`[^`\n]+`)", re.S)


def _strip_markdown(text):
    piece_out = []
    for i, piece in enumerate(_CODE_RE.split(text)):
        if i % 2:
            piece_out.append(piece)
            continue
        p = re.sub(r"^\s{0,3}#{1,6}\s*", "", piece, flags=re.M)
        p = re.sub(r"^\s{0,3}>\s?", "", p, flags=re.M)
        p = p.replace("**", "").replace("__", "").replace("*", "")
        p = re.sub(r"^\s*[-*]\s+", "- ", p, flags=re.M)
        piece_out.append(p)
    return "".join(piece_out)


def _shorten_keep_code(text, max_chars=1200, max_sentences=8):
    blocks = _CODE_RE.split(text)
    code = "".join(blocks[i] for i in range(1, len(blocks), 2))
    prose = "".join(blocks[i] for i in range(0, len(blocks), 2))
    sentences = re.split(r"(?<=[.!?])\s+", prose.strip())
    kept = " ".join(sentences[:max_sentences]).strip()
    if len(kept) > max_chars:
        kept = kept[:max_chars].rsplit(" ", 1)[0] + " …"
    return (kept + ("\n\n" + code if code else "")).strip()


def apply_output_style(text, style):
    text = "" if text is None else str(text)
    if style in (None, "", "markdown", "detailed"):
        return text
    if style == "plain":
        return _strip_markdown(text)
    if style == "concise":
        return _shorten_keep_code(text)
    if style == "json":
        return json.dumps({"text": text}, ensure_ascii=False)
    return text
