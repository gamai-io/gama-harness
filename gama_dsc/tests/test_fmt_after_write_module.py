"""Offline characterization tests for gama_fmt_after_write.fmt_after_write and harness wrapper g._fmt_after_write."""
import os
import sys
import types

import pytest

import gama_fmt_after_write as faw
import gama_harness as g


class _OS:
    """Proxy over os that records calls and uses a private environ."""

    sep = os.sep

    def __init__(self, env=None, abspath_raises=False):
        self.environ = dict(env or {})
        self.abspath_calls = []
        self._raise = abspath_raises
        self.path = types.SimpleNamespace(abspath=self._abspath)

    def _abspath(self, p):
        self.abspath_calls.append(p)
        if self._raise:
            raise RuntimeError("boom")
        return os.path.abspath(p)


class _Thread:
    instances = []
    start_error = None
    join_error = None
    run_target = True

    def __init__(self, target=None, daemon=None):
        self.target, self.daemon = target, daemon
        self.started = False
        self.joined = []
        _Thread.instances.append(self)

    def start(self):
        if _Thread.start_error:
            raise _Thread.start_error
        self.started = True
        if _Thread.run_target:
            self.target()

    def join(self, t=None):
        self.joined.append(t)
        if _Thread.join_error:
            raise _Thread.join_error


class _Fmt:
    def __init__(self, result=None, exc=None, issues=None, lint_exc=None):
        self.result, self.exc, self.issues, self.lint_exc = result, exc, issues, lint_exc
        self.fmt_calls, self.lint_calls = [], []

    def format_file(self, p):
        self.fmt_calls.append(p)
        if self.exc:
            raise self.exc
        return self.result

    def lint_file(self, p):
        self.lint_calls.append(p)
        if self.lint_exc:
            raise self.lint_exc
        return self.issues


@pytest.fixture(autouse=True)
def _reset_threads():
    _Thread.instances = []
    _Thread.start_error = None
    _Thread.join_error = None
    _Thread.run_target = True
    yield


def _ns(tmp_path, env=None, skip=False, skip_raises=None, fmt=None, no_fmt=False, **kw):
    skip_calls = []

    def _skip(p):
        skip_calls.append(p)
        if skip_raises:
            raise skip_raises
        return skip

    os_proxy = kw.pop("os_proxy", None) or _OS(env)
    ns = types.SimpleNamespace(
        WORKDIR=str(tmp_path),
        _fmt_should_skip=_skip,
        _gama_fmt=lambda: None if no_fmt else fmt,
        os=os_proxy,
        threading=types.SimpleNamespace(Thread=_Thread),
    )
    ns.skip_calls = skip_calls
    return ns


def _inside(tmp_path, name="a.py"):
    p = tmp_path / name
    p.write_text("x=1\n")
    return str(p)


OK = dict(ok=True, formatter="black", changed=True, ms=12)


def test_outside_workdir_skipped_scope(tmp_path):
    ns = _ns(tmp_path, fmt=_Fmt(OK))
    r = faw.fmt_after_write(ns, "/elsewhere/x.py")
    assert r == dict(formatter="skipped", changed=False, ms=0, ok=True,
                     reason="FORMAT_SCOPE_V2 (vanjski repo)")
    assert ns.skip_calls == []
    assert _Thread.instances == []


def test_workdir_prefix_sibling_is_outside(tmp_path):
    sib = str(tmp_path) + "_other/x.py"
    r = faw.fmt_after_write(_ns(tmp_path, fmt=_Fmt(OK)), sib)
    assert r["reason"].startswith("FORMAT_SCOPE_V2")


def test_workdir_itself_is_outside(tmp_path):
    r = faw.fmt_after_write(_ns(tmp_path, fmt=_Fmt(OK)), str(tmp_path))
    assert r["reason"].startswith("FORMAT_SCOPE_V2")


@pytest.mark.parametrize("val", ["1", "true", "ON", " Yes "])
def test_ext_enabled_allows_outside(tmp_path, val):
    fmt = _Fmt(OK)
    ns = _ns(tmp_path, env=dict(GAMA_FORMAT_EXT=val), fmt=fmt)
    r = faw.fmt_after_write(ns, "/elsewhere/x.py")
    assert r["formatter"] == "black"
    assert fmt.fmt_calls == ["/elsewhere/x.py"]
    assert ns.os.abspath_calls == []


def test_ext_other_value_not_enabled(tmp_path):
    r = faw.fmt_after_write(_ns(tmp_path, env=dict(GAMA_FORMAT_EXT="0"), fmt=_Fmt(OK)), "/x/y.py")
    assert r["formatter"] == "skipped"


def test_scope_check_exception_swallowed(tmp_path):
    fmt = _Fmt(OK)
    ns = _ns(tmp_path, fmt=fmt, os_proxy=_OS(abspath_raises=True))
    r = faw.fmt_after_write(ns, "/x/y.py")
    assert r["formatter"] == "black"  # fell through to formatting


def test_path_none_stringified(tmp_path):
    fmt = _Fmt(OK)
    ns = _ns(tmp_path, env=dict(GAMA_FORMAT_EXT="1"), fmt=fmt)
    faw.fmt_after_write(ns, None)
    assert fmt.fmt_calls == ["None"]


def test_should_skip_true(tmp_path):
    p = _inside(tmp_path)
    fmt = _Fmt(OK)
    ns = _ns(tmp_path, skip=True, fmt=fmt)
    r = faw.fmt_after_write(ns, p)
    assert r == dict(formatter="skipped", changed=False, ms=0, ok=True,
                     reason="FMT_SKIP_BIG_REPO_V1")
    assert ns.skip_calls == [p]
    assert fmt.fmt_calls == [] and _Thread.instances == []


def test_should_skip_false_formats(tmp_path):
    p = _inside(tmp_path)
    fmt = _Fmt(OK)
    ns = _ns(tmp_path, skip=False, fmt=fmt)
    r = faw.fmt_after_write(ns, p)
    assert ns.skip_calls == [p]
    assert fmt.fmt_calls == [p]
    assert r == dict(formatter="black", changed=True, ms=12, ok=True)


def test_should_skip_raises_propagates(tmp_path):
    ns = _ns(tmp_path, skip_raises=ValueError("bad"), fmt=_Fmt(OK))
    with pytest.raises(ValueError):
        faw.fmt_after_write(ns, _inside(tmp_path))


def test_no_formatter_returns_none(tmp_path):
    ns = _ns(tmp_path, no_fmt=True)
    assert faw.fmt_after_write(ns, _inside(tmp_path)) is None
    assert _Thread.instances == []


def test_missing_file_still_passed_to_formatter(tmp_path):
    p = str(tmp_path / "missing.py")
    fmt = _Fmt(dict(ok=False, formatter="black", error="no such file"))
    r = faw.fmt_after_write(_ns(tmp_path, fmt=fmt), p)
    assert fmt.fmt_calls == [p]
    assert r == dict(formatter="black", changed=False, ms=0, ok=False, error="no such file")


def test_extension_filtering_delegated_to_skip(tmp_path):
    seen = []
    ns = _ns(tmp_path, fmt=_Fmt(OK))
    ns._fmt_should_skip = lambda p: (seen.append(p), p.endswith(".bin"))[1]
    p1, p2 = _inside(tmp_path, "a.py"), _inside(tmp_path, "b.bin")
    assert faw.fmt_after_write(ns, p1)["ok"] is True
    assert faw.fmt_after_write(ns, p2)["reason"] == "FMT_SKIP_BIG_REPO_V1"
    assert seen == [p1, p2]


def test_thread_daemon_start_join(tmp_path):
    ns = _ns(tmp_path, fmt=_Fmt(OK))
    faw.fmt_after_write(ns, _inside(tmp_path))
    assert len(_Thread.instances) == 1
    t = _Thread.instances[0]
    assert t.daemon is True and t.started and t.joined == [10]


def test_path_object_stringified(tmp_path):
    fmt = _Fmt(OK)
    p = tmp_path / "a.py"
    p.write_text("")
    faw.fmt_after_write(_ns(tmp_path, fmt=fmt), p)
    assert fmt.fmt_calls == [str(p)]


def test_formatter_failure_with_error(tmp_path):
    fmt = _Fmt(dict(ok=False, formatter="ruff", error="E" * 500))
    r = faw.fmt_after_write(_ns(tmp_path, fmt=fmt), _inside(tmp_path))
    assert r["ok"] is False and r["formatter"] == "ruff"
    assert r["error"] == "E" * 200


def test_formatter_failure_uses_reason_then_empty(tmp_path):
    p = _inside(tmp_path)
    r = faw.fmt_after_write(_ns(tmp_path, fmt=_Fmt(dict(ok=False, reason="why"))), p)
    assert r == dict(formatter="none", changed=False, ms=0, ok=False, error="why")
    r = faw.fmt_after_write(_ns(tmp_path, fmt=_Fmt({})), p)
    assert r["error"] == "" and r["ok"] is False


def test_result_coercions(tmp_path):
    fmt = _Fmt(dict(ok=1, formatter="", changed="yes", ms=None))
    r = faw.fmt_after_write(_ns(tmp_path, fmt=fmt), _inside(tmp_path))
    assert r == dict(formatter="none", changed=True, ms=0, ok=True)
    assert "error" not in r


def test_formatter_exception_captured(tmp_path):
    fmt = _Fmt(exc=RuntimeError("x" * 300))
    r = faw.fmt_after_write(_ns(tmp_path, fmt=fmt), _inside(tmp_path))
    assert r["ok"] is False and r["formatter"] == "none"
    assert r["error"] == ("RuntimeError: " + "x" * 300)[:120][:200] or r["error"].startswith("RuntimeError: ")
    assert len(r["error"]) == len("RuntimeError: ") + 120


def test_non_dict_result_is_timeout(tmp_path):
    r = faw.fmt_after_write(_ns(tmp_path, fmt=_Fmt("nope")), _inside(tmp_path))
    assert r == dict(formatter="none", changed=False, ms=10000, ok=False, error="timeout")


def test_thread_never_finishes_is_timeout(tmp_path):
    _Thread.run_target = False
    fmt = _Fmt(OK)
    r = faw.fmt_after_write(_ns(tmp_path, fmt=fmt), _inside(tmp_path))
    assert r["error"] == "timeout" and r["ms"] == 10000
    assert fmt.fmt_calls == []


def test_thread_start_error_swallowed_as_timeout(tmp_path):
    _Thread.start_error = RuntimeError("cannot start")
    r = faw.fmt_after_write(_ns(tmp_path, fmt=_Fmt(OK)), _inside(tmp_path))
    assert r["error"] == "timeout" and r["ok"] is False


def test_join_error_swallowed_result_kept(tmp_path):
    _Thread.join_error = RuntimeError("join")
    r = faw.fmt_after_write(_ns(tmp_path, fmt=_Fmt(OK)), _inside(tmp_path))
    assert r["ok"] is True and r["formatter"] == "black"


def test_lint_disabled_by_default(tmp_path):
    fmt = _Fmt(OK, issues=["i"])
    r = faw.fmt_after_write(_ns(tmp_path, fmt=fmt), _inside(tmp_path))
    assert "lint" not in r and fmt.lint_calls == []


@pytest.mark.parametrize("val", ["1", "true", "ON", "yes"])
def test_lint_enabled(tmp_path, val):
    p = _inside(tmp_path)
    fmt = _Fmt(OK, issues=[str(i) for i in range(15)])
    r = faw.fmt_after_write(_ns(tmp_path, env=dict(GAMA_FMT_LINT=val), fmt=fmt), p)
    assert fmt.lint_calls == [p]
    assert r["lint"] == dict(count=15, issues=[str(i) for i in range(10)])
    assert len(_Thread.instances) == 2
    assert all(t.daemon and t.started and t.joined == [10] for t in _Thread.instances)


def test_lint_none_issues(tmp_path):
    fmt = _Fmt(OK, issues=None)
    r = faw.fmt_after_write(_ns(tmp_path, env=dict(GAMA_FMT_LINT="1"), fmt=fmt), _inside(tmp_path))
    assert r["lint"] == dict(count=0, issues=[])


def test_lint_exception_swallowed(tmp_path):
    # _lint has no try/except; the synchronous fake thread raises inside start() -> swallowed
    fmt = _Fmt(OK, lint_exc=RuntimeError("l"))
    r = faw.fmt_after_write(_ns(tmp_path, env=dict(GAMA_FMT_LINT="1"), fmt=fmt), _inside(tmp_path))
    assert r["ok"] is True and "lint" not in r


def test_lint_runs_after_failed_format(tmp_path):
    fmt = _Fmt(dict(ok=False, error="e"), issues=["a"])
    r = faw.fmt_after_write(_ns(tmp_path, env=dict(GAMA_FMT_LINT="1"), fmt=fmt), _inside(tmp_path))
    assert r["ok"] is False and r["lint"]["count"] == 1


def test_lint_not_run_on_timeout(tmp_path):
    _Thread.run_target = False
    fmt = _Fmt(OK, issues=["a"])
    r = faw.fmt_after_write(_ns(tmp_path, env=dict(GAMA_FMT_LINT="1"), fmt=fmt), _inside(tmp_path))
    assert r["error"] == "timeout" and "lint" not in r and fmt.lint_calls == []


def test_wrapper_delegates_to_core(monkeypatch):
    calls = []

    def fake(h, p):
        calls.append((h, p))
        return dict(sentinel=1)

    monkeypatch.setattr(g, "_fmt_after_write_core", fake)
    assert g._fmt_after_write("/p.py") == dict(sentinel=1)
    assert calls == [(sys.modules[g.__name__], "/p.py")]


def test_wrapper_uses_live_harness_context(monkeypatch, tmp_path):
    fmt = _Fmt(OK)
    monkeypatch.setattr(g, "_gama_fmt", lambda: fmt)
    monkeypatch.setattr(g, "_fmt_should_skip", lambda p: False)
    monkeypatch.setattr(g, "WORKDIR", str(tmp_path))
    monkeypatch.setattr(g, "threading", types.SimpleNamespace(Thread=_Thread))
    monkeypatch.delenv("GAMA_FORMAT_EXT", raising=False)
    monkeypatch.delenv("GAMA_FMT_LINT", raising=False)
    p = _inside(tmp_path)
    assert g._fmt_after_write(p) == dict(formatter="black", changed=True, ms=12, ok=True)
    assert fmt.fmt_calls == [p]
    out = g._fmt_after_write("/outside/z.py")
    assert out["reason"].startswith("FORMAT_SCOPE_V2")
