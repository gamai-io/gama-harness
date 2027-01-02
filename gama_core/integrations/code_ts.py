"""Batch 192: optional tree-sitter symbol boundaries for gama_codeindex.

Uses the locally installed tree-sitter language packages when available; callers
fall back to the existing regex chunker when a parser is unavailable or parsing
fails. No hard dependency is introduced beyond optional imports.
"""
from __future__ import annotations

import os
import threading

LANG_BY_EXT = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".go": "go",
    ".rs": "rust",
}

_LANG_MODULES = {
    "python": "tree_sitter_python",
    "javascript": "tree_sitter_javascript",
    "typescript": "tree_sitter_typescript",
    "tsx": "tree_sitter_typescript",
    "go": "tree_sitter_go",
    "rust": "tree_sitter_rust",
}

_DEF_KINDS = {
    "python": {
        "function_definition": "function",
        "class_definition": "class",
    },
    "javascript": {
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "class_declaration": "class",
        "method_definition": "method",
    },
    "typescript": {
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "class_declaration": "class",
        "abstract_class_declaration": "class",
        "method_definition": "method",
        "interface_declaration": "interface",
        "type_alias_declaration": "type",
        "enum_declaration": "enum",
    },
    "tsx": {
        "function_declaration": "function",
        "generator_function_declaration": "function",
        "class_declaration": "class",
        "abstract_class_declaration": "class",
        "method_definition": "method",
        "interface_declaration": "interface",
        "type_alias_declaration": "type",
        "enum_declaration": "enum",
    },
    "go": {
        "function_declaration": "function",
        "method_declaration": "method",
        "type_spec": "type",
    },
    "rust": {
        "function_item": "function",
        "struct_item": "struct",
        "enum_item": "enum",
        "trait_item": "trait",
        "impl_item": "impl",
        "mod_item": "module",
        "type_item": "type",
    },
}

_IMPORT_NODES = {
    "python": {"import_statement", "import_from_statement"},
    "javascript": {"import_statement", "export_statement"},
    "typescript": {"import_statement", "export_statement"},
    "tsx": {"import_statement", "export_statement"},
    "go": {"import_spec"},
    "rust": {"use_declaration", "extern_crate_declaration"},
}


def _clean_module(text):
    s = str(text or "")
    out = []
    for ch in s:
        if ch in ("\x00", "\r", "\n", "\t"):
            out.append(" ")
        elif ord(ch) >= 32 and ord(ch) != 127:
            out.append(ch)
    return " ".join("".join(out).split())[:240]


def _imports_from_root(root, lang, src):
    nodes = _IMPORT_NODES.get(lang, set())
    if not nodes:
        return []
    try:
        cap = int(os.environ.get("GAMA_CODEINDEX_MAX_IMPORTS", "1000") or 1000)
    except Exception:
        cap = 1000
    cap = max(0, min(5000, cap))
    if cap <= 0:
        return []
    out = []
    seen = set()
    stack = [root]
    while stack:
        try:
            node = stack.pop()
        except Exception:
            break
        ntype = getattr(node, "type", "")
        if ntype in nodes:
            line = int(node.start_point[0]) + 1
            mods = []
            try:
                txt = _node_text(node, src).strip()
            except Exception:
                txt = ""
            if lang == "python":
                if ntype == "import_statement":
                    body = txt[len("import"):].strip() if txt.startswith("import") else txt
                    for part in body.split(","):
                        p = part.strip()
                        if " as " in p:
                            p = p.split(" as ", 1)[0].strip()
                        if p:
                            mods.append(p)
                elif ntype == "import_from_statement":
                    if txt.startswith("from "):
                        rest = txt[5:]
                        if " import " in rest:
                            mods.append(rest.split(" import ", 1)[0].strip())
            elif lang in ("javascript", "typescript", "tsx"):
                try:
                    srcn = node.child_by_field_name("source")
                except Exception:
                    srcn = None
                if srcn is not None:
                    mods.append(_node_text(srcn, src).strip().strip("'\""))
                elif ntype == "import_statement":
                    import re as _re
                    m = _re.search(r"""\bfrom\s+['"]([^'"]+)['"]""", txt)
                    if m:
                        mods.append(m.group(1))
            elif lang == "go":
                try:
                    pn = node.child_by_field_name("path")
                except Exception:
                    pn = None
                if pn is not None:
                    mods.append(_node_text(pn, src).strip().strip('"`'))
                else:
                    for ch in getattr(node, "children", []):
                        if getattr(ch, "type", "") in ("interpreted_string_literal", "raw_string_literal"):
                            mods.append(_node_text(ch, src).strip().strip('"`'))
                            break
            elif lang == "rust":
                if ntype == "extern_crate_declaration":
                    rest = txt[len("extern crate"):].strip() if txt.startswith("extern crate") else txt
                    rest = rest.split(";", 1)[0].strip()
                    if " as " in rest:
                        rest = rest.split(" as ", 1)[0].strip()
                    if rest:
                        mods.append(rest)
                else:
                    rest = txt[len("use"):].strip() if txt.startswith("use") else txt
                    rest = rest.split(";", 1)[0].strip()
                    if rest:
                        mods.append(rest)
            for m in mods:
                cm = _clean_module(m)
                if cm and (line, cm) not in seen:
                    seen.add((line, cm))
                    out.append({"line": line, "module": cm})
                    if len(out) >= cap:
                        break
            if len(out) >= cap:
                break
        try:
            children = list(getattr(node, "children", []))
        except Exception:
            children = []
        for ch in reversed(children):
            stack.append(ch)
    out.sort(key=lambda d: (int(d.get("line") or 0), str(d.get("module") or "")))
    return out


_PARSERS = {}
_PARSER_ATTEMPTED = set()
_LOCK = threading.RLock()
_PARSE_LOCK = threading.Lock()


def language_for_path(path):
    try:
        ext = os.path.splitext(str(path or ""))[1].lower()
    except Exception:
        return None
    return LANG_BY_EXT.get(ext)


def _load_parser(lang):
    if not lang or lang not in _LANG_MODULES:
        return None
    if str(os.environ.get("GAMA_CODEINDEX_FORCE_REGEX") or "").strip() in ("1", "true", "yes", "on"):
        return None
    with _LOCK:
        if lang in _PARSERS:
            return _PARSERS[lang]
        if lang in _PARSER_ATTEMPTED:
            return None
        _PARSER_ATTEMPTED.add(lang)
        try:
            from tree_sitter import Language, Parser
            mod = __import__(_LANG_MODULES[lang])
            if lang in ("typescript", "tsx"):
                fn = getattr(mod, "language_typescript" if lang == "typescript" else "language_tsx")
            else:
                fn = getattr(mod, "language")
            parser = Parser(Language(fn()))
            _PARSERS[lang] = parser
            return parser
        except Exception:
            _PARSERS[lang] = None
            return None


def _node_text(node, src):
    try:
        return src[node.start_byte:node.end_byte].decode("utf-8", "replace")
    except Exception:
        return ""


def _node_name(node, src):
    try:
        nm = node.child_by_field_name("name")
        if nm is None and node.type == "impl_item":
            nm = node.child_by_field_name("type") or node.child_by_field_name("trait")
        if nm is not None:
            return _node_text(nm, src).strip()[:120]
    except Exception:
        pass
    return ""


def _parse_root(text, path):
    lang = language_for_path(path)
    if not lang:
        return None
    parser = _load_parser(lang)
    if parser is None:
        return None
    try:
        src = str(text or "").encode("utf-8", "replace")
        try:
            max_bytes = int(os.environ.get("GAMA_CODEINDEX_TS_MAX_BYTES", str(512 * 1024)))
        except Exception:
            max_bytes = 512 * 1024
        if max_bytes > 0 and len(src) > max_bytes:
            return None
        with _PARSE_LOCK:
            tree = parser.parse(src)
            root = tree.root_node
        if getattr(root, "has_error", False):
            return None
        return lang, src, root
    except Exception:
        return None


def _defs_from_root(root, lang, src):
    try:
        cap = int(os.environ.get("GAMA_CODEINDEX_MAX_DEFS", "5000") or 5000)
    except Exception:
        cap = 5000
    cap = max(0, min(50000, cap))
    if cap <= 0:
        return []
    kinds = _DEF_KINDS.get(lang, {})
    out = []
    seen = set()
    stack = [(root, None)]
    while stack:
        try:
            node, parent = stack.pop()
        except Exception:
            break
        ntype = getattr(node, "type", "")
        kind = kinds.get(ntype)
        line = int(node.start_point[0]) + 1
        if kind:
            if parent is not None and getattr(parent, "type", "") == "decorated_definition":
                line = int(parent.start_point[0]) + 1
            name = _node_name(node, src)
            if name:
                key = (line, name, kind)
                if key not in seen:
                    seen.add(key)
                    out.append({"line": line, "name": name, "kind": kind})
        elif ntype == "variable_declarator" and lang in ("javascript", "typescript", "tsx"):
            try:
                val = node.child_by_field_name("value")
            except Exception:
                val = None
            if val is not None and getattr(val, "type", "") in (
                    "arrow_function", "function_expression", "function", "generator_function"):
                name = _node_name(node, src)
                if name:
                    key = (line, name, "function")
                    if key not in seen:
                        seen.add(key)
                        out.append({"line": line, "name": name, "kind": "function"})
        if len(out) >= cap:
            break
        try:
            children = list(node.children)
        except Exception:
            children = []
        for ch in reversed(children):
            stack.append((ch, node))
    out.sort(key=lambda d: (int(d.get("line") or 0), str(d.get("name") or ""), str(d.get("kind") or "")))
    return out


def extract_code_info(text, path):
    """Parse once and return {'definitions': [...], 'imports': [...]} or None."""
    parsed = _parse_root(text, path)
    if parsed is None:
        return None
    lang, src, root = parsed
    try:
        defs = _defs_from_root(root, lang, src)
        imports = _imports_from_root(root, lang, src)
        return {"definitions": defs, "imports": imports}
    except Exception:
        return None


def extract_definitions(text, path):
    """Return sorted definition dicts [{line,name,kind}] or None if parser unavailable."""
    info = extract_code_info(text, path)
    return None if info is None else info.get("definitions") or []


def extract_imports(text, path):
    """Return sorted import dicts [{line,module}] or None if parser unavailable."""
    info = extract_code_info(text, path)
    return None if info is None else info.get("imports") or []
