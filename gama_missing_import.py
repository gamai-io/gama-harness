# -*- coding: utf-8 -*-
"""MISSING_IMPORT_GATE_V1 (2026-12-05, iz stvarnih patcheva).

Dokaz iz naših patch-eva:
  8365 je dodao `user = re.sub(r"...", "_", user)` — a `re` NIJE importan u tom fajlu
  → NameError na testu. agent je "popravio" i pokvario.

Gate je deterministički: AST nad novim fajlom, za svako ime koje se koristi kao `modul.funkcija()`
provjeri da li je modul importan (ili definisan u fajlu / builtin).

API:
    missing_imports(src, filename="") -> [{"module": "re", "line": N, "sample": "..."}]
    check(new_text, path)  -> {"ok": bool, "missing": [...]}
"""
import ast
import sys

_SAFE = set(dir(__builtins__)) if isinstance(__builtins__, dict) else set(dir(__builtins__))
_SAFE |= {"self", "cls", "super", "print", "len", "range", "str", "int", "list", "dict", "set",
          "tuple", "type", "object", "Exception", "ValueError", "KeyError", "TypeError",
          "RuntimeError", "AttributeError", "ImportError", "OSError", "True", "False", "None",
          "any", "all", "min", "max", "sum", "sorted", "enumerate", "zip", "isinstance", "getattr",
          "setattr", "hasattr", "repr", "id", "open", "format", "map", "filter", "next", "iter"}


def _bound_names(tree):
    """Sva imena koja su vezana: importi, def/class, dodjele, argumenti, with/for, except."""
    bound = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                bound.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                if a.name != "*":
                    bound.add(a.asname or a.name)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(n.name)
        elif isinstance(n, ast.arg):
            bound.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            bound.add(n.id)
        elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)):
            for k in ast.walk(n.target):
                if isinstance(k, ast.Name):
                    bound.add(k.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            bound.add(n.name)
        elif isinstance(n, ast.alias):
            bound.add((n.asname or n.name).split(".")[0])
    return bound


def missing_imports(src, filename="", only_added=None):
    """Vrati module koji se koriste kao `M.x` a nisu vezani (importan/definisan)."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    bound = _bound_names(tree)
    used = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            nm = n.value.id
            if nm in bound or nm in _SAFE:
                continue
            if nm[:1].isupper():      # klasa/instanca (nije modul)
                continue
            line = getattr(n, "lineno", 0)
            used.setdefault(nm, line)
    out = []
    for nm, ln in sorted(used.items(), key=lambda x: x[1]):
        # ako je u okruzujucoj funkciji lokalna promenljiva, _bound_names ju je pokupio
        if only_added is not None and not any(nm in str(a) for a in only_added):
            continue
        out.append({"module": nm, "line": ln})
    return out


def check(new_text, path="", old_text=""):
    """Uporedi stare/nove missing importe: prijavljuje SAMO nove (koje je izmjena uvela)."""
    if not str(path or "").endswith(".py"):
        return {"ok": True, "missing": []}
    # sta je bilo dostupno u starom fajlu (module-level importi)
    old_bound = set()
    try:
        old_bound = _bound_names(ast.parse(old_text or ""))
    except SyntaxError:
        pass
    mis = missing_imports(new_text)
    new_mis = [m for m in mis if m["module"] not in old_bound]
    return {"ok": not new_mis, "missing": new_mis[:5]}
