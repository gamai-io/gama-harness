"""Batch 132 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import os
import re
import threading
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_nearest_git_root": ("gama_core.tools.nearest_git_root", [("p", NODEF)]),
    "_info_question": ("gama_core.text.info_question", [("text", NODEF)]),
    "_freeze_set": ("gama_core.security.freeze_set", [("sid", NODEF), ("paths", NODEF)]),
    "_tool_cache_key": ("gama_core.tools.tool_cache_key", [("name", NODEF), ("args", NODEF)]),
    "_toolset_union": ("gama_core.tools.toolset_union", [("tools", NODEF), ("tset", NODEF), ("catalog", None)]),
    "_sc_math_ok": ("gama_core.sessions.sc_math_ok", [("raw", NODEF)]),
    "_sc_node_pick": ("gama_core.sessions.sc_node_pick", [("t", NODEF)]),
    "_select_tools_for_prompt": ("gama_core.agent.select_tools_for_prompt", [("text", NODEF), ("tools", NODEF)]),
    "_owner_mark": ("gama_core.security.owner_mark", [("sid", None), ("loopback", False)]),
    "_fix_mojibake": ("gama_core.text.fix_mojibake", [("s", NODEF)]),
    "_udiff_filter": ("gama_core.text.udiff_filter", [("patch", NODEF), ("idxs", NODEF)]),
    "_pollinations_image": ("gama_core.media.pollinations_image", [("prompt", NODEF), ("w", 768), ("h", 768)]),
    "_cc_git_head_text": ("gama_core.tools.cc_git_head_text", [("path", NODEF)]),
    "_iter_local_claim_paths": ("gama_core.validation.iter_local_claim_paths", [("text", NODEF), ("rx", NODEF)]),
    "_sandbox_required_block": ("gama_core.security.sandbox_required_block",
                                [("cmd", ""), ("cwd", ""), ("reason", "")]),
}
NAMES = sorted(SPEC)


def _fn(name):
    mod = import_module(SPEC[name][0])
    return getattr(mod, name)


def _wrapper(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def _H(**kw):
    return types.SimpleNamespace(**kw)


def _raiser(*a, **k):
    raise RuntimeError("boom")


# ---------------------------------------------------------------- wrappers

@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_module_and_defaults(name):
    node = _wrapper(name)
    assert node is not None, name
    a = node.args
    params = [x.arg for x in a.args]
    defaults = [None] * (len(params) - len(a.defaults)) + list(a.defaults)
    got = [(p, (ast.literal_eval(d) if d is not None else NODEF)) for p, d in zip(params, defaults)]
    assert got == SPEC[name][1]
    body = [n for n in node.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    assert len(body) == 1 and isinstance(body[0], ast.Return)
    call = body[0].value
    assert isinstance(call, ast.Call)
    assert isinstance(call.func, ast.Name) and call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_core_imported_from_package(name):
    mod = SPEC[name][0]
    found = False
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.ImportFrom) and node.module == mod:
            for al in node.names:
                if al.name == name and al.asname == name + "_core":
                    found = True
    assert found, name


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    ps = list(inspect.signature(_fn(name)).parameters.values())
    assert ps[0].name == "harness"
    assert [(p.name, p.default) for p in ps[1:]] == SPEC[name][1]


# ------------------------------------------------------- nearest_git_root

def test_nearest_git_root_found(tmp_path):
    (tmp_path / ".git").mkdir()
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    f = sub / "x.py"
    f.write_text("1")
    fn = _fn("_nearest_git_root")
    h = _H(os=os)
    assert fn(h, str(f)) == str(tmp_path)
    assert fn(h, str(sub)) == str(tmp_path)
    assert fn(h, str(tmp_path)) == str(tmp_path)


def test_nearest_git_root_none_and_errors(tmp_path):
    fn = _fn("_nearest_git_root")
    d = tmp_path
    for i in range(14):
        d = d / ("d%d" % i)
    d.mkdir(parents=True)
    (tmp_path / ".git").mkdir()
    assert fn(_H(os=os), str(d)) == ""  # deeper than 12 levels
    assert fn(_H(os=_H(path=None)), "x") == ""
    with pytest.raises(AttributeError):
        fn(_H(), "x")


# ----------------------------------------------------------- info_question

@pytest.mark.parametrize("text,exp", [
    ("Koliko ima fajlova u folderu?", True),
    ("gdje je config", True),
    ("objasni mi ovo", True),
    ("ima li tu nesto", True),
    ("napravi fajl, koliko ih ima", False),
    ("git push pa reci sta je", False),
    ("abc", False),
    ("x" * 261, False),
    ("nista relevantno ovdje", True),  # ovdje contains gdje,
    ("", False),
    (None, False),
])
def test_info_question(text, exp):
    assert _fn("_info_question")(_H(_re=re), text) is exp


def test_info_question_boundaries_and_errors():
    fn = _fn("_info_question")
    h = _H(_re=re)
    assert fn(h, "sta?") is True
    assert fn(h, "sta " + "a" * 256) is True   # 260 chars
    assert fn(h, "sta " + "a" * 257) is False  # 261 chars
    assert fn(_H(_re=_H(search=_raiser)), "koliko ih ima") is False
    with pytest.raises(AttributeError):
        fn(_H(), "koliko")


# -------------------------------------------------------------- freeze_set

def _freeze_h():
    return _H(_FROZEN={}, _FROZEN_LOCK=threading.Lock(), _fh=lambda p: "H:" + os.path.basename(p), os=os)


def test_freeze_set_marks_existing_files(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("x")
    h = _freeze_h()
    _fn("_freeze_set")(h, "s1", [str(f), str(tmp_path / "missing"), 5, None])
    assert h._FROZEN == {"s1": {os.path.abspath(str(f)): "H:a.txt"}}


def test_freeze_set_no_sid_and_empty_paths(tmp_path):
    h = _freeze_h()
    fn = _fn("_freeze_set")
    fn(h, "", [str(tmp_path)])
    fn(h, None, ["x"])
    assert h._FROZEN == {}
    fn(h, "s", None)
    assert h._FROZEN == {"s": {}}


def test_freeze_set_evicts_oldest_over_300():
    h = _freeze_h()
    fn = _fn("_freeze_set")
    for i in range(305):
        fn(h, "s%d" % i, [])
    assert len(h._FROZEN) == 300
    assert "s0" not in h._FROZEN and "s304" in h._FROZEN


def test_freeze_set_fh_error_swallowed_and_bad_harness(tmp_path):
    f = tmp_path / "a"
    f.write_text("1")
    h = _freeze_h()
    h._fh = _raiser
    _fn("_freeze_set")(h, "s", [str(f)])
    with pytest.raises(AttributeError):
        _fn("_freeze_set")(_H(), "s", [])


# --------------------------------------------------------- tool_cache_key

def test_tool_cache_key_format_and_determinism():
    import hashlib
    import json
    h = _H(_cur_sid_now=lambda: "S", _profile=lambda: "P", json=json)
    fn = _fn("_tool_cache_key")
    k1 = fn(h, "t", {"b": 1, "a": 2})
    assert k1 == fn(h, "t", {"a": 2, "b": 1})
    md5 = hashlib.md5(json.dumps({"a": 2, "b": 1}, sort_keys=True).encode()).hexdigest()
    assert k1 == "t|%s|sid:S|p:P" % md5
    assert fn(h, "t", None) == fn(h, "t", {})


def test_tool_cache_key_sid_profile_errors_and_unserializable():
    import json
    fn = _fn("_tool_cache_key")
    h = _H(_cur_sid_now=_raiser, _profile=_raiser, json=json)
    assert fn(h, "n", {}).endswith("|sid:|p:")
    h2 = _H(_cur_sid_now=lambda: None, _profile=lambda: None, json=json)
    assert fn(h2, "n", {"o": object()}).startswith("n|")
    bad = _H(_cur_sid_now=lambda: "", _profile=lambda: "", json=_H(dumps=_raiser))
    assert fn(bad, "n", {}) is None
    with pytest.raises(AttributeError):
        fn(_H(), "n", {})


# ------------------------------------------------------------ toolset_union

def _tl(n):
    return {"function": {"name": n}}


def test_toolset_union_adds_missing_from_catalog():
    h = _H(_tool_canon=lambda n: (n or "").lower(), all_tools=lambda: [_tl("A"), _tl("B"), _tl("C")])
    fn = _fn("_toolset_union")
    out = fn(h, [_tl("a")], {"a", "b"})
    assert [t["function"]["name"] for t in out] == ["a", "B"]
    cat = [_tl("C")]
    assert fn(h, [], {"c", "b"}, catalog=cat) == cat


def test_toolset_union_empty_tset_and_errors():
    calls = []

    def boom():
        calls.append(1)
        raise RuntimeError("x")
    h = _H(_tool_canon=lambda n: n, all_tools=boom)
    fn = _fn("_toolset_union")
    src = [_tl("x")]
    res = fn(h, src, None)
    assert res == src and res is not src
    assert fn(h, None, set()) == []
    assert calls == []
    assert fn(h, [_tl("x")], {"y"}) == [_tl("x")]
    with pytest.raises(AttributeError):
        fn(_H(), [], {"a"})


def test_toolset_union_tolerates_missing_function_key():
    h = _H(_tool_canon=lambda n: n, all_tools=lambda: [{}, _tl("z")])
    out = _fn("_toolset_union")(h, [{}], {"z"})
    assert out[-1] == _tl("z") and len(out) == 2


# ---------------------------------------------------------------- sc_math_ok

@pytest.mark.parametrize("raw,exp", [
    ("2+2", True),
    ("koliko je 12*7?", True),
    ("What is 3 x 4", True),
    ("10 / 4", True),
    ("calculate 1,5 + 2.5", True),
    ("rezultat: 5-3", True),
    ("8÷2", True),
    ("5", False),
    ("hello", False),
    ("2+", False),
    ("", False),
    (None, False),
    ("1+" * 40, False),
])
def test_sc_math_ok(raw, exp):
    h = _H(_is_code_task=lambda r: False, _re=re)
    assert _fn("_sc_math_ok")(h, raw) is exp


def test_sc_math_ok_code_task_and_errors():
    fn = _fn("_sc_math_ok")
    assert fn(_H(_is_code_task=lambda r: True, _re=re), "2+2") is False
    assert fn(_H(_is_code_task=_raiser, _re=re), "2+2") is False
    with pytest.raises(AttributeError):
        fn(_H(), "2+2")


# --------------------------------------------------------------- sc_node_pick

@pytest.mark.parametrize("t,exp", [
    ("pokreni na nodev2", "nodev2"),
    ("VAST", None),
    ("vast instance", "vast"),
    ("na dispc", "workstation"),
    ("dispcer", "workstation"),
    ("dipscer", "workstation"),
    ("kuci", "kuca"),
    ("telefon", "tablet"),
    ("moto g", "moto"),
    ("na labu", "nodev2"),
    ("lab", "nodev2"),
    ("elaborate", None),
    ("", None),
    (None, None),
])
def test_sc_node_pick(t, exp):
    assert _fn("_sc_node_pick")(_H(_re=re), t) == exp


def test_sc_node_pick_priority_and_regex_error():
    fn = _fn("_sc_node_pick")
    assert fn(_H(_re=re), "nodev2 vast") == "nodev2"
    bad = _H(_re=_H(search=_raiser))
    assert fn(bad, "lab") is None
    assert fn(bad, "server") == "server"
    with pytest.raises(AttributeError):
        fn(_H(), "nothing")


# ------------------------------------------------------- select_tools_for_prompt

def _sel_h(enabled, sel, logs):
    return _H(_deferred_enabled=lambda: enabled, _deferred_k=lambda: 7,
              _deferred_tools_for=lambda t, ts: sel, log=lambda *a: logs.append(a))


def test_select_tools_off_returns_copy_all():
    logs = []
    fn = _fn("_select_tools_for_prompt")
    tools = [_tl("a"), _tl("b")]
    out = fn(_sel_h(False, [_tl("a")], logs), "t", tools)
    assert out == tools and out is not tools and logs == []
    assert fn(_sel_h(False, [], logs), "t", None) == []


def test_select_tools_on_selected_and_logged():
    logs = []
    sel = [_tl("a"), _tl("tool_search")]
    out = _fn("_select_tools_for_prompt")(_sel_h(True, sel, logs), "t", [_tl("a"), _tl("b"), _tl("c")])
    assert out is sel
    assert len(logs) == 1 and "DEFERRED_TOOLS_V1" in logs[0][0] and "tool_search=True" in logs[0][0]
    assert "k=7" in logs[0][0] and "(od 3)" in logs[0][0]


def test_select_tools_on_empty_selection_fail_open_and_log_error():
    tools = [_tl("a")]
    fn = _fn("_select_tools_for_prompt")
    assert fn(_sel_h(True, [], []), "t", tools) == tools
    h = _sel_h(True, [_tl("a")], [])
    h.log = _raiser
    assert fn(h, "t", tools) == [_tl("a")]
    with pytest.raises(AttributeError):
        fn(_H(), "t", [])


# ---------------------------------------------------------------- owner_mark

class _Time:
    def __init__(self, v=100.0):
        self.v = v

    def time(self):
        self.v += 1
        return self.v


def _owner_h(ok=True):
    return _H(_OWNER_LAST={}, _OWNER_SIDS=set(), _owner_token_ok=lambda: ok, time=_Time())


def test_owner_mark_sets_state():
    h = _owner_h()
    _fn("_owner_mark")(h, sid="s1", loopback=1)
    assert h._OWNER_LAST["loopback"] is True and h._OWNER_LAST["ts"] > 100
    assert h._OWNER_SIDS == {"s1"}
    assert "s1" in h._OWNER_LAST["by_sid"]


def test_owner_mark_no_token_or_no_sid():
    h = _owner_h(ok=False)
    _fn("_owner_mark")(h, "s")
    assert h._OWNER_LAST == {} and h._OWNER_SIDS == set()
    h = _owner_h()
    _fn("_owner_mark")(h)
    assert h._OWNER_LAST["loopback"] is False and h._OWNER_SIDS == set()
    assert "by_sid" not in h._OWNER_LAST


def test_owner_mark_caps_and_errors():
    h = _owner_h()
    h._OWNER_SIDS.update(str(i) for i in range(501))
    _fn("_owner_mark")(h, "new")
    assert h._OWNER_SIDS == {"new"}
    h = _owner_h()
    h._OWNER_LAST["by_sid"] = {str(i): float(i) for i in range(500)}
    _fn("_owner_mark")(h, "n")
    d = h._OWNER_LAST["by_sid"]
    assert len(d) == 500 and "0" not in d and "n" in d
    h = _owner_h()
    h._owner_token_ok = _raiser
    _fn("_owner_mark")(h, "s")
    with pytest.raises(AttributeError):
        _fn("_owner_mark")(_H(), "s")


# -------------------------------------------------------------- fix_mojibake

def test_fix_mojibake_fixes_and_passthrough():
    fn = _fn("_fix_mojibake")
    good = "izvršava"
    bad = good.encode("utf-8").decode("latin-1")
    assert fn(_H(_looks_mojibake=lambda s: s != good), bad) == good
    assert fn(_H(_looks_mojibake=lambda s: False), bad) == bad


def test_fix_mojibake_unfixable_and_worsened():
    fn = _fn("_fix_mojibake")
    h = _H(_looks_mojibake=lambda s: True)
    assert fn(h, "šđ") == "šđ"   # not latin-1 encodable
    assert fn(h, "\xff\xfe") == "\xff\xfe"           # invalid utf-8
    assert fn(h, "plain ascii") == "plain ascii"     # fixed == s
    assert fn(h, "") == ""
    with pytest.raises(AttributeError):
        fn(_H(), "x")


# ---------------------------------------------------------------- udiff_filter

PATCH = "--- a\n+++ a\n@@ -1 +1 @@\n-a\n+b\n@@ -5 +5 @@\n-c\n+d\n@@ -9 +9 @@\n-e\n+f\n"


def test_udiff_filter_select_hunks():
    fn = _fn("_udiff_filter")
    h = _H(_re=re)
    head = "--- a\n+++ a\n"
    assert fn(h, PATCH, [2]) == head + "@@ -5 +5 @@\n-c\n+d\n"
    assert fn(h, PATCH, [3, 1]) == head + "@@ -9 +9 @@\n-e\n+f\n" + "@@ -1 +1 @@\n-a\n+b\n"
    assert fn(h, PATCH, [1, 2, 3]) == PATCH


@pytest.mark.parametrize("patch,idxs", [
    (PATCH, []), (PATCH, None), (PATCH, [0]), (PATCH, [4]), (PATCH, [-1]),
    ("no hunks here", [1]), ("", [1]), (None, [1]),
])
def test_udiff_filter_none_cases(patch, idxs):
    assert _fn("_udiff_filter")(_H(_re=re), patch, idxs) is None


def test_udiff_filter_errors():
    assert _fn("_udiff_filter")(_H(_re=re), PATCH, ["x"]) is None
    with pytest.raises(AttributeError):
        _fn("_udiff_filter")(_H(), PATCH, [1])


# ------------------------------------------------ pollinations_image (fake net)

class _Resp:
    def __init__(self, data):
        self.data = data

    def read(self):
        return self.data


def _poll_h(tmp_path):
    return _H(DATA_DIR=str(tmp_path), os=os, time=_H(time=lambda: 1234567))


def test_pollinations_success_with_fake_urlopen(tmp_path, monkeypatch):
    import urllib.request as ur
    seen = {}

    def fake(url, timeout=None):
        seen["url"], seen["timeout"] = url, timeout
        return _Resp(b"x" * 6000)
    monkeypatch.setattr(ur, "urlopen", fake)
    r = _fn("_pollinations_image")(_poll_h(tmp_path), "a cat", 100, 200)
    assert r["ok"] is True and r["via"] == "pollinations" and r["bytes"] == 6000
    assert r["path"] == r["file"] == os.path.join(str(tmp_path), "out", "img_1234567.jpg")
    assert os.path.getsize(r["path"]) == 6000
    assert "width=100&height=200" in seen["url"] and "a%20cat" in seen["url"]
    assert seen["timeout"] == 12


def test_pollinations_small_or_failing_returns_empty(tmp_path, monkeypatch):
    import urllib.request as ur
    fn = _fn("_pollinations_image")
    monkeypatch.setattr(ur, "urlopen", lambda *a, **k: _Resp(b"x" * 5000))
    assert fn(_poll_h(tmp_path), "p") == {}
    monkeypatch.setattr(ur, "urlopen", lambda *a, **k: _Resp(b""))
    assert fn(_poll_h(tmp_path), "p") == {}
    monkeypatch.setattr(ur, "urlopen", _raiser)
    assert fn(_poll_h(tmp_path), "p") == {}
    assert not (tmp_path / "out").exists()
    monkeypatch.setattr(ur, "urlopen", lambda *a, **k: _Resp(b"x" * 6000))
    assert fn(_poll_h(tmp_path), "p", w="bad") == {}
    with pytest.raises(AttributeError):
        fn(_H(), "p")


# ------------------------------------------------------------ cc_git_head_text

class _Sub:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))
        return self.responses.pop(0)


def _cp(rc, out):
    return types.SimpleNamespace(returncode=rc, stdout=out)


def test_cc_git_head_text_success_fake_subprocess():
    sub = _Sub([_cp(0, "/repo\n"), _cp(0, "HEAD content")])
    h = _H(os=os, subprocess=sub)
    assert _fn("_cc_git_head_text")(h, "/repo/pkg/a.py") == "HEAD content"
    assert sub.calls[0][0] == ["git", "-C", "/repo/pkg", "rev-parse", "--show-toplevel"]
    assert sub.calls[1][0] == ["git", "-C", "/repo", "show", "HEAD:pkg/a.py"]
    assert sub.calls[0][1]["timeout"] == 5 and sub.calls[1][1]["timeout"] == 8


def test_cc_git_head_text_negative_cases():
    fn = _fn("_cc_git_head_text")
    assert fn(_H(os=os, subprocess=_Sub([_cp(128, "")])), "/x/y") is None
    assert fn(_H(os=os, subprocess=_Sub([_cp(0, "  \n")])), "/x/y") is None
    assert fn(_H(os=os, subprocess=_Sub([_cp(0, "/r"), _cp(1, "")])), "/r/y") is None
    assert fn(_H(os=os, subprocess=_Sub([])), "/r/y") is None
    sub = _Sub([_cp(0, "/r")])
    fn(_H(os=os, subprocess=sub), "y.py")
    assert sub.calls[0][0][2] == "."
    with pytest.raises(AttributeError):
        fn(_H(os=os), "p")


def test_cc_git_head_text_real_git_temp_repo(tmp_path):
    import shutil
    import subprocess
    if not shutil.which("git"):
        pytest.skip("git missing")
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
               GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_GLOBAL="/dev/null")
    kw = dict(cwd=tmp_path, env=env, capture_output=True)
    if subprocess.run(["git", "init", "-q"], **kw).returncode != 0:
        pytest.skip("git init failed")
    f = tmp_path / "f.txt"
    f.write_text("v1")
    subprocess.run(["git", "add", "f.txt"], **kw)
    if subprocess.run(["git", "commit", "-qm", "c"], **kw).returncode != 0:
        pytest.skip("git commit failed")
    f.write_text("v2")
    h = _H(os=os, subprocess=subprocess)
    assert _fn("_cc_git_head_text")(h, str(f)) == "v1"
    assert _fn("_cc_git_head_text")(h, str(tmp_path / "new.txt")) is None


# ------------------------------------------------------ iter_local_claim_paths

RX = re.compile(r"(/[\w./-]+\.\w+)")


def test_iter_local_claim_paths_filters_fragments():
    fn = _fn("_iter_local_claim_paths")
    h = _H()
    txt = "see /etc/a.conf and cs.umd.edu/~abadi/papers/x.pdf and tools/b.py ok"
    assert inspect.isgenerator(fn(h, txt, RX))
    assert list(fn(h, txt, RX)) == ["/etc/a.conf"]
    assert list(fn(h, "/a/b.py", RX)) == ["/a/b.py"]
    assert list(fn(h, "(/a/b.py) `/c/d.txt`", RX)) == ["/a/b.py", "/c/d.txt"]
    assert list(fn(h, "x/a/b.py", RX)) == []


def test_iter_local_claim_paths_group_zero_empty_and_errors():
    fn = _fn("_iter_local_claim_paths")
    assert list(fn(None, "a /x/y.z", re.compile(r"/[\w/]+\.\w+"))) == ["/x/y.z"]
    assert list(fn(None, "", RX)) == []
    assert list(fn(None, None, RX)) == []
    assert list(fn(None, "x", _H(finditer=_raiser))) == []


# ---------------------------------------------------- sandbox_required_block

def test_sandbox_required_block_result_and_log():
    logs = []
    h = _H(log=lambda *a: logs.append(a))
    r = _fn("_sandbox_required_block")(h, cmd="rm -rf x" + "y" * 300, cwd="/tmp", reason="why")
    assert r["ok"] is False and r["blocked"] == "sandbox_required"
    assert r["node"] == "local" and r["sandboxed"] is False and r["cwd"] == "/tmp"
    assert len(r["command"]) == 200
    assert "GAMA_REQUIRE_SANDBOX=1" in r["err"] and "(why)" in r["err"]
    assert logs[0][1] == "warn" and "SANDBOX_REQUIRED_V1" in logs[0][0]


def test_sandbox_required_block_defaults_and_log_error():
    fn = _fn("_sandbox_required_block")
    r = fn(_H(log=_raiser))
    assert r["cwd"] == "" and r["command"] == ""
    assert "no OS sandbox wrapper" in r["err"]
    r = fn(_H(log=_raiser), cmd=None, cwd=None, reason=None)
    assert r["cwd"] == "" and r["command"] == ""
    with pytest.raises(AttributeError):
        fn(_H())
