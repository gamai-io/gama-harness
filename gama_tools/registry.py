"""TOOL_REGISTRY_V1 + ToolSpec pilot (SPLIT faza 3).

Monolit registruje svoje handlere; dispatch tabela presrece poziv prije if-lanca.
ToolSpec nosi metapodatke (schema, side_effect, mutating) + handler, da if-lanac
postane samo fallback. Bez zavisnosti od harnessa.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

_REG = {}
_SPECS = {}


@dataclass
class ToolSpec:
    name: str
    description: str = ""
    schema: Dict[str, Any] = field(default_factory=dict)
    handler: Optional[Callable[[Dict[str, Any]], Any]] = None
    side_effect: str = "read"     # read | write | exec | network | none
    mutating: bool = False

    def to_openai(self) -> Dict[str, Any]:
        return {"type": "function", "function": {
            "name": self.name, "description": self.description,
            "parameters": self.schema or {"type": "object", "properties": {}}}}


def register(name, fn):
    try:
        n = str(name or "").strip()
        if n and callable(fn):
            _REG[n] = fn
            return True
    except Exception:
        pass
    return False


def register_spec(spec):
    """Registruj ToolSpec (metapodaci + handler). Vraca True ako je uspjesno."""
    try:
        if not isinstance(spec, ToolSpec) or not spec.name or not callable(spec.handler):
            return False
        _SPECS[spec.name] = spec
        _REG[spec.name] = spec.handler
        return True
    except Exception:
        return False


def get_spec(name):
    try:
        return _SPECS.get(str(name or ""))
    except Exception:
        return None


def get(name):
    try:
        return _REG.get(str(name or ""))
    except Exception:
        return None


def dispatch(name, args):
    """Vrati rezultat ako je alat registrovan; None ako nije (fallback na if-lanac)."""
    fn = get(name)
    if fn is None:
        return None
    try:
        return fn(args if isinstance(args, dict) else {})
    except Exception as e:
        return {"ok": False, "err": "registry %s: %s" % (str(name)[:30], str(e)[:120]), "tool": str(name)}


def names():
    return sorted(_REG)


def specs():
    return [ _SPECS[k] for k in sorted(_SPECS)]


def schemas(names_list=None):
    """OpenAI-format schema lista iz ToolSpec-ova."""
    out = []
    for s in specs():
        if names_list is None or s.name in names_list:
            out.append(s.to_openai())
    return out


def is_mutating(name):
    s = get_spec(name)
    return bool(s.mutating or s.side_effect in ("write", "exec")) if s else False


def count():
    return len(_REG)
