#!/usr/bin/env python3
"""GAMA LSP manager — native JSON-RPC (stdio) for pyright, tsserver, clangd, gopls, rust-analyzer.

API (line/col are 1-based, like gama_lsp_rename.py; LSP wire is 0-based UTF-16):
    diagnostics(file)                 -> {ok, server, diagnostics:[...]}
    hover(file, line, col)            -> {ok, server, contents, range}
    rename(file, line, col, new, apply=False) -> {ok, server, mode, changes, files}
    servers()                         -> availability matrix

CLI:
    python3 gama_lsp_manager.py servers --json
    python3 gama_lsp_manager.py diagnostics FILE --json
    python3 gama_lsp_manager.py hover FILE LINE COL --json
    python3 gama_lsp_manager.py rename FILE LINE COL NEW [--apply] --json
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

VERSION = "LSP_FULL_V1"
BASE = os.path.dirname(os.path.abspath(__file__))
LSP_HOME = os.path.join(BASE, "lsp")
BIN = os.path.join(LSP_HOME, "bin")
NPM_BIN = os.path.join(LSP_HOME, "npm", "node_modules", ".bin")
NPM_MODULES = os.path.join(LSP_HOME, "npm", "node_modules")
LOGS = os.path.join(LSP_HOME, "logs")
DEFAULT_TIMEOUT = float(os.environ.get("GAMA_LSP_TIMEOUT", "20"))
MAX_FILE = 4 * 1024 * 1024
_BLOCKED = ("/proc", "/sys", "/dev", "/boot", "/run")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SEV = {1: "error", 2: "warning", 3: "info", 4: "hint"}


class LspError(Exception):
    pass


# ---------------------------------------------------------------- languages
def _exe(name: str) -> str | None:
    for cand in (os.path.join(BIN, name), os.path.join(NPM_BIN, name), shutil.which(name) or ""):
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


def _node() -> str | None:
    return shutil.which("node")


def _server_spec(lang: str) -> dict | None:
    if lang == "python":
        py = _exe("pyright-langserver")
        return {"name": "pyright", "cmd": [py, "--stdio"], "lang_id": "python",
                "caps": {"python": {"analysis": {"autoSearchPaths": True,
                                                 "useLibraryCodeForTypes": True,
                                                 "diagnosticMode": "openFilesOnly"},
                                    "defaultInterpreterPath": sys.executable}}} if py else None
    if lang in ("typescript", "javascript"):
        tls = _exe("typescript-language-server")
        if not tls:
            return None
        ts_lib = os.path.join(NPM_MODULES, "typescript", "lib")
        ts = os.path.join(ts_lib, "tsserver.js")
        init = {}
        if os.path.isfile(ts):
            # typescript-language-server >= 6 no longer accepts --tsserver-path;
            # the TS server is selected through initializationOptions instead.
            init = {"tsserver": {"path": ts, "logVerbosity": "terse",
                                 "fallbackPath": ts},
                    "typescript": {"tsdk": ts_lib},
                    "javascript": {"tsdk": ts_lib}}
        return {"name": "typescript-language-server",
                "cmd": [tls, "--stdio"],
                "lang_id": lang,
                "init": init,
                "caps": {"typescript": {"tsdk": ts_lib},
                         "javascript": {"tsdk": ts_lib}}}
    if lang in ("c", "cpp", "objc"):
        cl = _exe("clangd")
        # --query-driver lets clangd reuse the local gcc toolchain include
        # paths (stddef.h & friends) when no compile_commands.json exists.
        return {"name": "clangd",
                "cmd": [cl, "--log=error", "--header-insertion=never",
                        "--query-driver=/usr/bin/gcc*,/usr/bin/g++,/usr/bin/cc,/usr/bin/c++"],
                "lang_id": lang, "caps": {}} if cl else None
    if lang == "go":
        gp = _exe("gopls")
        return {"name": "gopls", "cmd": [gp], "lang_id": "go",
                "init": {"usePlaceholders": False}, "caps": {"gopls": {}}} if gp else None
    if lang == "rust":
        ra = _exe("rust-analyzer")
        # Local rustup (lsp/cargo + lsp/rustup) provides cargo/rustc, so
        # `cargo check` diagnostics are available without system changes.
        return {"name": "rust-analyzer", "cmd": [ra], "lang_id": "rust",
                "init": {"checkOnSave": True,
                         "check": {"command": "check", "workspace": False},
                         "diagnostics": {"enable": True,
                                         "experimental": {"enable": True},
                                         "styleLints": {"enable": False}},
                         "cargo": {"buildScripts": {"enable": False}},
                         "procMacro": {"enable": False}},
                "caps": {"rust-analyzer": {"checkOnSave": True,
                                           "check": {"command": "check"}}}} if ra else None
    return None


EXT_LANG = {".py": "python", ".pyi": "python", ".ts": "typescript", ".tsx": "typescript",
            ".mts": "typescript", ".cts": "typescript", ".js": "javascript", ".jsx": "javascript",
            ".mjs": "javascript", ".cjs": "javascript", ".c": "c", ".h": "c",
            ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp",
            ".go": "go", ".rs": "rust"}


def language_of(path: str) -> str | None:
    return EXT_LANG.get(os.path.splitext(path)[1].lower())


def servers() -> dict:
    out = {}
    for lang in ("python", "typescript", "javascript", "c", "cpp", "go", "rust"):
        spec = _server_spec(lang)
        out[lang] = {"available": bool(spec), "server": spec["name"] if spec else None}
    for name in ("pyright-langserver", "typescript-language-server", "clangd", "gopls", "rust-analyzer"):
        out.setdefault("_bins", {})[name] = _exe(name)
    out["_jedi"] = _jedi_available()
    out["_node"] = _node()
    out["_timeout"] = DEFAULT_TIMEOUT
    return out


def _jedi_available() -> bool:
    sys.path.insert(0, os.path.join(LSP_HOME, "py"))
    try:
        import jedi  # noqa: F401
        return True
    except Exception:
        return False


# ------------------------------------------------------------------- utils
def _guard(path: str) -> str:
    if not isinstance(path, str) or not path.strip():
        raise LspError("file je obavezan")
    real = os.path.realpath(os.path.expanduser(path.strip()))
    for prefix in _BLOCKED:
        if real == prefix or real.startswith(prefix + "/"):
            raise LspError("putanja je blokirana: %s" % prefix)
    if not os.path.isfile(real):
        raise LspError("file does not exist: %s" % real)
    if not os.access(real, os.R_OK):
        raise LspError("fajl nije citljiv: %s" % real)
    if os.path.getsize(real) > MAX_FILE:
        raise LspError("fajl je prevelik (>%d B)" % MAX_FILE)
    return real


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="surrogateescape", newline="") as fh:
        return fh.read()


def _write(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
        fh.write(text)


def _uri(path: str) -> str:
    return Path(os.path.realpath(path)).as_uri()


def _path_of(uri: str) -> str:
    from urllib.parse import unquote, urlparse
    p = urlparse(uri)
    return unquote(p.path) if p.scheme == "file" else uri


def _lines(text: str):
    return text.splitlines(keepends=True)


def _py_to_utf16(line_text: str, py_col: int) -> int:
    return len(line_text[:py_col].encode("utf-16-le")) // 2


def _utf16_to_py(line_text: str, u16: int) -> int:
    used = 0
    for i, ch in enumerate(line_text):
        if used >= u16:
            return i
        used += 2 if ord(ch) > 0xFFFF else 1
    return len(line_text)


def _root_for(path: str, lang: str) -> str:
    env = os.environ.get("GAMA_LSP_ROOT")
    if env and os.path.isdir(env):
        return os.path.realpath(env)
    markers = {"python": ("pyproject.toml", "setup.cfg", "setup.py", "tox.ini"),
               "typescript": ("tsconfig.json", "jsconfig.json", "package.json"),
               "javascript": ("tsconfig.json", "jsconfig.json", "package.json"),
               "go": ("go.mod",), "rust": ("Cargo.toml",),
               "c": ("compile_commands.json", ".clangd"), "cpp": ("compile_commands.json", ".clangd")}
    cur = Path(path).resolve().parent
    names = markers.get(lang, ())
    for parent in [cur] + list(cur.parents):
        if any((parent / n).exists() for n in names):
            return str(parent)
        if (parent / ".git").exists():
            return str(parent)
    return str(cur)


# ------------------------------------------------------------------- JSON-RPC
class Rpc:
    def __init__(self, name: str, argv: list[str], cwd: str, env: dict):
        os.makedirs(LOGS, exist_ok=True)
        self.name = name
        self.logpath = os.path.join(LOGS, "%s.log" % name)
        self._log = open(self.logpath, "ab", buffering=0)
        self._log.write(("\n=== %s %s\n" % (time.strftime("%F %T"), " ".join(argv))).encode())
        self.proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self._log)
        self._next = 0
        self._lock = threading.Lock()
        self._wlock = threading.Lock()
        self._pending: dict[int, dict] = {}
        self._diag: dict[str, dict] = {}
        self._diag_evt: dict[str, threading.Event] = {}
        self._folders: list = []
        self._stderr_tail = []
        self._status: dict = {}
        self._ready = threading.Event()
        self._idle = threading.Event()
        self._idle.set()
        self.closed = False
        self._t = threading.Thread(target=self._reader, daemon=True)
        self._t.start()

    # -- framing
    def _send(self, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        head = b"Content-Length: %d\r\n\r\n" % len(body)
        with self._wlock:
            try:
                self.proc.stdin.write(head + body)
                self.proc.stdin.flush()
            except (BrokenPipeError, ValueError):
                raise LspError("server %s je zatvoren (stdin)" % self.name)

    def _reader(self):
        stream = self.proc.stdout
        try:
            while True:
                headers = {}
                while True:
                    line = stream.readline()
                    if not line:
                        return
                    if line in (b"\r\n", b"\n"):
                        break
                    if b":" in line:
                        k, v = line.split(b":", 1)
                        headers[k.strip().lower()] = v.strip()
                try:
                    n = int(headers.get(b"content-length", b"0"))
                except ValueError:
                    n = 0
                if n <= 0 or n > 64 * 1024 * 1024:
                    continue
                chunks = []
                left = n
                while left > 0:
                    part = stream.read(left)
                    if not part:
                        return
                    chunks.append(part)
                    left -= len(part)
                body = b"".join(chunks)
                if not body:
                    return
                try:
                    msg = json.loads(body.decode("utf-8", "replace"))
                except Exception:
                    continue
                self._dispatch(msg)
        except Exception:
            pass

    def _dispatch(self, msg: dict):
        if "id" in msg and ("result" in msg or "error" in msg):
            slot = self._pending.get(msg["id"])
            if slot:
                slot["msg"] = msg
                slot["evt"].set()
            return
        method = msg.get("method", "")
        if method == "$/progress":
            p = msg.get("params") or {}
            tok = str(p.get("token", ""))
            v = p.get("value") or {}
            if "cachePriming" in tok or "Roots Scanned" in tok:
                if v.get("kind") == "begin":
                    self._idle.clear()
                elif v.get("kind") == "end":
                    self._idle.set()
            return
        if method in ("experimental/serverStatus", "rust-analyzer/serverStatus"):
            p = msg.get("params") or {}
            self._status = p
            if p.get("quiescent") and p.get("health") in (None, "ok"):
                self._ready.set()
            return
        if method == "textDocument/publishDiagnostics":
            p = msg.get("params") or {}
            uri = p.get("uri", "")
            prev = self._diag.get(uri, {})
            self._diag[uri] = {"version": p.get("version"), "diagnostics": p.get("diagnostics") or [],
                               "seq": int(prev.get("seq", 0)) + 1,
                               "pull": False, "at": time.time()}
            evt = self._diag_evt.get(uri)
            if evt:
                evt.set()
            return
        if "id" in msg and method:
            self._server_request(msg)

    def _server_request(self, msg: dict):
        method = msg.get("method", "")
        mid = msg["id"]
        if method == "workspace/configuration":
            items = (msg.get("params") or {}).get("items") or []
            result = [None] * max(1, len(items))
        elif method == "workspace/workspaceFolders":
            result = self._folders or []
        elif method in ("client/registerCapability", "client/unregisterCapability",
                        "window/workDoneProgress/create", "window/showMessageRequest"):
            result = None
        elif method == "workspace/applyEdit":
            result = {"applied": False}
        else:
            result = None
        try:
            self._send({"jsonrpc": "2.0", "id": mid, "result": result})
        except LspError:
            pass

    # -- API
    def request(self, method: str, params: dict, timeout: float | None = None):
        if self.closed:
            raise LspError("server %s je zatvoren" % self.name)
        with self._lock:
            self._next += 1
            mid = self._next
        evt = threading.Event()
        self._pending[mid] = {"evt": evt, "msg": None}
        self._send({"jsonrpc": "2.0", "id": mid, "method": method, "params": params})
        ok = evt.wait(timeout or DEFAULT_TIMEOUT)
        slot = self._pending.pop(mid, None) or {}
        if not ok:
            self._kill()
            tail = self.tail(400)
            raise LspError("timeout %.1fs: %s (%s)%s" % (
                timeout or DEFAULT_TIMEOUT, method, self.name,
                (" | log: " + tail.replace("\n", " ")[-380:]) if tail else ""))
        msg = slot.get("msg") or {}
        if "error" in msg:
            err = msg["error"] or {}
            raise LspError("%s: %s" % (method, err.get("message") or err))
        return msg.get("result")

    def notify(self, method: str, params: dict):
        self._send({"jsonrpc": "2.0", "method": method, "params": params})

    def tail(self, limit: int = 700) -> str:
        try:
            with open(self.logpath, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - limit))
                return fh.read().decode("utf-8", "replace").strip()
        except Exception:
            return ""

    def _kill(self):
        self.closed = True
        try:
            self.proc.terminate()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=2)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass

    def close(self):
        if self.closed:
            return
        try:
            self.request("shutdown", None, timeout=3)
        except Exception:
            pass
        try:
            self.notify("exit", None)
        except Exception:
            pass
        try:
            self.proc.wait(timeout=2)
        except Exception:
            self._kill()
        self.closed = True
        try:
            self._log.close()
        except Exception:
            pass


class Session:
    _seq = 0

    def __init__(self, spec: dict, root: str, timeout: float | None = None):
        self.spec = spec
        self.root = root
        init_timeout = float(timeout or DEFAULT_TIMEOUT)
        self.docs: dict[str, int] = {}
        self.hashes: dict[str, int] = {}
        self.caps: dict = {}
        env = dict(os.environ)
        gobin = os.path.join(LSP_HOME, "goroot", "bin")
        cargo_bin = os.path.join(LSP_HOME, "cargo", "bin")
        env["PATH"] = os.pathsep.join([BIN, NPM_BIN, gobin, cargo_bin, env.get("PATH", "")])
        env["NODE_PATH"] = NPM_MODULES
        if os.path.isdir(os.path.join(LSP_HOME, "goroot")):
            env.setdefault("GOROOT", os.path.join(LSP_HOME, "goroot"))
        if os.path.isdir(os.path.join(LSP_HOME, "cargo")):
            env.setdefault("CARGO_HOME", os.path.join(LSP_HOME, "cargo"))
            env.setdefault("RUSTUP_HOME", os.path.join(LSP_HOME, "rustup"))
            env.setdefault("CARGO_TARGET_DIR", os.path.join(LSP_HOME, "cargo-target"))
        env.setdefault("PYTHONUNBUFFERED", "1")
        self.rpc = Rpc(spec["name"], spec["cmd"], root, env)
        self.rpc._folders = [{"uri": _uri(root), "name": os.path.basename(root) or "root"}]
        res = self.rpc.request("initialize", {
            "processId": os.getpid(),
            "clientInfo": {"name": "gama-harness", "version": VERSION},
            "rootUri": _uri(root),
            "rootPath": root,
            "workspaceFolders": self.rpc._folders,
            "capabilities": {
                "workspace": {"workspaceFolders": True, "configuration": True,
                              "didChangeConfiguration": {"dynamicRegistration": False},
                              "applyEdit": True},
                "textDocument": {
                    "synchronization": {"didSave": True, "dynamicRegistration": False},
                    "publishDiagnostics": {"relatedInformation": True, "versionSupport": True},
                    "diagnostic": {"dynamicRegistration": False, "relatedDocumentSupport": True},
                    "hover": {"contentFormat": ["markdown", "plaintext"]},
                    "rename": {"prepareSupport": True},
                },
                "window": {"workDoneProgress": True, "showMessage": {}},
            },
            "initializationOptions": spec.get("init") or {},
        }, timeout=init_timeout)
        self.caps = (res or {}).get("capabilities") or {}
        self.rpc.notify("initialized", {})
        if spec.get("caps"):
            try:
                self.rpc.notify("workspace/didChangeConfiguration", {"settings": spec["caps"]})
            except LspError:
                pass
        if spec["name"] == "rust-analyzer":
            # rust-analyzer answers initialize before the crate graph is built.
            # Poll analyzerStatus instead of relying on (unsupported) serverStatus.
            deadline = time.time() + float(os.environ.get("GAMA_LSP_RUST_WARMUP", "20"))
            while time.time() < deadline:
                try:
                    st = str(self.rpc.request("rust-analyzer/analyzerStatus", {}, timeout=4))
                except Exception:
                    break
                if "Loaded" in st and "packages" in st and "failed to load workspace" not in st:
                    break
                time.sleep(0.25)

    def open(self, path: str, text: str) -> str:
        uri = _uri(path)
        h = hash(text)
        if uri in self.docs:
            if self.hashes.get(uri) == h:
                return uri
            self.docs[uri] += 1
            ver = self.docs[uri]
            self.hashes[uri] = h
            self.rpc.notify("textDocument/didChange", {
                "textDocument": {"uri": uri, "version": ver},
                "contentChanges": [{"text": text}]})
            return uri
        self.docs[uri] = 1
        self.hashes[uri] = h
        self.rpc.notify("textDocument/didOpen", {"textDocument": {
            "uri": uri, "languageId": self.spec["lang_id"], "version": 1, "text": text}})
        if self.spec["name"] == "rust-analyzer":
            # wait briefly for cachePriming to start, then for it to finish
            t0 = time.time()
            while time.time() - t0 < 1.5 and self.rpc._idle.is_set():
                time.sleep(0.05)
            if not self.rpc._idle.is_set():
                self.rpc._idle.wait(float(os.environ.get("GAMA_LSP_RUST_INDEX", "20")))
        return uri

    def close_doc(self, path: str):
        uri = _uri(path)
        if uri in self.docs:
            try:
                self.rpc.notify("textDocument/didClose", {"textDocument": {"uri": uri}})
            except LspError:
                pass

    def diagnostics(self, path: str, text: str, timeout: float | None = None) -> list:
        uri = _uri(path)
        to = timeout or DEFAULT_TIMEOUT
        evt = self.rpc._diag_evt.setdefault(uri, threading.Event())
        evt.clear()
        cur = self.rpc._diag.get(uri) or {}
        baseline = cur.get("seq", 0)
        same_doc = uri in self.docs and self.hashes.get(uri) == hash(text)
        self.open(path, text)
        try:
            self.rpc.notify("textDocument/didSave", {"textDocument": {"uri": uri}, "text": text})
        except LspError:
            pass
        if (same_doc and baseline and self.spec["name"] != "rust-analyzer"
                and not self.caps.get("diagnosticProvider")):
            # Content unchanged since the last publish: server won't republish on
            # didSave alone, so reuse diagnostics for the identical document.
            return [_norm_diag(d) for d in (cur.get("diagnostics") or [])]
        if self.spec["name"] == "rust-analyzer":
            # Pull diagnostics: retry while the crate graph / indexing is busy
            # ("server cancelled the request"). Native RA diagnostics include
            # type mismatches and unresolved names once indexing settles.
            deadline = time.time() + to
            while time.time() < deadline:
                try:
                    res = self.rpc.request("textDocument/diagnostic",
                                           {"textDocument": {"uri": uri}},
                                           timeout=max(3, min(10, deadline - time.time())))
                except LspError:
                    time.sleep(0.6)
                    continue
                if isinstance(res, dict):
                    items = res.get("items")
                    if items is None and res.get("kind") == "unchanged":
                        items = (self.rpc._diag.get(uri) or {}).get("diagnostics") or []
                    if isinstance(items, list):
                        return [_norm_diag(d) for d in items]
                time.sleep(0.5)
            return []
        if self.caps.get("diagnosticProvider"):
            try:
                res = self.rpc.request("textDocument/diagnostic",
                                       {"textDocument": {"uri": uri}}, timeout=to)
                if isinstance(res, dict):
                    items = res.get("items")
                    if items is None and res.get("kind") == "unchanged":
                        items = (self.rpc._diag.get(uri) or {}).get("diagnostics") or []
                    if isinstance(items, list):
                        return [_norm_diag(d) for d in items]
            except LspError:
                pass
        return self._wait_push(uri, to, baseline, evt)

    def _wait_push(self, uri: str, timeout: float, baseline: int = 0,
                   evt: threading.Event | None = None, settle: float = 0.35) -> list:
        deadline = time.time() + timeout
        evt = evt or self.rpc._diag_evt.setdefault(uri, threading.Event())
        while time.time() < deadline:
            evt.wait(min(0.4, max(0.05, deadline - time.time())))
            evt.clear()
            cur = self.rpc._diag.get(uri) or {}
            if cur.get("seq", 0) > baseline:
                # give the server a moment to publish grouped/cargo diagnostics
                time.sleep(settle)
                cur = self.rpc._diag.get(uri) or cur
                return [_norm_diag(d) for d in (cur.get("diagnostics") or [])]
        return []


_SESSIONS: dict[tuple, Session] = {}
_SLOCK = threading.Lock()


def _session_for(path: str, lang: str, timeout: float | None = None) -> Session:
    spec = _server_spec(lang)
    if not spec:
        raise LspError("nema LSP servera za jezik: %s" % lang)
    root = _root_for(path, lang)
    key = (spec["name"], root)
    with _SLOCK:
        sess = _SESSIONS.get(key)
        if sess and not sess.rpc.closed:
            return sess
        sess = Session(spec, root, timeout=timeout)
        _SESSIONS[key] = sess
        return sess


def close_all():
    with _SLOCK:
        for s in _SESSIONS.values():
            try:
                s.rpc.close()
            except Exception:
                pass
        _SESSIONS.clear()


def _norm_diag(d: dict) -> dict:
    rng = d.get("range") or {}
    st = rng.get("start") or {}
    en = rng.get("end") or {}
    return {
        "severity": _SEV.get(d.get("severity"), "info"),
        "message": d.get("message", ""),
        "source": d.get("source"),
        "code": d.get("code"),
        "line": int(st.get("line", 0)) + 1,
        "col": int(st.get("character", 0)) + 1,
        "end_line": int(en.get("line", 0)) + 1,
        "end_col": int(en.get("character", 0)) + 1,
        "range": {"start": st, "end": en},
    }


# ------------------------------------------------------------------- public API
def diagnostics(file: str, timeout: float | None = None) -> dict:
    try:
        path = _guard(file)
    except LspError as e:
        return {"ok": False, "error": str(e), "via": VERSION}
    lang = language_of(path)
    text = _read(path)
    if not lang:
        return {"ok": False, "error": "unknown language for %s" % os.path.basename(path),
                "via": VERSION, "server": None}
    try:
        sess = _session_for(path, lang, timeout=timeout)
        items = sess.diagnostics(path, text, timeout)
        errs = sum(1 for i in items if i["severity"] == "error")
        return {"ok": True, "via": VERSION, "server": sess.spec["name"], "lang": lang,
                "root": sess.root, "count": len(items), "errors": errs,
                "diagnostics": items}
    except Exception as e:
        out = {"ok": False, "via": VERSION, "server": None, "lang": lang, "error": str(e),
               "diagnostics": []}
        if lang == "python":
            out["diagnostics"] = _py_syntax_only(path)
            out["fallback"] = "py_syntax"
            out["degraded"] = True
            out["ok"] = True
        return out


def diagnostics_workspace(root, exts=None, limit=200, timeout=None):
    """Dijagnostika za folder: sekvencijalno po fajlu, uz cap i globalni rok."""
    t0 = time.time()
    real = os.path.realpath(os.path.expanduser(str(root or "").strip()))
    for p in _BLOCKED:
        if real == p or real.startswith(p + "/"):
            return {"ok": False, "via": VERSION, "error": "putanja je blokirana: %s" % p}
    if not os.path.isdir(real):
        return {"ok": False, "via": VERSION, "error": "folder ne postoji: %s" % real}
    lim = max(1, min(int(limit or 200), 2000))
    if isinstance(exts, str):
        exts = [x for x in exts.replace(",", " ").split() if x]
    want = set("." + x.lower().lstrip(".") for x in exts) if exts else None
    budget = float(timeout if timeout is not None else os.environ.get("GAMA_LSP_WS_TIMEOUT", "30"))
    deadline = t0 + budget
    skip = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
            ".mypy_cache", ".pytest_cache", "dist", "build", ".tox", ".idea"}
    picked, capped = [], False
    for dirpath, dirnames, filenames in os.walk(real, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in skip and not d.startswith("."))
        for fnm in sorted(filenames):
            ext = os.path.splitext(fnm)[1].lower()
            if fnm.startswith(".") or (want is not None and ext not in want):
                continue
            if want is None and ext not in EXT_LANG:
                continue
            full = os.path.join(dirpath, fnm)
            try:
                if os.path.islink(full) or os.path.getsize(full) > MAX_FILE:
                    continue
            except OSError:
                continue
            picked.append(full)
            if len(picked) >= lim:
                capped = True
                break
        if capped:
            break
    files, items, errors, warnings, truncated = [], [], 0, 0, False
    for fp in picked:
        left = deadline - time.time()
        if left <= 0.2:
            truncated = True
            break
        try:
            r = diagnostics(fp, timeout=max(2.0, min(DEFAULT_TIMEOUT, left)))
        except Exception as e:
            r = {"ok": False, "error": str(e)[:200], "diagnostics": []}
        diags = r.get("diagnostics") or []
        e_n = sum(1 for d in diags if d.get("severity") == "error")
        w_n = sum(1 for d in diags if d.get("severity") == "warning")
        errors += e_n
        warnings += w_n
        files.append({"file": fp, "ok": bool(r.get("ok")), "server": r.get("server"),
                      "lang": r.get("lang"), "count": len(diags), "errors": e_n,
                      "warnings": w_n, "error": r.get("error"), "diagnostics": diags})
        items.extend(dict(d, file=fp) for d in diags)
    return {"ok": True, "via": VERSION, "root": real, "files_total": len(picked),
            "files_scanned": len(files), "capped": capped, "truncated": truncated,
            "limit": lim, "timeout": budget, "count": len(items), "errors": errors,
            "warnings": warnings, "elapsed_ms": int((time.time() - t0) * 1000),
            "files": files, "items": items}


def _py_syntax_only(path: str) -> list:
    import ast
    try:
        ast.parse(_read(path), filename=path)
        return []
    except SyntaxError as e:
        return [{"severity": "error", "message": str(e.msg), "source": "python",
                 "code": None, "line": e.lineno or 1, "col": e.offset or 1,
                 "end_line": e.end_lineno or e.lineno or 1,
                 "end_col": e.end_offset or (e.offset or 1)}]


def _pos(path: str, text: str, line: int, col: int) -> dict:
    if line < 1 or col < 1:
        raise LspError("line/col su 1-based i moraju biti >= 1")
    lines = _lines(text)
    if line > len(lines):
        raise LspError("line %d je van fajla (%d linija)" % (line, len(lines)))
    lt = lines[line - 1].rstrip("\r\n")
    return {"line": line - 1, "character": _py_to_utf16(lt, min(col - 1, len(lt)))}


def hover(file: str, line: int, col: int, timeout: float | None = None) -> dict:
    try:
        path = _guard(file)
        lang = language_of(path)
        if not lang:
            raise LspError("nepoznat jezik")
        text = _read(path)
        sess = _session_for(path, lang)
        sess.open(path, text)
        res = None
        for attempt in range(4):
            try:
                res = sess.rpc.request("textDocument/hover",
                                       {"textDocument": {"uri": _uri(path)},
                                        "position": _pos(path, text, line, col)}, timeout=timeout)
                if res or lang != "rust":
                    break
            except LspError as e:
                if lang != "rust" or attempt == 3 or not any(
                        k in str(e) for k in ("content modified", "cancelled", "not indexed")):
                    raise
            time.sleep(0.7)
        if not res:
            return {"ok": True, "via": VERSION, "server": sess.spec["name"],
                    "contents": None, "note": "nema hover informacije"}
        c = res.get("contents")
        if isinstance(c, dict):
            text_c = c.get("value", "")
        elif isinstance(c, list):
            text_c = "\n\n".join(x.get("value", "") if isinstance(x, dict) else str(x) for x in c)
        else:
            text_c = str(c)
        return {"ok": True, "via": VERSION, "server": sess.spec["name"],
                "contents": text_c, "range": res.get("range")}
    except Exception as e:
        return {"ok": False, "via": VERSION, "error": str(e)}


_SCAN_SKIP = {".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
              "env", "dist", "build", ".mypy_cache", ".pytest_cache", ".ruff_cache",
              "target", ".tox", "site-packages", ".idea", ".vscode"}


def _word_at(text: str, line: int, col: int) -> str | None:
    lines = _lines(text)
    if line < 1 or line > len(lines):
        return None
    lt = lines[line - 1].rstrip("\r\n")
    i = min(max(col - 1, 0), len(lt))
    while i > 0 and (lt[i - 1].isalnum() or lt[i - 1] == "_"):
        i -= 1
    j = i
    while j < len(lt) and (lt[j].isalnum() or lt[j] == "_"):
        j += 1
    w = lt[i:j]
    return w if _IDENT_RE.match(w or "") else None


def _rename_candidates(path: str, lang: str, root: str, word: str,
                       limit: int = 120) -> list[str]:
    """Same-language files under root that mention `word` (bounded scan).

    Pyright (and some other servers) only rename symbols in files that are
    open/known to the server, so cross-file rename needs these opened first.
    """
    out: list[str] = []
    if not word or not root or not os.path.isdir(root):
        return out
    rx = re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(word))
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SCAN_SKIP and not d.startswith(".")]
        for fn in filenames:
            p = os.path.join(dirpath, fn)
            if p == path or language_of(p) != lang:
                continue
            try:
                if os.path.getsize(p) > MAX_FILE:
                    continue
                chunk = _read(p)
            except Exception:
                continue
            total += len(chunk)
            if rx.search(chunk):
                out.append(p)
                if len(out) >= limit or total > 8 * 1024 * 1024:
                    return out
    return out


def _collect_edits(we: dict) -> tuple[dict, list]:
    changes: dict[str, list] = {}
    unsupported: list = []
    for u, edits in (we.get("changes") or {}).items():
        changes.setdefault(u, []).extend(edits or [])
    for dch in we.get("documentChanges") or []:
        if "textDocument" in dch and "edits" in dch:
            changes.setdefault(dch["textDocument"]["uri"], []).extend(dch.get("edits") or [])
        else:
            unsupported.append(dch.get("kind") or "resourceOperation")
    return changes, unsupported


def _apply_workspace_edit(changes: dict) -> dict:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    report = []
    for uri, edits in changes.items():
        path = _path_of(uri)
        if not path.startswith("/"):
            report.append({"file": path, "applied": False, "reason": "non-file uri"})
            continue
        try:
            real = _guard(path)
        except LspError as e:
            report.append({"file": path, "applied": False, "reason": str(e)})
            continue
        text = _read(real)
        lines = _lines(text)
        norm = []
        for e in edits:
            r = e.get("range") or {}
            st, en = r.get("start") or {}, r.get("end") or {}
            sl, sc = int(st.get("line", 0)), int(st.get("character", 0))
            el, ec = int(en.get("line", 0)), int(en.get("character", 0))
            if sl >= len(lines):
                continue
            s_lt = lines[sl].rstrip("\r\n")
            e_lt = lines[el].rstrip("\r\n") if el < len(lines) else ""
            norm.append((sl, _utf16_to_py(s_lt, sc), el, _utf16_to_py(e_lt, ec), e.get("newText", "")))
        norm.sort(key=lambda x: (x[0], x[1]), reverse=True)
        new_text = text
        ok_all = True
        for sl, sc, el, ec, nt in norm:
            offset_s = sum(len(l) for l in lines[:sl]) + sc
            offset_e = sum(len(l) for l in lines[:el]) + ec
            if offset_s > offset_e or offset_e > len(new_text):
                ok_all = False
                break
            new_text = new_text[:offset_s] + nt + new_text[offset_e:]
        if not ok_all:
            report.append({"file": real, "applied": False, "reason": "nevalidan range"})
            continue
        backup = "%s.bak_lsp_%s" % (real, stamp)
        shutil.copy2(real, backup)
        _write(real, new_text)
        report.append({"file": real, "applied": True, "edits": len(norm), "backup": backup})
    return {"files": report}


def rename(file: str, line: int, col: int, new: str, apply: bool = False,
           timeout: float | None = None) -> dict:
    if not _IDENT_RE.match(new or ""):
        return {"ok": False, "via": VERSION, "error": "nevalidan novi identifikator: %r" % new}
    fallback_used = None
    try:
        path = _guard(file)
        lang = language_of(path)
        if not lang:
            raise LspError("nepoznat jezik")
        text = _read(path)
        word = _word_at(text, line, col)
        if word and word == new:
            return {"ok": False, "via": VERSION, "mode": "apply" if apply else "dry-run",
                    "error": "novo ime je isto kao postojece (%s)" % new}
        sess = _session_for(path, lang)
        sess.open(path, text)
        extras: list[str] = []
        # pyright only renames symbols in files the server has opened;
        # other servers (tsserver/gopls/clangd/RA) are project-aware already.
        cands = _rename_candidates(path, lang, sess.root, word or "") if lang == "python" else []
        for cand in cands:
            try:
                sess.open(cand, _read(cand))
                extras.append(cand)
            except Exception:
                continue
        if extras:
            time.sleep(0.15)
        res = None
        try:
            for attempt in range(4):
                try:
                    res = sess.rpc.request("textDocument/rename",
                                           {"textDocument": {"uri": _uri(path)},
                                            "position": _pos(path, text, line, col),
                                            "newName": new}, timeout=timeout)
                    break
                except LspError as e:
                    if lang != "rust" or attempt == 3 or not any(
                            k in str(e) for k in ("No references", "content modified",
                                                  "cancelled", "not indexed")):
                        raise
                    time.sleep(0.8)
        finally:
            for cand in extras:
                sess.close_doc(cand)
        if not res:
            return {"ok": True, "via": VERSION, "server": sess.spec["name"],
                    "mode": "dry-run" if not apply else "apply", "changes": [], "files": [],
                    "note": "server nije vratio WorkspaceEdit (nema simbola na poziciji)"}
        changes, unsupported = _collect_edits(res)
        preview = []
        total = 0
        for uri, edits in changes.items():
            p = _path_of(uri)
            src = _read(p) if os.path.isfile(p) else ""
            lines = _lines(src)
            per = []
            for e in edits:
                r = e.get("range") or {}
                sl = int((r.get("start") or {}).get("line", 0))
                sc = int((r.get("start") or {}).get("character", 0))
                el = int((r.get("end") or {}).get("line", sl))
                ec = int((r.get("end") or {}).get("character", sc))
                old = ""
                if sl < len(lines):
                    lt = lines[sl].rstrip("\r\n")
                    a = _utf16_to_py(lt, sc)
                    if el == sl:
                        old = lt[a:_utf16_to_py(lt, ec)]
                    else:
                        old = lt[a:]
                per.append({"line": sl + 1, "col": sc + 1, "old": old,
                            "new": e.get("newText", ""), "end_line": el + 1, "end_col": ec + 1})
                total += 1
            preview.append({"file": p, "edits": per})
        result = {"ok": True, "via": VERSION, "server": sess.spec["name"], "lang": lang,
                  "new_name": new, "mode": "apply" if apply else "dry-run",
                  "edit_count": total, "changes": preview,
                  "files": [p["file"] for p in preview]}
        if unsupported:
            result["unsupported_operations"] = unsupported
        if apply:
            result["write"] = _apply_workspace_edit(changes)
            result["applied"] = all(f.get("applied") for f in result["write"].get("files", []))
        return result
    except Exception as e:
        if os.path.splitext(str(file))[1].lower() in (".py", ".pyi"):
            fb = _jedi_rename(file, line, col, new, apply)
            if fb is not None:
                fb["lsp_error"] = str(e)
                fb["server"] = None
                fb["fallback"] = "jedi"
                return fb
        return {"ok": False, "via": VERSION, "error": str(e), "mode": "apply" if apply else "dry-run"}


def _jedi_rename(file: str, line: int, col: int, new: str, apply: bool) -> dict | None:
    sys.path.insert(0, BASE)
    sys.path.insert(0, os.path.join(LSP_HOME, "py"))
    try:
        import gama_lsp_rename as g
        res = g.rename(file, line, col, new, apply=apply)
        if not isinstance(res, dict):
            return None
        res = dict(res)
        res["via"] = "JEDI_FALLBACK_V1"
        return res
    except Exception:
        return None


# ------------------------------------------------------------------------ CLI
def _main(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="gama_lsp_manager", description="GAMA native LSP manager")
    ap.add_argument("--json", action="store_true", default=False)
    ap.add_argument("--timeout", type=float, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def _sp(name):
        # global flags are also accepted AFTER the subcommand
        p = sub.add_parser(name)
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        p.add_argument("--timeout", type=float, default=argparse.SUPPRESS)
        return p

    _sp("servers")
    p = _sp("diagnostics"); p.add_argument("file")
    p = _sp("hover"); p.add_argument("file"); p.add_argument("line", type=int)
    p.add_argument("col", type=int)
    p = _sp("rename"); p.add_argument("file"); p.add_argument("line", type=int)
    p.add_argument("col", type=int); p.add_argument("new"); p.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "servers":
        out = {"ok": True, "via": VERSION, "servers": servers()}
        code = 0
    elif a.cmd == "diagnostics":
        out = diagnostics(a.file, a.timeout); code = 0 if out.get("ok") else 1
    elif a.cmd == "hover":
        out = hover(a.file, a.line, a.col, a.timeout); code = 0 if out.get("ok") else 1
    else:
        out = rename(a.file, a.line, a.col, a.new, a.apply, a.timeout)
        code = 0 if out.get("ok") else 1
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(_human(out))
    return code


def _human(o: dict) -> str:
    if not o.get("ok"):
        return "GREŠKA: %s" % o.get("error")
    if "diagnostics" in o:
        lines = ["%s (%s): %d nalaza, %d grešaka" % (o.get("server"), o.get("root", ""),
                                                     o.get("count", 0), o.get("errors", 0))]
        for d in o["diagnostics"][:40]:
            lines.append("  %s:%s:%s %s %s" % (d["line"], d["col"], d["severity"],
                                               d.get("source") or "", d["message"][:160]))
        return "\n".join(lines)
    if "contents" in o:
        return o.get("contents") or "(nema hover informacije)"
    if "edit_count" in o:
        lines = ["%s %s: %d izmjena u %d fajlova" % (o.get("server"), o.get("mode"),
                                                     o["edit_count"], len(o.get("files", [])))]
        for f in o["changes"]:
            lines.append("  %s" % f["file"])
            for e in f["edits"][:20]:
                lines.append("    %d:%d %s -> %s" % (e["line"], e["col"], e["old"], e["new"]))
        return "\n".join(lines)
    if "servers" in o:
        return "\n".join("%-12s %s" % (k, v) for k, v in o["servers"].items())
    return json.dumps(o, ensure_ascii=False)


if __name__ == "__main__":
    try:
        rc = _main(sys.argv[1:])
    except BrokenPipeError:
        rc = 0
    except Exception:
        traceback.print_exc()
        rc = 1
    finally:
        close_all()
    raise SystemExit(rc)
