# -*- coding: utf-8 -*-
"""GAMA LLM provajderi (MODULARIZACIJA FAZA 3, 2026-11-11).

Izdvojeno 1:1 iz gama_harness.py: politika dozvoljenih/brzih provajdera i
razrjesavanje key reference ({env:NAME} / {file:putanja} / plaintext).
Bez importa gama_harness (nema ciklusa); harness povezuje svoj log kroz _LOG.
"""
import os
import re as _re


# PROVIDER_POLICY_V1 (2026-10-11, 14-agent runda): JEDNO mjesto za "koje mozgove koristimo"
# (koriste llm_chat, llm_chat_stream i brain_map — prije duplirano na 3 mjesta).
# PIN_SINGLE_MODEL_V1 (2026-11-16): GAMA_PROV_ALLOWED/GAMA_PROV_FAST (zarezom) TVRDO pinuju
# skup provajdera. Korisnik trazi: SAMO deepseek, bez rutera i bez lutanja.
def _env_tuple(var, default):
    try:
        import os as _os
        _v = str(_os.environ.get(var) or "").strip()
        if _v:
            _t = tuple(x.strip() for x in _v.split(",") if x.strip())
            if _t:
                return _t
    except Exception:
        pass
    return default


PROV_ALLOWED = _env_tuple("GAMA_PROV_ALLOWED", ("gama-auto", "deepseek", "deepseek-pro", "vertex", "nvidia", "gemini", "llm7", "kilo",
                "zai", "mistral", "ollama-cloud", "pollinations", "vllm-local",
                "nvidia-ultra", "nvidia-vl", "nvidia-parse",
                "openrouter",
                # FREE_MODELS_V1 (2026-11-11): besplatne OpenRouter rute (providers.json)
                "openrouter_free", "openrouter_free_nemotron_ultra",
                "openrouter_free_nemotron_lightning", "openrouter_free_nemotron_vl",
                "openrouter_free_code", "openrouter_free_router",
                "gama-ft-v1", "gama-base7b", "gama-lumi-9b", "ollama", "vllm-local"))
PROV_FAST = _env_tuple("GAMA_PROV_FAST", ("gama-auto", "deepseek", "deepseek-pro", "mistral", "nvidia", "gemini", "vertex",
             # FREE_MODELS_V1 (2026-11-11): free modeli prolaze i kroz tool-loop filter;
             # placeni "openrouter" NIJE dodat (ne mijenjamo postojece placene rute).
             "openrouter_free", "openrouter_free_nemotron_ultra",
             "openrouter_free_nemotron_lightning", "openrouter_free_nemotron_vl",
             "openrouter_free_code", "openrouter_free_router"))  # PROV_FAST_ALIVE_V1 (mjereno 20.10)

_PROV_KEY_WARNED = set()
_LOG = None  # gama_harness povezuje svoj log (log(msg, "warn")) poslije importa


def _prov_key_warn(name):
    """PROV_KEY_ENVREF_V1: jednom upozori da env varijabla za key nije postavljena."""
    try:
        if callable(_LOG):
            _LOG("PROV_KEY_ENVREF_V1: env %s nije postavljen -> prazan key" % name, "warn")
    except Exception:
        pass


def _resolve_provider_key(v):
    """PROV_KEY_ENVREF_V1: key moze biti plaintext, {env:NAME} ili {file:/putanja}."""
    if not isinstance(v, str):
        return v
    try:
        m = _re.fullmatch(r"\{(env|file):([^}]+)\}", v.strip())
        if not m:
            return v
        kind, name = m.group(1), m.group(2).strip()
        if kind == "env":
            val = os.environ.get(name)
            if val is None:
                if name not in _PROV_KEY_WARNED:
                    _PROV_KEY_WARNED.add(name)
                    _prov_key_warn(name)
                return ""
            return str(val).strip()
        try:
            with open(name, encoding="utf-8") as _f:
                return (_f.readline() or "").strip()
        except Exception:
            # ROOTLESS_KEY_FALLBACK_V1: gama korisnik ne moze citati /opt/gama-harness/.config/...;
            # probaj isti relativni put pod stvarnim HOME (npr. /var/lib/gama).
            try:
                if str(name).startswith("/opt/gama-harness/"):
                    _alt = os.path.join(os.path.expanduser("~"), str(name)[len("/opt/gama-harness/"):])
                    with open(_alt, encoding="utf-8") as _f:
                        return (_f.readline() or "").strip()
            except Exception:
                pass
            return ""
    except Exception:
        return v
