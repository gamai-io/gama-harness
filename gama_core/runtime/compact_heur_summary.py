"""Extracted from gama_harness (_compact_heur_summary) into gama_core.runtime.compact_heur_summary; live harness context resolved at call time."""


def _compact_heur_summary(harness, blob):
    """Heuristic structured summary (when LLM is unavailable): Goal/State/Decisions/Files/Next."""
    h = harness
    _re = h._re
    _users = [x for x in blob if x.startswith("user:")]
    _asst = [x for x in blob if x.startswith("assistant:")]
    _sys = [x for x in blob if x.startswith("system:")]
    _joined = "\n".join(blob)
    _files = sorted(set(_re.findall(r"(?:/[\w.@+-]+){2,}\.[A-Za-z0-9]{1,8}", _joined)))
    _cilj = (_users[0][5:].strip()[:300] if _users else "(nije naveden)")
    _stanje = (_asst[-1][10:].strip()[:300] if _asst else "(nema odgovora)")
    _odl = "; ".join(u[5:].strip()[:140] for u in _users[-3:]) if _users else "-"
    _slj = (_sys[-1][7:].strip()[:200] if _sys else "nastaviti po zadnjem zahtjevu")
    _lines = ["Cilj: " + (_cilj or "-"),
              "Stanje: " + (_stanje or "-"),
              "Odluke: " + (_odl or "-"),
              "Datoteke: " + (", ".join(_files[:12]) if _files else "-"),
              "Sljedece: " + (_slj or "-")]
    return "\n".join(_lines)[:6000]

