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


def extract_definitions(text, path):
    """Return sorted definition dicts [{line,name,kind}] or None if parser unavailable."""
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
            return None  # fall back to the regex chunker for huge/minified files
        with _PARSE_LOCK:
            tree = parser.parse(src)
            root = tree.root_node
        if getattr(root, "has_error", False):
            return None
    except Exception:
        return None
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
        try:
            children = list(node.children)
        except Exception:
            children = []
        for ch in reversed(children):
            stack.append((ch, node))
    out.sort(key=lambda d: (int(d.get("line") or 0), str(d.get("name") or ""), str(d.get("kind") or "")))
    return out
