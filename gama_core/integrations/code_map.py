"""Code index + ranked repo map helpers extracted from gama_harness (CODE_INDEX_V1/CODE_REPO_MAP_V2)."""
from __future__ import annotations
import json
import os
import re as _re
import subprocess
import time


def code_repo_map(proj, query="", limit=120, chars=7000):
    """CODE_REPO_MAP_V2: rangirana mapa (relevantnost + drvo) + AGENTS/CLAUDE pravila.
    Ne salje prvih 90 abecednih fajlova; bira po tokenima iz zahtjeva, plitkini i tipu."""
    try:
        if not proj or not os.path.isdir(proj):
            return ""
        _files = []
        try:
            _r = subprocess.run(["git", "-C", proj, "ls-files"], capture_output=True, text=True, timeout=12)
            if _r.returncode == 0:
                _files = [x for x in (_r.stdout or "").splitlines() if x.strip()]
        except Exception:
            _files = []
        if not _files:
            _skip = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".mypy_cache",
                     ".pytest_cache", "target", ".next", "coverage"}
            _trunc = False
            try:
                from gama_core.integrations.path_ignore import walk_files as _walk_files
                _paths = _walk_files(
                    proj, exts=None, skip_dirs=_skip, max_files=4001,
                    use_gitignore=True, skip_hidden_dirs=True,
                    skip_hidden_files=False, max_depth=4,
                )
                if len(_paths) > 4000:
                    _trunc = True
                    _paths = _paths[:4000]
                for _p in _paths:
                    _files.append(os.path.relpath(_p, proj))
            except Exception:
                for _root, _dirs, _fs in os.walk(proj):
                    _rel = os.path.relpath(_root, proj)
                    if _rel.count(os.sep) > 4:
                        _dirs[:] = []
                        continue
                    _dirs[:] = [d for d in _dirs if d not in _skip and not d.startswith(".")]
                    for _f in _fs:
                        _files.append(os.path.normpath(os.path.join(_rel, _f)))
                        if len(_files) >= 4000:
                            _trunc = True
                            break
                    if _trunc:
                        break
        _code_ext = (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".rb", ".php", ".cs",
                     ".c", ".cpp", ".h", ".sql", ".sh", ".toml", ".yaml", ".yml", ".json", ".md")
        _all = [f for f in _files if f.lower().endswith(_code_ext)]
        if not _all:
            return ""
        if len(_all) <= 300:  # REPO_MAP_SMALL_V1: manji prompt = brzi LLM
            limit = min(limit, 60)
            chars = min(chars, 5200)
        _toks = []
        for _w in _re.findall(r"[A-Za-z0-9_]{3,}", str(query or "").lower()):
            if _w not in _toks and _w not in ("the", "and", "for", "with", "from", "that", "this", "napravi",
                                              "popravi", "project", "projekat", "fajl", "file", "test"):
                _toks.append(_w)
        _toks = _toks[:12]

        def _score(_f):
            _l = _f.lower()
            _b = os.path.basename(_l)
            _sc = 0
            for _t in _toks:
                if _t in _l:
                    _sc += 12 if _t in _b else 5
            if "/test" in _l or _b.startswith("test_") or _b.endswith("_test.py"):
                _sc += 4
            if _b in ("pyproject.toml", "package.json", "pytest.ini", "setup.py", "requirements.txt", "makefile"):
                _sc += 6
            _sc += max(0, 6 - _l.count("/") * 2)
            return _sc

        _sym_score = {}
        if _toks:
            try:
                _idx = code_index_build(proj)
                for _sy in (_idx.get("symbols") or [])[:20000]:
                    _nm = str(_sy.get("name") or "").lower()
                    _fl = str(_sy.get("file") or "")
                    if not _nm or not _fl:
                        continue
                    for _t in _toks:
                        if _t in _nm:
                            _sym_score[_fl] = _sym_score.get(_fl, 0) + (30 if _nm == _t else 18)
            except Exception:
                _sym_score = {}

        def _score2(_f):
            return _score(_f) + _sym_score.get(_f, 0)

        _ranked = sorted(_all, key=lambda f: (-_score2(f), f))[:limit]
        _picked = set(_ranked)
        _by_dir = {}
        for _f in _all:
            _d = os.path.dirname(_f) or "."
            _by_dir.setdefault(_d, []).append(_f)
        _dirs_sorted = sorted(_by_dir.items(), key=lambda kv: (-sum(_score(x) for x in kv[1][:10]), kv[0]))[:10]
        _lines = ["PROJEKAT: %s (ukupno %d koda)" % (proj, len(_all)),
                  "NAJRELEVANTNIJI FAJLOVI (rang po zahtjevu):"]
        _lines += ["- " + f for f in _ranked]
        _lines.append("STRUKTURA (dir: broj fajlova, primjeri):")
        for _d, _fs in _dirs_sorted:
            _ex = ", ".join(os.path.basename(x) for x in _fs[:6])
            _lines.append("- %s/ (%d): %s%s" % (_d, len(_fs), _ex, " ..." if len(_fs) > 6 else ""))
        if len(_all) > len(_ranked):
            _lines.append("[... jos %d fajlova; koristi code_index action=search za tacnu lokaciju]" % (len(_all) - len(_ranked)))
        try:
            _mcpf = os.path.join(proj, ".mcp.json")
            if os.path.isfile(_mcpf):
                _md = json.load(open(_mcpf, "r", encoding="utf-8"))
                _ms = list((_md.get("mcpServers") or _md.get("mcp") or {}).keys())
                if _ms:
                    _lines.append("MCP serveri u projektu (.mcp.json): " + ", ".join(_ms[:10]) +
                                  " (mcp_project action=add name=<ime> confirm=true)")
        except Exception:
            pass
        _txt = "\n".join(_lines) + "\n"
        # pravila: projekat + jedan nivo iznad (AGENTS/CLAUDE/.cursorrules)
        _rule_txt = ""
        try:
            _seen_r = set()
            for _base in (os.path.dirname(os.path.abspath(proj)), os.path.abspath(proj)):
                for _nm in ("AGENTS.md", "CLAUDE.md", "CLAUDE.local.md", "GEMINI.md", ".cursorrules", ".clinerules", ".gama/rules.md"):
                    _rp = os.path.join(_base, _nm)
                    if _rp in _seen_r or not os.path.isfile(_rp):
                        continue
                    _seen_r.add(_rp)
                    try:
                        _rt = open(_rp, "r", encoding="utf-8", errors="replace").read()[:1800]
                    except Exception:
                        continue
                    if _rt.strip():
                        _rule_txt += "\n### %s\n%s\n" % (_rp, _rt)
            if _rule_txt:
                _txt += "\nPROJEKTNA PRAVILA:" + _rule_txt
        except Exception:
            pass
        return _txt[:chars]
    except Exception:
        return ""


CODE_INDEX_DIR = "/tmp/gama_index"


def code_index_path(proj):
    import hashlib as _hl
    os.makedirs(CODE_INDEX_DIR, exist_ok=True)
    return os.path.join(CODE_INDEX_DIR, _hl.sha1(os.path.abspath(proj).encode("utf-8", "replace")).hexdigest()[:16] + ".json")


def code_index_build(proj, force=False):
    """CODE_INDEX_V1: file names + symbols (Python AST; regex for js/ts/go/rust) + imports.
    Cache in /tmp/gama_index; rebuild when mtime changes or force."""
    try:
        import ast as _ast, hashlib as _hl, json as _js
        proj = os.path.abspath(proj or "")
        if not proj or not os.path.isdir(proj):
            return {"ok": False, "err": "project does not exist: %s" % proj}
        idx_p = code_index_path(proj)
        newest = 0.0
        try:
            _raw_max = os.environ.get("GAMA_CODEINDEX_MAX_FILES")
            if _raw_max is None:
                _raw_max = os.environ.get("GAMA_CODE_INDEX_MAX_FILES", "0")
            _max_idx_files = int(_raw_max or 0)
        except (TypeError, ValueError):
            _max_idx_files = 0
        if _max_idx_files < 0:
            _max_idx_files = 0
        _ignore_sig = ""
        try:
            import hashlib as _hl2
            _gi_parts = []
            for _r, _ds, _fs in os.walk(proj):
                _ds[:] = sorted(d for d in _ds if d not in (".git", "node_modules", "__pycache__", ".venv", "venv"))
                if ".gitignore" in _fs:
                    _gp = os.path.join(_r, ".gitignore")
                    try:
                        _stg = os.stat(_gp)
                        _gi_parts.append("%s:%s:%s" % (os.path.relpath(_gp, proj), _stg.st_mtime_ns, _stg.st_size))
                    except Exception:
                        pass
            _ignore_sig = _hl2.sha1("|".join(_gi_parts).encode("utf-8", "replace")).hexdigest()
        except Exception:
            _ignore_sig = ""
        _skip = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
                 ".mypy_cache", ".pytest_cache", "target", ".next", "coverage"}
        _exts = {".py": "python", ".js": "js", ".jsx": "js", ".ts": "ts", ".tsx": "ts",
                 ".go": "go", ".rs": "rust", ".java": "java", ".rb": "ruby", ".php": "php",
                 ".cs": "csharp", ".c": "c", ".cpp": "cpp", ".h": "c", ".sql": "sql"}
        _capped = False
        try:
            from gama_core.integrations.path_ignore import walk_files as _walk_files
            _walked = _walk_files(
                proj, exts=tuple(_exts.keys()), skip_dirs=_skip,
                max_files=(_max_idx_files + 1) if _max_idx_files > 0 else 0,
                use_gitignore=True, skip_hidden_dirs=True,
                skip_hidden_files=False,
            )
        except Exception:
            _walked = []
            try:
                for _root, _dirs, _fs in os.walk(proj):
                    _dirs[:] = [d for d in _dirs if d not in _skip and not d.startswith(".")]
                    for _f in sorted(_fs):
                        if os.path.splitext(_f)[1].lower() in _exts:
                            _walked.append(os.path.join(_root, _f))
            except Exception:
                _walked = []
            _walked.sort()
        if _max_idx_files > 0 and len(_walked) > _max_idx_files:
            _capped = True
            _walked = _walked[:_max_idx_files]
        _file_parts = []
        for _fp in _walked:
            try:
                _stx = os.stat(_fp)
                _file_parts.append("%s:%d:%d" % (
                    os.path.relpath(_fp, proj), int(_stx.st_size), int(_stx.st_mtime_ns)))
            except Exception:
                continue
        _file_sig = _hl.sha1("|".join(_file_parts).encode("utf-8", "replace")).hexdigest()
        old = None
        try:
            old = _js.load(open(idx_p, "r", encoding="utf-8"))
            newest = float(old.get("newest") or 0)
            _old_max = old.get("max_files", -1)
            _old_sig = old.get("ignore_sig", "")
            if (not force and _old_max == _max_idx_files and _old_sig == _ignore_sig
                    and old.get("file_sig", "") == _file_sig
                    and str(old.get("root") or "") == proj):
                out = {"ok": True, "cached": True, **{k: old.get(k) for k in ("files", "symbols", "imports", "counts", "root")}}
                out["capped"] = bool(old.get("capped", False))
                return out
        except Exception:
            old = None
        files = []
        symbols = []
        imports = {}
        _old_files = {}
        _old_syms = {}
        _old_imp = {}
        try:
            for _of in (old or {}).get("files") or []:
                _old_files[str(_of.get("path"))] = _of
            for _osy in (old or {}).get("symbols") or []:
                _old_syms.setdefault(str(_osy.get("file")), []).append(_osy)
            _old_imp = dict((old or {}).get("imports") or {})
        except Exception:
            pass
        _n = 0
        for _fp in _walked:
            _f = os.path.basename(_fp)
            _ex = os.path.splitext(_f)[1].lower()
            if _ex not in _exts:
                continue
            try:
                _st = os.stat(_fp)
            except Exception:
                continue
            _rel = os.path.relpath(_fp, proj)
            _of = _old_files.get(_rel)
            if (not force and _of and int(_of.get("size") or -1) == int(_st.st_size)
                    and int(_of.get("mtime") or -1) == int(_st.st_mtime)):
                files.append(_of)
                symbols.extend(_old_syms.get(_rel, []))
                if _rel in _old_imp:
                    imports[_rel] = _old_imp[_rel]
                newest = max(newest, float(_st.st_mtime))
                _n += 1
                continue
            files.append({"path": _rel, "lang": _exts[_ex], "size": int(_st.st_size), "mtime": int(_st.st_mtime)})
            newest = max(newest, float(_st.st_mtime))
            try:
                _txt = open(_fp, "r", encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            if _exts[_ex] == "python":
                try:
                    _tr = _ast.parse(_txt)
                    for _nd in _ast.walk(_tr):
                        if isinstance(_nd, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                            symbols.append({"name": _nd.name, "file": _rel, "line": int(_nd.lineno), "kind": "func"})
                        elif isinstance(_nd, _ast.ClassDef):
                            symbols.append({"name": _nd.name, "file": _rel, "line": int(_nd.lineno), "kind": "class"})
                    _mods = []
                    for _nd in _ast.walk(_tr):
                        if isinstance(_nd, _ast.Import):
                            _mods += [a.name for a in _nd.names]
                        elif isinstance(_nd, _ast.ImportFrom) and _nd.module:
                            _mods.append(_nd.module)
                    if _mods:
                        imports[_rel] = sorted(set(_mods))[:40]
                except Exception:
                    pass
            else:
                _lang = _exts[_ex]
                if _lang in ("js", "ts"):
                    _pat = r"(?:function|class)\s+([A-Za-z_$][\w$]*)|(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:function|\()"
                elif _lang == "go":
                    _pat = r"func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)"
                elif _lang == "rust":
                    _pat = r"(?:fn|struct|enum|trait)\s+([A-Za-z_]\w*)"
                elif _lang in ("java", "csharp", "c", "cpp"):
                    _pat = r"(?:class|interface|enum|struct)\s+([A-Za-z_]\w*)"
                else:
                    _pat = None
                if _pat:
                    for _m in _re.finditer(_pat, _txt):
                        _nm = _m.group(1) or (_m.group(2) if _m.lastindex and _m.lastindex >= 2 else None)
                        if _nm:
                            _line = _txt.count("\n", 0, _m.start()) + 1
                            symbols.append({"name": _nm, "file": _rel, "line": _line, "kind": "symbol"})
            _n += 1
        _data = {"root": proj, "ts": time.time(), "newest": newest, "files": files,
                 "symbols": symbols, "imports": imports,
                 "counts": {"files": len(files), "symbols": len(symbols)},
                 "capped": _capped, "max_files": _max_idx_files,
                 "ignore_sig": _ignore_sig, "file_sig": _file_sig}
        try:
            _tmp = idx_p + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                _js.dump(_data, _f)
            os.replace(_tmp, idx_p)
        except Exception:
            pass
        return {"ok": True, "cached": False, **_data}
    except Exception as e:
        return {"ok": False, "err": "code_index: %s" % str(e)[:200]}
