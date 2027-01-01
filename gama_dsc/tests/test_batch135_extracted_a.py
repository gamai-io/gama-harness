"""Batch 135 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
"""
import ast
import inspect
import json
import os
import re
import threading
import time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_TREE = ast.parse((ROOT / "gama_harness.py").read_text(encoding="utf-8"))
NODEF = inspect.Parameter.empty

SPEC = {
    "_nocache_requested": ("gama_core.runtime.nocache_requested", [("body", NODEF), ("headers", None)]),
    "_label_for": ("gama_core.text.label_for", [("col", NODEF), ("text", NODEF)]),
    "_fmt_sr": ("gama_core.text.fmt_sr", [("d", NODEF)]),
    "_num_sr": ("gama_core.text.num_sr", [("x", NODEF)]),
    "_extract_file_code": ("gama_core.text.extract_file_code", [("txt", NODEF)]),
    "_litellm_master_key": ("gama_core.llm.litellm_master_key", []),
    "_ponuda_pronoun_ctx": ("gama_core.business.ponuda_pronoun_ctx", [("text", NODEF)]),
    "_ponuda_pdf_text": ("gama_core.business.ponuda_pdf_text", [("path", NODEF)]),
    "_stop_flag_set": ("gama_core.runtime.stop_flag_set", [("sid", NODEF)]),
    "_stop_paths": ("gama_core.runtime.stop_paths", [("sid", None), ("token", None)]),
    "_model_health_cache_set": ("gama_core.llm.model_health_cache_set",
                                [("mid", NODEF), ("status", NODEF), ("last_ms", None), ("err", "")]),
    "_todo_item_norm": ("gama_core.sessions.todo_item_norm", [("it", NODEF)]),
    "_hist_append_pair": ("gama_core.sessions.hist_append_pair",
                          [("sid", NODEF), ("hist", NODEF), ("utext", NODEF), ("say", NODEF), ("steps", None)]),
    "_sess_owners_save": ("gama_core.sessions.sess_owners_save", []),
    "_ans_ttl": ("gama_core.runtime.ans_ttl", [("t", NODEF)]),
}
NAMES = list(SPEC)


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def _wrapper(name):
    for node in HARNESS_TREE.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError("wrapper not found: " + name)


def _H(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- wrappers / signatures
@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_harness_module(name):
    fn = _wrapper(name)
    rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    assert len(rets) == 1
    call = rets[0].value
    assert isinstance(call, ast.Call)
    assert call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    assert [a.arg for a in fn.args.args] == [p for p, _ in SPEC[name][1]]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_preserves_defaults(name):
    fn = _wrapper(name)
    defaults = [ast.literal_eval(d) for d in fn.args.defaults]
    exp = [d for _, d in SPEC[name][1] if d is not NODEF]
    assert defaults == exp


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_imports_core_from_package(name):
    mod = SPEC[name][0]
    found = False
    for n in ast.walk(HARNESS_TREE):
        if isinstance(n, ast.ImportFrom) and n.module == mod:
            for a in n.names:
                if a.name == name and a.asname == name + "_core":
                    found = True
    assert found, mod


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    sig = inspect.signature(_core(name))
    params = list(sig.parameters.values())
    assert params[0].name == "harness"
    rest = params[1:]
    expected = SPEC[name][1]
    assert [p.name for p in rest] == [p for p, _ in expected]
    for p, (_, d) in zip(rest, expected):
        assert p.default == d or (p.default is d)


# ---------------------------------------------------------------- _nocache_requested
def test_nocache_body_flag():
    f = _core("_nocache_requested")
    assert f(_H(), {"nocache": True}) is True
    assert f(_H(), {"nocache": 0}) is False
    assert f(_H(), {}) is False
    assert f(_H(), "str") is False


@pytest.mark.parametrize("v,exp", [("1", True), ("TRUE", True), (" yes ", True), ("on", True),
                                   ("0", False), ("no", False), ("", False)])
def test_nocache_header_values(v, exp):
    f = _core("_nocache_requested")
    assert f(_H(), {}, {"X-Gama-Nocache": v}) is exp


def test_nocache_header_lowercase_key_and_bad_headers():
    f = _core("_nocache_requested")
    assert f(_H(), None, {"x-gama-nocache": "1"}) is True
    assert f(_H(), None, object()) is False  # no .get -> swallowed
    assert f(_H(), None, None) is False


# ---------------------------------------------------------------- _label_for
def test_label_for_kupac():
    f = _core("_label_for")
    assert f(_H(), "kupac", "pokazi po nazivu") == "naziv"
    assert f(_H(), "kupac", "firma i iznos") == "firma"
    assert f(_H(), "kupac", "nista") == "kupac"
    assert f(_H(), "kupac", None) == "kupac"


def test_label_for_neto_and_other():
    f = _core("_label_for")
    assert f(_H(), "neto", "ukupan promet") == "promet"
    assert f(_H(), "neto", "iznos") == "iznos"
    assert f(_H(), "neto", "") == "neto"
    assert f(_H(), "xyz", "promet") == "xyz"


# ---------------------------------------------------------------- _fmt_sr / _num_sr
@pytest.mark.parametrize("d,exp", [
    (0, "0,00"), (1234.5, "1.234,50"), ("1234567.891", "1.234.567,89"),
    (-1234.5, "-1.234,50"), (999, "999,00"), (1000, "1.000,00"), (-5, "-5,00"),
])
def test_fmt_sr(d, exp):
    assert _core("_fmt_sr")(_H(), d) == exp


def test_fmt_sr_invalid_returns_str():
    assert _core("_fmt_sr")(_H(), "abc") == "abc"
    assert _core("_fmt_sr")(_H(), None) == "None"


@pytest.mark.parametrize("x,exp", [
    ("31.000", "31000"), ("12.340,50", "12340.50"), ("12340.5", "12340.5"),
    ("0.17", "0.17"), ("1,5", "1.5"), (" 1 234 ", "1234"), ("1.234.567", "1234567"),
    (7, "7"),
])
def test_num_sr(x, exp):
    from decimal import Decimal
    assert _core("_num_sr")(_H(), x) == Decimal(exp)


def test_num_sr_invalid_raises():
    from decimal import InvalidOperation
    with pytest.raises(InvalidOperation):
        _core("_num_sr")(_H(), "abc")


# ---------------------------------------------------------------- _extract_file_code
def test_extract_fenced():
    f = _core("_extract_file_code")
    assert f(_H(_re=re), "x\n```python\nprint(1)\n```\ny") == "print(1)\n"


def test_extract_unclosed_fence():
    assert _core("_extract_file_code")(_H(_re=re), "```py\na=1\nb=2") == "a=1\nb=2\n"


def test_extract_from_first_code_token():
    assert _core("_extract_file_code")(_H(_re=re), "Evo:\nimport os\nx=1\n") == "import os\nx=1\n"


def test_extract_plain_and_empty():
    f = _core("_extract_file_code")
    assert f(_H(_re=re), "just text") == "just text\n"
    assert f(_H(_re=re), "   ") == ""
    assert f(_H(_re=re), None) == ""


def test_extract_crlf():
    assert _core("_extract_file_code")(_H(_re=re), "```python\r\na=1\r\n```") == "a=1\n"


def test_extract_bad_harness_attribute_error():
    with pytest.raises(AttributeError):
        _core("_extract_file_code")(_H(), "x")


# ---------------------------------------------------------------- _litellm_master_key
def test_litellm_key_env(tmp_path, monkeypatch):
    monkeypatch.setenv("LITELLM_MASTER_KEY", "  sk-env  ")
    assert _core("_litellm_master_key")(_H(WORKDIR=str(tmp_path), os=os)) == "sk-env"


def test_litellm_key_yaml(tmp_path, monkeypatch):
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    (tmp_path / "litellm_config.yaml").write_text('a: 1\n  master_key: "sk-yaml"\n', encoding="utf-8")
    assert _core("_litellm_master_key")(_H(WORKDIR=str(tmp_path), os=os)) == "sk-yaml"


def test_litellm_key_single_quote_and_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("LITELLM_MASTER_KEY", raising=False)
    f = _core("_litellm_master_key")
    assert f(_H(WORKDIR=str(tmp_path), os=os)) == ""
    (tmp_path / "litellm_config.yaml").write_text("master_key: 'abc'\n", encoding="utf-8")
    assert f(_H(WORKDIR=str(tmp_path), os=os)) == "abc"
    (tmp_path / "litellm_config.yaml").write_text("other: 1\n", encoding="utf-8")
    assert f(_H(WORKDIR=str(tmp_path), os=os)) == ""


def test_litellm_key_bad_harness():
    with pytest.raises(AttributeError):
        _core("_litellm_master_key")(_H())


# ---------------------------------------------------------------- _ponuda_pronoun_ctx
def _pron_h():
    return _H(_re=re, _folda=lambda s: s)


@pytest.mark.parametrize("t,exp", [
    ("napravi ponudu za njega", True),
    ("predracun za istog kupca", True),
    ("Ponudu za isti", True),
    ("napravi ponudu za Firma d.o.o.", False),
    ("napravi nesto za njega", False),  # no ponud/predracun
    ("", False), (None, False),
])
def test_pronoun_ctx(t, exp):
    assert _core("_ponuda_pronoun_ctx")(_pron_h(), t) is exp


def test_pronoun_ctx_bad_harness_and_folda_error():
    with pytest.raises(AttributeError):
        _core("_ponuda_pronoun_ctx")(_H(_re=re), "x")
    with pytest.raises(AttributeError):
        _core("_ponuda_pronoun_ctx")(_H(_folda=lambda s: s), "x")

    def boom(s):
        raise ValueError
    assert _core("_ponuda_pronoun_ctx")(_H(_re=re, _folda=boom), "ponuda za njega") is False


# ---------------------------------------------------------------- _ponuda_pdf_text
def test_pdf_text_missing_file_returns_empty():
    assert _core("_ponuda_pdf_text")(_H(), "/nonexistent/definitely_not_here.pdf") == ""


def test_pdf_text_garbage_file(tmp_path):
    p = tmp_path / "x.pdf"
    p.write_bytes(b"not a pdf")
    assert _core("_ponuda_pdf_text")(_H(), p) == ""


# ---------------------------------------------------------------- _stop_flag_set
def _stop_h(maxn=3):
    return _H(_STOP_FLAGS={}, _STOP_FLAGS_LOCK=threading.Lock(), _STOP_FLAGS_MAX=maxn, time=time)


def test_stop_flag_set_basic_and_blank():
    h = _stop_h()
    f = _core("_stop_flag_set")
    f(h, " s1 ")
    assert "s1" in h._STOP_FLAGS and isinstance(h._STOP_FLAGS["s1"], float)
    f(h, "")
    f(h, None)
    f(h, "   ")
    assert list(h._STOP_FLAGS) == ["s1"]


def test_stop_flag_set_evicts_oldest():
    h = _stop_h(2)
    h._STOP_FLAGS.update({"a": 1.0, "b": 2.0})
    _core("_stop_flag_set")(h, "c")
    assert set(h._STOP_FLAGS) == {"b", "c"}


def test_stop_flag_set_bad_harness():
    with pytest.raises(AttributeError):
        _core("_stop_flag_set")(_H(), "s")


# ---------------------------------------------------------------- _stop_paths
def _paths_h(tmp_path, client_map=None):
    return _H(
        STOP_PATH=str(tmp_path / "stop.txt"), WORKDIR=str(tmp_path),
        _STOP_SID_CLIENT=client_map or {}, _STOP_SID_CLIENT_LOCK=threading.Lock(),
        _stop_client_key=lambda tok: ("tk" if tok else ""),
        _stop_file=lambda sid: "F_" + sid,
        _stop_file_legacy=lambda sid: ("L_" + sid if sid == "old" else ""),
        os=os)


def test_stop_paths_no_sid(tmp_path):
    h = _paths_h(tmp_path)
    assert _core("_stop_paths")(h) == [h.STOP_PATH]


def test_stop_paths_sid_and_legacy(tmp_path):
    h = _paths_h(tmp_path)
    f = _core("_stop_paths")
    assert f(h, "s") == [h.STOP_PATH, "F_s"]
    assert f(h, "old") == [h.STOP_PATH, "F_old", "L_old"]


def test_stop_paths_token_and_sid_client(tmp_path):
    h = _paths_h(tmp_path, {"s": "ck"})
    f = _core("_stop_paths")
    assert f(h, token="x")[-1] == os.path.join(str(tmp_path), "stop_client_tk.txt")
    assert f(h, "s")[-1] == os.path.join(str(tmp_path), "stop_client_ck.txt")


def test_stop_paths_bad_harness():
    with pytest.raises(AttributeError):
        _core("_stop_paths")(_H())


# ---------------------------------------------------------------- _model_health_cache_set
def _mh():
    return _H(_MODEL_HEALTH_CACHE={}, _MODEL_HEALTH_LOCK=threading.Lock(), time=time)


def test_model_health_set_basic():
    h = _mh()
    _core("_model_health_cache_set")(h, "m1", "ok", 12.7, "e" * 300)
    e = h._MODEL_HEALTH_CACHE["m1"]
    assert e["status"] == "ok" and e["last_ms"] == 12 and len(e["err"]) == 160 and e["t"] > 0


def test_model_health_set_defaults_and_none():
    h = _mh()
    _core("_model_health_cache_set")(h, 5, None)
    e = h._MODEL_HEALTH_CACHE["5"]
    assert e["status"] == "unknown" and e["last_ms"] is None and e["err"] == ""


def test_model_health_set_bad_last_ms_swallowed():
    h = _mh()
    _core("_model_health_cache_set")(h, "m", "ok", "zz")
    assert h._MODEL_HEALTH_CACHE == {}


def test_model_health_set_prunes_over_2000():
    h = _mh()
    for i in range(2000):
        h._MODEL_HEALTH_CACHE["k%d" % i] = {"t": float(i)}
    _core("_model_health_cache_set")(h, "new", "ok")
    assert len(h._MODEL_HEALTH_CACHE) == 2001 - 500
    assert "k0" not in h._MODEL_HEALTH_CACHE and "new" in h._MODEL_HEALTH_CACHE


def test_model_health_bad_harness():
    with pytest.raises(AttributeError):
        _core("_model_health_cache_set")(_H(), "m", "ok")


# ---------------------------------------------------------------- _todo_item_norm
def test_todo_norm_string_and_blank():
    f = _core("_todo_item_norm")
    assert f(_H(), "  x ") == {"text": "x", "done": False, "status": "todo"}
    assert f(_H(), "   ") is None
    assert f(_H(), {}) is None


def test_todo_norm_dict_variants():
    f = _core("_todo_item_norm")
    assert f(_H(), {"task": "a", "done": True}) == {"text": "a", "done": True, "status": "done"}
    assert f(_H(), {"title": "b", "status": "DONE"}) == {"text": "b", "done": True, "status": "done"}
    assert f(_H(), {"text": "c", "status": "doing"}) == {"text": "c", "done": False, "status": "doing"}
    assert f(_H(), {"text": "d", "status": "weird"}) == {"text": "d", "done": False, "status": "todo"}
    assert f(_H(), {"text": "e", "done": False, "status": "done"})["status"] == "done"


def test_todo_norm_truncates():
    assert len(_core("_todo_item_norm")(_H(), "x" * 900)["text"]) == 500


# ---------------------------------------------------------------- _hist_append_pair
def _hist_h(raise_store=False):
    def store(sid, u):
        if raise_store:
            raise RuntimeError
        return "S:" + u
    return _H(_hist_sig=lambda t: str(t).strip(), _hist_store_utext=store)


def test_hist_append_new_pair():
    hist = []
    _core("_hist_append_pair")(_hist_h(), "s", hist, "hi", "ans")
    assert hist == [{"role": "user", "content": "S:hi"}, {"role": "assistant", "content": "ans"}]


def test_hist_append_no_duplicate_user_and_steps():
    hist = [{"role": "user", "content": "S:hi"}]
    _core("_hist_append_pair")(_hist_h(), "s", hist, "hi", None, steps=[1])
    assert hist == [{"role": "user", "content": "S:hi"},
                    {"role": "assistant", "content": "", "steps": [1]}]


def test_hist_append_errors_swallowed_but_attrs_eager():
    hist = []
    _core("_hist_append_pair")(_hist_h(True), "s", hist, "hi", "a")
    assert hist == []
    with pytest.raises(AttributeError):
        _core("_hist_append_pair")(_H(), "s", [], "u", "a")


# ---------------------------------------------------------------- _sess_owners_save
def _own_h(tmp_path, owners=None, file=None, logs=None):
    logs = logs if logs is not None else []
    return _H(SESS_OWNERS=owners if owners is not None else {"s": "u"},
              SESS_OWNERS_FILE=file or str(tmp_path / "owners.json"),
              SESS_OWNERS_LOCK=threading.Lock(), json=json,
              log=lambda m, lvl="info": logs.append((m, lvl)), os=os, threading=threading)


def test_sess_owners_save_writes(tmp_path):
    h = _own_h(tmp_path, {"s": "ü"})
    _core("_sess_owners_save")(h)
    assert json.loads(Path(h.SESS_OWNERS_FILE).read_text(encoding="utf-8")) == {"s": "ü"}
    assert [p.name for p in tmp_path.iterdir()] == ["owners.json"]
    assert (os.stat(h.SESS_OWNERS_FILE).st_mode & 0o777) == 0o600


def test_sess_owners_save_failure_logged(tmp_path):
    logs = []
    h = _own_h(tmp_path, file=str(tmp_path / "no_dir" / "o.json"), logs=logs)
    _core("_sess_owners_save")(h)
    assert logs and logs[0][0].startswith("OWNERS_SAVE_FAIL") and logs[0][1] == "error"


def test_sess_owners_save_bad_harness():
    with pytest.raises(AttributeError):
        _core("_sess_owners_save")(_H())


# ---------------------------------------------------------------- _ans_ttl
def _ttl_h():
    return _H(_ANS_FRESH=("danas", "kurs"), _ANS_PROC=("kako", "postupak"), _folda=lambda s: s)


@pytest.mark.parametrize("t,exp", [
    ("ok", 0), ("", 0), (None, 0), ("   da   ", 0),
    ("koliki je kurs eura", 0),
    ("kako napraviti ponudu", 900),
    ("neka obicna recenica ovdje", 120),
    ("kako je danas", 0),  # fresh beats proc
])
def test_ans_ttl(t, exp):
    assert _core("_ans_ttl")(_ttl_h(), t) == exp


def test_ans_ttl_bad_harness():
    with pytest.raises(AttributeError):
        _core("_ans_ttl")(_H(), "x")
    with pytest.raises(AttributeError):
        _core("_ans_ttl")(_H(_ANS_FRESH=(), _ANS_PROC=()), "x")
