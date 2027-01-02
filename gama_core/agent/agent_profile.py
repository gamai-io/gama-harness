"""Pure helpers for resolving agent definition profiles (stdlib only).

Used by tool_subagent and agent_defs to normalize permission/mode/steps/
temperature fields. Never raises on bad input; returns safe defaults.
"""
from __future__ import annotations

import contextlib
import contextvars
import math

__all__ = [
    "normalize_permission_mode",
    "parse_steps",
    "parse_temperature",
    "normalize_agent_mode",
    "is_full_access_tools",
    "resolve_agent_profile",
    "CURRENT_TEMPERATURE",
    "current_temperature",
    "effective_temperature",
    "temperature_scope",
]

# BATCH 184: ambient agent temperature propagated into LLM requests.
CURRENT_TEMPERATURE = contextvars.ContextVar("gama_agent_temperature", default=None)

_PERM_ALIASES = {
    "default": "default",
    "plan": "plan",
    "ask": "ask",
    "acceptedits": "acceptEdits",
    "accept-edits": "acceptEdits",
    "accept_edits": "acceptEdits",
    "accept edits": "acceptEdits",
    "yolo": "yolo",
    "readonly": "plan",
    "read-only": "plan",
    "read_only": "plan",
    "full": "yolo",
    "all": "yolo",
    "allow": "yolo",
}

_MODE_ALIASES = {
    "primary": "primary",
    "main": "primary",
    "subagent": "subagent",
    "sub": "subagent",
    "child": "subagent",
    "all": "all",
    "any": "all",
}

_VALID_PERM = {"default", "plan", "ask", "acceptEdits", "yolo"}
_VALID_MODE = {"primary", "subagent", "all"}


def normalize_permission_mode(value):
    """Return canonical permission string or None."""
    try:
        if value is None or isinstance(value, (dict, list, tuple, set, bool)):
            return None
        if not isinstance(value, str):
            return None
        key = value.strip().lower()
        if not key:
            return None
        canon = _PERM_ALIASES.get(key)
        if canon in _VALID_PERM:
            return canon
        return None
    except Exception:
        return None


def parse_steps(value, default=None, max_steps=200):
    """Parse steps into int clamped to 1..max_steps, else default/None."""
    try:
        try:
            hi = int(max_steps)
        except Exception:
            hi = 200
        if hi < 1:
            hi = 200

        def _one(v):
            if v is None or isinstance(v, bool):
                return None
            if isinstance(v, int):
                n = v
            elif isinstance(v, float):
                if not math.isfinite(v) or not float(v).is_integer():
                    return None
                n = int(v)
            else:
                s = str(v).strip()
                if not s:
                    return None
                try:
                    n = int(s)
                except Exception:
                    try:
                        f = float(s)
                    except Exception:
                        return None
                    if not math.isfinite(f) or not f.is_integer():
                        return None
                    n = int(f)
            if n < 1:
                n = 1
            if n > hi:
                n = hi
            return n

        got = _one(value)
        if got is not None:
            return got
        if default is not None:
            return _one(default)
        return None
    except Exception:
        return None


def parse_temperature(value, default=None):
    """Parse temperature into float in [0, 2], else default/None."""
    try:
        def _one(v):
            if v is None or isinstance(v, bool):
                return None
            if isinstance(v, (int, float)):
                f = float(v)
            else:
                s = str(v).strip()
                if not s:
                    return None
                try:
                    f = float(s)
                except Exception:
                    return None
            if not math.isfinite(f):
                return None
            if f < 0.0 or f > 2.0:
                return None
            return f

        got = _one(value)
        if got is not None:
            return got
        if default is not None:
            return _one(default)
        return None
    except Exception:
        return None


def current_temperature():
    """Return the ambient agent temperature float, or None. Never raises."""
    try:
        return CURRENT_TEMPERATURE.get()
    except Exception:
        return None


def effective_temperature(temperature=None):
    """Explicit temperature wins unchanged; else ambient CURRENT_TEMPERATURE (float|None)."""
    try:
        if temperature is not None:
            return temperature
        return parse_temperature(CURRENT_TEMPERATURE.get(), default=None)
    except Exception:
        return None


@contextlib.contextmanager
def temperature_scope(temperature):
    """Set ambient temperature to parsed float (or None if invalid); reset on exit."""
    try:
        _parsed = parse_temperature(temperature, default=None)
    except Exception:
        _parsed = None
    try:
        _token = CURRENT_TEMPERATURE.set(_parsed)
    except Exception:
        _token = None
    try:
        yield _parsed
    finally:
        try:
            if _token is not None:
                CURRENT_TEMPERATURE.reset(_token)
        except Exception:
            pass


def normalize_agent_mode(value):
    """Return canonical agent mode primary|subagent|all or None."""
    try:
        if value is None or isinstance(value, (dict, list, tuple, set, bool)):
            return None
        if not isinstance(value, str):
            return None
        key = value.strip().lower()
        if not key:
            return None
        canon = _MODE_ALIASES.get(key)
        if canon in _VALID_MODE:
            return canon
        return None
    except Exception:
        return None


def is_full_access_tools(agent_def):
    """True only when agent_def tools are exactly ["*"] (or scalar "*")."""
    try:
        if not isinstance(agent_def, dict):
            return False
        tools = agent_def.get("tools")
        if isinstance(tools, str):
            return tools.strip() == "*"
        if isinstance(tools, (list, tuple)):
            if len(tools) != 1:
                return False
            item = tools[0]
            return isinstance(item, str) and item.strip() == "*"
        return False
    except Exception:
        return False


def _has_tool_restriction(v):
    try:
        if v is None:
            return False
        if isinstance(v, str):
            return bool(v.strip())
        if isinstance(v, (list, tuple, set)):
            return any(str(x).strip() for x in v)
        return True
    except Exception:
        return True


def _copy_permission_dict(value):
    try:
        if not isinstance(value, dict) or not value:
            return None
        out = {}
        for k, v in list(value.items())[:64]:
            ks = str(k).strip()[:100]
            if not ks:
                continue
            if isinstance(v, bool) or v is None:
                out[ks] = v
            elif isinstance(v, (list, tuple)):
                out[ks] = [str(x)[:200] for x in list(v)[:32]]
            elif isinstance(v, dict):
                out[ks] = str(v)[:200]
            else:
                out[ks] = str(v)[:200]
        return out or None
    except Exception:
        return None


def resolve_agent_profile(
    agent_def,
    caller_max_steps=None,
    fallback_steps=8,
    max_steps=200,
    external_profile=False,
    from_sub=False,
    tools_allow=None,
    tools_deny=None,
    sandbox="auto",
):
    """Resolve effective agent profile from a parsed agent definition dict."""
    warnings = []
    try:
        ad = agent_def if isinstance(agent_def, dict) else {}
        if agent_def is not None and not isinstance(agent_def, dict):
            warnings.append("agent_def_not_dict")

        name_raw = ad.get("name")
        if name_raw in (None, ""):
            name_raw = ad.get("type")
        name = str(name_raw).strip() if name_raw not in (None, "") else ""

        role_raw = ad.get("role")
        if role_raw in (None, ""):
            role_raw = ad.get("description")
        role = str(role_raw).strip() if role_raw not in (None, "") else ""

        mode_raw = ad.get("mode")
        mode = normalize_agent_mode(mode_raw)
        if mode is None:
            if mode_raw not in (None, ""):
                warnings.append("invalid_mode")
            mode = "all"

        # Permission: dict or scalar (with permission_mode alias key).
        perm_raw = ad.get("permission")
        perm_dict = None
        perm_mode = None
        if isinstance(perm_raw, dict):
            perm_dict = _copy_permission_dict(perm_raw)
            if perm_dict is None:
                warnings.append("invalid_permission_dict")
        elif perm_raw not in (None, ""):
            perm_mode = normalize_permission_mode(perm_raw)
            if perm_mode is None:
                warnings.append("invalid_permission")
        if perm_mode is None:
            alias_raw = ad.get("permission_mode")
            if alias_raw in (None, ""):
                alias_raw = ad.get("permission-mode")
            if isinstance(alias_raw, dict):
                if perm_dict is None:
                    perm_dict = _copy_permission_dict(alias_raw)
            elif alias_raw not in (None, ""):
                cand = normalize_permission_mode(alias_raw)
                if cand is not None:
                    perm_mode = cand
                elif perm_raw in (None, ""):
                    warnings.append("invalid_permission_mode")
        permission = perm_dict if perm_dict is not None else perm_mode

        try:
            hi = int(max_steps)
        except Exception:
            hi = 200
        if hi < 1:
            hi = 200

        caller_steps = parse_steps(caller_max_steps, default=None, max_steps=hi)
        def_steps = parse_steps(ad.get("steps"), default=None, max_steps=hi)
        if ad.get("steps") not in (None, "") and def_steps is None:
            warnings.append("invalid_steps")
        fb_steps = parse_steps(fallback_steps, default=8, max_steps=hi)
        if fb_steps is None:
            fb_steps = min(8, hi)
        if caller_steps is not None:
            steps = caller_steps
            steps_from_def = False
        elif def_steps is not None:
            steps = def_steps
            steps_from_def = True
        else:
            steps = fb_steps
            steps_from_def = False

        temp_raw = ad.get("temperature")
        temperature = parse_temperature(temp_raw, default=None)
        if temp_raw not in (None, "") and temperature is None:
            warnings.append("invalid_temperature")

        tools_star = is_full_access_tools(ad)
        sb = str(sandbox if sandbox is not None else "auto").strip().lower() or "auto"
        sandbox_ok = sb in ("auto", "none")
        restrict = _has_tool_restriction(tools_allow) or _has_tool_restriction(tools_deny)
        full_access = bool(
            tools_star
            and not restrict
            and sandbox_ok
            and not external_profile
            and not from_sub
        )
        if tools_star and not full_access:
            warnings.append("full_access_blocked")

        allowed_as_subagent = mode != "primary"

        return {
            "name": name,
            "role": role,
            "mode": mode,
            "permission": permission,
            "permission_mode": perm_mode,
            "permission_dict": perm_dict,
            "steps": int(steps),
            "steps_from_def": bool(steps_from_def),
            "temperature": temperature,
            "tools_star": bool(tools_star),
            "full_access_explicit": bool(full_access),
            "allowed_as_subagent": bool(allowed_as_subagent),
            "warnings": warnings,
        }
    except Exception:
        try:
            fb = parse_steps(fallback_steps, default=8, max_steps=200) or 8
        except Exception:
            fb = 8
        return {
            "name": "",
            "role": "",
            "mode": "all",
            "permission": None,
            "permission_mode": None,
            "permission_dict": None,
            "steps": int(fb),
            "steps_from_def": False,
            "temperature": None,
            "tools_star": False,
            "full_access_explicit": False,
            "allowed_as_subagent": True,
            "warnings": ["profile_error"],
        }
