"""Batch 146 (part B): tests for functions extracted from gama_harness into gama_core packages."""
import inspect
import json
import os
import queue
import re
import sys
import threading
import time
import types
from types import SimpleNamespace as NS

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_core.runtime.subagent_link_bg import _subagent_link_bg as link_fn
from gama_core.integrations.node_hc_lock import _node_hc_lock as hclock_fn
from gama_core.integrations.smb_cfg import _smb_cfg as smb_fn
from gama_core.media.voice_lat_add import _voice_lat_add as vlat_fn
from gama_core.llm.model_aliases_load import _model_aliases_load as alias_fn
from gama_core.validation.merge_evidence import _merge_evidence as merge_fn
from gama_core.sessions.sc_p5_news import _sc_p5_news as p5_fn
from gama_core.runtime.state_dir import _state_dir as sdir_fn
from gama_core.security.external_profile import _external_profile as prof_fn
from gama_core.runtime.resolve_ui_dir import _resolve_ui_dir as ui_fn
from gama_core.storage.ct_index_flush import _ct_index_flush as ctf_fn
from gama_core.llm.load_providers import load_providers as prov_fn
from gama_core.runtime.setup_logging import _setup_logging as log_fn
from gama_core.tools.helper_call import _helper_call as helper_fn
from gama_core.runtime.gtl_ledger import _gtl_ledger as gtl_fn
from gama_core.runtime.bench_sids_load import _bench_sids_load as bench_fn
from gama_core.runtime.emit_change import _emit_change as emit_fn
from gama_core.runtime.subagent_active_update import _subagent_active_update as active_fn
from gama_core.runtime.update_job_set import _update_job_set as job_fn
from gama_core.runtime.main import main as main_fn


def _params(fn):
    return list(inspect.signature(fn).parameters.values())


def _names(fn):
    return [p.name for p in _params(fn)]


class CV:
    def __init__(self, v=None):
        self.v = v

    def get(self):
        return self.v


# ---------------------------------------------------------------- harness wrappers
@pytest.fixture(scope="module")
def H():
    import gama_harness
    return gama_harness


WRAPPERS = [
    ("_subagent_link_bg", "_subagent_link_bg_core", link_fn),
    ("_node_hc_lock", "_node_hc_lock_core", hclock_fn),
    ("_smb_cfg", "_smb_cfg_core", smb_fn),
    ("_voice_lat_add", "_voice_lat_add_core", vlat_fn),
    ("_model_aliases_load", "_model_aliases_load_core", alias_fn),
    ("_merge_evidence", "_merge_evidence_core", merge_fn),
    ("_sc_p5_news", "_sc_p5_news_core", p5_fn),
    ("_state_dir", "_state_dir_core", sdir_fn),
    ("_external_profile", "_external_profile_core", prof_fn),
    ("_resolve_ui_dir", "_resolve_ui_dir_core", ui_fn),
    ("_ct_index_flush", "_ct_index_flush_core", ctf_fn),
    ("load_providers", "load_providers_core", prov_fn),
    ("_setup_logging", "_setup_logging_core", log_fn),
    ("_helper_call", "_helper_call_core", helper_fn),
    ("_gtl_ledger", "_gtl_ledger_core", gtl_fn),
    ("_bench_sids_load", "_bench_sids_load_core", bench_fn),
    ("_emit_change", "_emit_change_core", emit_fn),
    ("_subagent_active_update", "_subagent_active_update_core", active_fn),
    ("_update_job_set", "_update_job_set_core", job_fn),
    ("main", "main_core", main_fn),
]


@pytest.mark.parametrize("wrapper,core,fn", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_alias_is_package_function(H, wrapper, core, fn):
    assert callable(getattr(H, wrapper))
    assert getattr(H, core) is fn
    assert getattr(H, wrapper) is not fn  # plain wrapper, not the package function


@pytest.mark.parametrize("wrapper,core,fn", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_drops_harness_param_only(H, wrapper, core, fn):
    wp = _params(getattr(H, wrapper))
    cp = _params(fn)
    assert cp[0].name in ("harness", "_h", "h")
    assert [(p.name, p.kind, p.default) for p in wp] == [(p.name, p.kind, p.default) for p in cp[1:]]


EXPECTED_ARGS = {
    "_subagent_link_bg": (("bg1", "sub1"), {"x": 1}),
    "_node_hc_lock": (("n1",), {}),
    "_smb_cfg": ((), {}),
    "_voice_lat_add": (("tts", 12, False), {}),
    "_model_aliases_load": ((), {}),
    "_merge_evidence": (([1], [2]), {}),
    "_sc_p5_news": (("t",), {"raw": "r"}),
    "_state_dir": ((), {}),
    "_external_profile": ((), {}),
    "_resolve_ui_dir": ((), {}),
    "_ct_index_flush": ((), {}),
    "load_providers": ((), {}),
    "_setup_logging": ((), {}),
    "_helper_call": (("ping",), {"a": 1}),
    "_gtl_ledger": ((), {}),
    "_bench_sids_load": ((), {}),
    "_emit_change": (("w", "wh", "b", "tp"), {}),
    "_subagent_active_update": (("s",), {"k": 2}),
    "_update_job_set": ((), {"state": "x"}),
    "main": ((["--version"],), {}),
}


@pytest.mark.parametrize("wrapper,core,fn", WRAPPERS, ids=[w[0] for w in WRAPPERS])
def test_wrapper_forwards_harness_and_args(H, monkeypatch, wrapper, core, fn):
    seen = {}

    def rec(*a, **kw):
        seen["a"], seen["kw"] = a, kw
        return "SENTINEL"

    monkeypatch.setattr(H, core, rec)
    args, kw = EXPECTED_ARGS[wrapper]
    assert getattr(H, wrapper)(*args, **kw) == "SENTINEL"
    assert seen["a"][0] is sys.modules[H.__name__]
    assert seen["a"][1:] == args
    assert seen["kw"] == kw


def test_wrapper_specific_defaults(H):
    assert _params(H._voice_lat_add)[2].default is True
    d = {p.name: p.default for p in _params(H._emit_change)}
    assert d == {"what": inspect._empty, "where": "?", "by": "harness", "topic": "change"}
    assert _params(H._sc_p5_news)[1].default is None
    assert _params(H.main)[0].default is None
    assert _params(H._merge_evidence)[0].kind is inspect.Parameter.VAR_POSITIONAL
    for n in ("_helper_call", "_update_job_set", "_subagent_active_update", "_subagent_link_bg"):
        assert _params(getattr(H, n))[-1].kind is inspect.Parameter.VAR_KEYWORD


def test_package_signature_names():
    assert _names(link_fn) == ["harness", "bg_id", "sub_sid", "kw"]
    assert _names(hclock_fn) == ["harness", "node"]
    assert _names(vlat_fn) == ["harness", "kind", "ms", "ok"]
    assert _params(vlat_fn)[3].default is True
    assert _names(emit_fn) == ["harness", "what", "where", "by", "topic"]
    assert _names(main_fn) == ["harness", "argv"]
    assert _params(main_fn)[1].default is None
    assert _names(helper_fn) == ["harness", "cmd", "params"]
    assert _names(merge_fn) == ["harness", "lists"]
    assert _names(p5_fn) == ["harness", "t", "raw"]


# ---------------------------------------------------------------- _subagent_link_bg
def test_link_bg_updates_and_sets_parent():
    h = NS(_BG_SUBS={"b": {}}, _BG_SUBS_LOCK=threading.Lock(), _CUR_SID_V=CV("par"))
    link_fn(h, "b", "s1", note="n")
    assert h._BG_SUBS["b"] == {"sub_sid": "s1", "note": "n", "parent_sid": "par"}


def test_link_bg_keeps_existing_parent():
    h = NS(_BG_SUBS={"b": {"parent_sid": "old"}}, _BG_SUBS_LOCK=threading.Lock(), _CUR_SID_V=CV("par"))
    link_fn(h, "b", "s1")
    assert h._BG_SUBS["b"]["parent_sid"] == "old"
    assert h._BG_SUBS["b"]["sub_sid"] == "s1"


def test_link_bg_noop_cases_and_errors():
    h = NS(_BG_SUBS={"b": {}}, _BG_SUBS_LOCK=threading.Lock(), _CUR_SID_V=CV(""))
    link_fn(h, "", "s")
    link_fn(h, "missing", "s")
    assert h._BG_SUBS == {"b": {}}
    link_fn(h, "b", "s")
    assert "parent_sid" not in h._BG_SUBS["b"]

    class Bad:
        def get(self):
            raise RuntimeError

    h2 = NS(_BG_SUBS={"b": {}}, _BG_SUBS_LOCK=threading.Lock(), _CUR_SID_V=Bad())
    link_fn(h2, "b", "s")  # inner exception swallowed
    assert h2._BG_SUBS["b"]["sub_sid"] == "s"
    with pytest.raises(AttributeError):  # missing attrs -> eager AttributeError outside try
        link_fn(NS(), "b", "s")


# ---------------------------------------------------------------- _node_hc_lock
def test_node_hc_lock_creates_global_lock_and_per_node_lock():
    h = NS(_NODE_HC_LOCKS={}, _NODE_HC_LOCKS_LOCK=None)
    a = hclock_fn(h, "n1")
    assert h._NODE_HC_LOCKS_LOCK is not None
    assert hclock_fn(h, "n1") is a
    assert hclock_fn(h, "n2") is not a
    assert hclock_fn(h, 5) is h._NODE_HC_LOCKS["5"]


def test_node_hc_lock_error_returns_none():
    class BadLock:
        def __enter__(self):
            raise RuntimeError

        def __exit__(self, *a):
            return False

    h = NS(_NODE_HC_LOCKS={}, _NODE_HC_LOCKS_LOCK=BadLock())
    assert hclock_fn(h, "n") is None


# ---------------------------------------------------------------- _smb_cfg
def test_smb_cfg_cached_value_returned():
    h = NS(json=json, _SMB_CFG={"u": 1})
    assert smb_fn(h) == {"u": 1}


def test_smb_cfg_missing_file_gives_empty_dict_and_caches(monkeypatch):
    import builtins
    real_open = builtins.open

    def fake_open(p, *a, **k):
        if p == "/etc/gama-smb.json":
            raise FileNotFoundError(p)
        return real_open(p, *a, **k)

    monkeypatch.setattr(builtins, "open", fake_open)
    h = NS(json=json, _SMB_CFG=None)
    assert smb_fn(h) == {}
    assert h._SMB_CFG == {}


def test_smb_cfg_loads_file(monkeypatch):
    import builtins
    import io
    real_open = builtins.open

    def fake_open(p, *a, **k):
        if p == "/etc/gama-smb.json":
            return io.StringIO('{"user": "x"}')
        return real_open(p, *a, **k)

    monkeypatch.setattr(builtins, "open", fake_open)
    h = NS(json=json, _SMB_CFG=None)
    assert smb_fn(h) == {"user": "x"}
    assert h._SMB_CFG == {"user": "x"}


def test_smb_cfg_null_json_gives_empty(monkeypatch):
    import builtins
    import io
    real_open = builtins.open
    monkeypatch.setattr(builtins, "open", lambda p, *a, **k: io.StringIO("null") if p == "/etc/gama-smb.json" else real_open(p, *a, **k))
    h = NS(json=json, _SMB_CFG=None)
    assert smb_fn(h) == {}


# ---------------------------------------------------------------- _voice_lat_add
def test_voice_lat_add_appends_and_creates_lock():
    h = NS(_VOICE_LAT={}, _VOICE_LAT_LOCK=None)
    vlat_fn(h, "stt", "12.5")
    vlat_fn(h, "stt", 3, ok=0)
    assert h._VOICE_LAT["stt"] == [(12.5, True), (3.0, False)]
    assert h._VOICE_LAT_LOCK is not None


def test_voice_lat_add_trims_over_400():
    h = NS(_VOICE_LAT={}, _VOICE_LAT_LOCK=threading.Lock())
    for i in range(401):
        vlat_fn(h, "k", i)
    assert len(h._VOICE_LAT["k"]) == 300
    assert h._VOICE_LAT["k"][-1] == (400.0, True)


def test_voice_lat_add_boundary_400_not_trimmed_and_bad_ms():
    h = NS(_VOICE_LAT={}, _VOICE_LAT_LOCK=threading.Lock())
    for i in range(400):
        vlat_fn(h, "k", i)
    assert len(h._VOICE_LAT["k"]) == 400
    vlat_fn(h, "k", "bad")  # swallowed
    assert len(h._VOICE_LAT["k"]) == 400


# ---------------------------------------------------------------- _model_aliases_load
def test_model_aliases_defaults_copy(monkeypatch):
    monkeypatch.delenv("GAMA_MODEL_ALIASES", raising=False)
    d = {"a": "b"}
    h = NS(_DEFAULT_MODEL_ALIASES=d, os=os)
    r = alias_fn(h)
    assert r == d and r is not d


def test_model_aliases_env_override_and_parsing(monkeypatch):
    monkeypatch.setenv("GAMA_MODEL_ALIASES", " a = x , new=y,bad,=z,q=,  ,k=v=w")
    h = NS(_DEFAULT_MODEL_ALIASES={"a": "b", "keep": "1"}, os=os)
    assert alias_fn(h) == {"a": "x", "keep": "1", "new": "y", "k": "v=w"}


def test_model_aliases_bad_os_swallowed():
    h = NS(_DEFAULT_MODEL_ALIASES={"a": "b"}, os=NS(environ=None))
    assert alias_fn(h) == {"a": "b"}


# ---------------------------------------------------------------- _merge_evidence
def test_merge_evidence_dedup_order_and_types():
    h = NS(json=json)
    r = merge_fn(h, [{"a": 1, "b": 2}, "x", None], [{"b": 2, "a": 1}, "x", 5, [1, 2]], None, [[1, 2], "5"])
    assert r == [{"a": 1, "b": 2}, "x", 5, [1, 2]]  # "5" dedups against 5 via str key


def test_merge_evidence_empty_and_unicode():
    h = NS(json=json)
    assert merge_fn(h) == []
    assert merge_fn(h, [], None) == []
    assert merge_fn(h, [{"k": "č"}], [{"k": "č"}]) == [{"k": "č"}]


def test_merge_evidence_non_iterable_raises():
    with pytest.raises(TypeError):
        merge_fn(NS(json=json), 5)


# ---------------------------------------------------------------- _sc_p5_news
def _p5h(recap=None, changelog=None, pattern=r"vijesti"):
    calls = {"recap": [], "cl": []}

    def recap_fn(x):
        calls["recap"].append(x)
        if isinstance(recap, Exception):
            raise recap
        return recap

    def cl_fn(t):
        calls["cl"].append(t)
        return changelog

    return NS(_SC_P5_RE=re.compile(pattern), _re=re, _sc_news_changelog=cl_fn, try_fast_recap=recap_fn), calls


def test_p5_no_match_returns_none():
    h, c = _p5h()
    assert p5_fn(h, "nesto drugo") is None
    assert c == {"recap": [], "cl": []}


def test_p5_excluded_words_return_none():
    h, c = _p5h()
    assert p5_fn(h, "vijesti istrazi to") is None
    assert p5_fn(h, "vijesti analiziraj") is None
    assert c["recap"] == []


def test_p5_recap_used_with_raw():
    h, c = _p5h(recap={"ok": True, "say": "hej"}, changelog="CL")
    assert p5_fn(h, "vijesti", raw="RAW") == {"say": "hej", "source": "recap"}
    assert c["recap"] == ["RAW"]


def test_p5_falls_back_to_changelog():
    for rc in (None, {"ok": False, "say": "x"}, {"ok": True, "say": ""}, RuntimeError("x")):
        h, c = _p5h(recap=rc, changelog={"say": "cl"})
        assert p5_fn(h, "vijesti") == {"say": "cl"}
        assert c["recap"] == ["vijesti"]


# ---------------------------------------------------------------- _state_dir
def test_state_dir_env(tmp_path, monkeypatch):
    d = tmp_path / "st" / "x"
    monkeypatch.setenv("GAMA_STATE_DIR", str(d))
    assert sdir_fn(NS(os=os)) == str(d)
    assert d.is_dir()
    assert (d.stat().st_mode & 0o777) == 0o700


def test_state_dir_default_under_home(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_STATE_DIR", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert sdir_fn(NS(os=os)) == str(tmp_path / ".cache" / "gamacode_state")


def test_state_dir_fallback_on_error(tmp_path, monkeypatch):
    f = tmp_path / "file"
    f.write_text("x")
    monkeypatch.setenv("GAMA_STATE_DIR", str(f / "sub"))
    assert sdir_fn(NS(os=os)) == os.path.join("/tmp", "gamacode_state_%d" % os.getuid())


# ---------------------------------------------------------------- _external_profile
@pytest.mark.parametrize("profile,public,expected", [
    (None, None, True), ("", "0", True), ("external", "0", True), ("EXTERNAL", "0", True),
    ("internal", "0", False), ("internal", "1", True), ("internal", "on", True),
    ("operator", "no", False), (" internal ", " YES ", True),
])
def test_external_profile_env(monkeypatch, profile, public, expected):
    monkeypatch.delenv("GAMA_PROFILE", raising=False)
    monkeypatch.delenv("GAMA_PUBLIC", raising=False)
    if profile is not None:
        monkeypatch.setenv("GAMA_PROFILE", profile)
    if public is not None:
        monkeypatch.setenv("GAMA_PUBLIC", public)
    assert prof_fn(NS(os=os, sys=NS())) is expected


def test_external_profile_frozen(monkeypatch):
    monkeypatch.setenv("GAMA_PROFILE", "internal")
    monkeypatch.delenv("GAMA_ALLOW_OPERATOR", raising=False)
    fsys = NS(frozen=True)
    assert prof_fn(NS(os=os, sys=fsys)) is True
    monkeypatch.setenv("GAMA_ALLOW_OPERATOR", "1")
    assert prof_fn(NS(os=os, sys=fsys)) is False


def test_external_profile_error_returns_false():
    assert prof_fn(NS(os=NS(environ=None), sys=NS())) is False


# ---------------------------------------------------------------- _resolve_ui_dir
def test_resolve_ui_dir_prefers_local_with_index(tmp_path):
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "index.html").write_text("x")
    h = NS(os=os, sys=NS(prefix="/nonexistent"), __file__=str(tmp_path / "gama_harness.py"))
    assert ui_fn(h) == str(tmp_path / "ui")


def test_resolve_ui_dir_sys_prefix(tmp_path):
    here = tmp_path / "app"
    here.mkdir()
    pref = tmp_path / "pref"
    ui = pref / "share" / "gama-harness" / "ui"
    ui.mkdir(parents=True)
    (ui / "index.html").write_text("x")
    h = NS(os=os, sys=NS(prefix=str(pref)), __file__=str(here / "gama_harness.py"))
    assert ui_fn(h) == str(ui)


def test_resolve_ui_dir_parent_share(tmp_path):
    here = tmp_path / "bin"
    here.mkdir()
    ui = tmp_path / "share" / "gama-harness" / "ui"
    ui.mkdir(parents=True)
    (ui / "index.html").write_text("x")
    h = NS(os=os, sys=NS(prefix="/nonexistent"), __file__=str(here / "gama_harness.py"))
    assert ui_fn(h) == str(ui)


def test_resolve_ui_dir_default_when_none(tmp_path):
    h = NS(os=os, sys=NS(prefix="/nonexistent"), __file__=str(tmp_path / "gama_harness.py"))
    assert ui_fn(h) == str(tmp_path / "ui")


# ---------------------------------------------------------------- _ct_index_flush
def _ct_h(items, dirty, write_ok=True):
    writes = []

    def w(x):
        writes.append(x)
        return write_ok

    idx = {"timer": "T", "dirty": dirty, "items": items, "last_save": 0}
    return NS(_CT_IDX=idx, _CT_INDEX_LOCK=threading.Lock(), _ct_index_write=w, time=time), writes


def test_ct_flush_clean_noop_and_timer_cleared():
    h, w = _ct_h([1], False)
    assert ctf_fn(h) is True
    assert w == [] and h._CT_IDX["timer"] is None


def test_ct_flush_items_none_noop():
    h, w = _ct_h(None, True)
    assert ctf_fn(h) is True and w == []


def test_ct_flush_writes_and_clears_dirty():
    h, w = _ct_h([1, 2], True)
    t0 = time.time()
    assert ctf_fn(h) is True
    assert w == [[1, 2]]
    assert h._CT_IDX["dirty"] is False and h._CT_IDX["last_save"] >= t0


def test_ct_flush_write_failure_keeps_dirty():
    h, w = _ct_h([1], True, write_ok=False)
    assert ctf_fn(h) is False
    assert h._CT_IDX["dirty"] is True and h._CT_IDX["last_save"] == 0


# ---------------------------------------------------------------- load_providers
def test_load_providers_filters_valid(tmp_path):
    (tmp_path / "providers.json").write_text(json.dumps([
        {"base": "b", "model": "m"}, {"base": "b"}, "str", {"model": "m"}, {"base": "c", "model": "d", "x": 1},
    ]), encoding="utf-8")
    h = NS(DATA_DIR=str(tmp_path), json=json, os=os, PROVIDERS=["old"])
    r = prov_fn(h)
    assert r == [{"base": "b", "model": "m"}, {"base": "c", "model": "d", "x": 1}]
    assert h.PROVIDERS is r


def test_load_providers_bom_ok(tmp_path):
    (tmp_path / "providers.json").write_bytes(b"\xef\xbb\xbf" + json.dumps([{"base": "b", "model": "m"}]).encode())
    h = NS(DATA_DIR=str(tmp_path), json=json, os=os, PROVIDERS=[])
    assert prov_fn(h) == [{"base": "b", "model": "m"}]


def test_load_providers_missing_file_or_empty_list_keeps(tmp_path):
    h = NS(DATA_DIR=str(tmp_path), json=json, os=os, PROVIDERS=["keep"])
    assert prov_fn(h) == ["keep"]
    (tmp_path / "providers.json").write_text("[]")
    assert prov_fn(h) == ["keep"]
    (tmp_path / "providers.json").write_text('{"a": 1}')
    assert prov_fn(h) == ["keep"]


def test_load_providers_bad_json_resets_to_empty(tmp_path):
    (tmp_path / "providers.json").write_text("{not json")
    h = NS(DATA_DIR=str(tmp_path), json=json, os=os, PROVIDERS=["keep"])
    assert prov_fn(h) == []
    assert h.PROVIDERS == []


# ---------------------------------------------------------------- _setup_logging
def test_setup_logging_adds_rotating_handler(tmp_path):
    import logging
    from logging.handlers import RotatingFileHandler
    name = "gama_harness"
    lg = logging.getLogger(name)
    saved, lvl = lg.handlers[:], lg.level
    lg.handlers = []
    try:
        p = tmp_path / "g.log"
        h = NS(LOG_PATH=str(p), RotatingFileHandler=RotatingFileHandler, logging=logging)
        r = log_fn(h)
        assert r is lg and lg.level == logging.INFO
        assert len(lg.handlers) == 1
        hd = lg.handlers[0]
        assert hd.maxBytes == 2_000_000 and hd.backupCount == 3
        log_fn(h)  # idempotent
        assert len(lg.handlers) == 1
        lg.info("hello")
        hd.flush()
        assert "hello" in p.read_text() and "INFO" in p.read_text()
    finally:
        for x in lg.handlers:
            x.close()
        lg.handlers = saved
        lg.setLevel(lvl)


def test_setup_logging_handler_failure_swallowed(tmp_path):
    import logging
    lg = logging.getLogger("gama_harness")
    saved, lvl = lg.handlers[:], lg.level
    lg.handlers = []

    def boom(*a, **k):
        raise OSError("no")

    try:
        h = NS(LOG_PATH="/x", RotatingFileHandler=boom, logging=logging)
        assert log_fn(h) is lg
        assert lg.handlers == []
    finally:
        lg.handlers = saved
        lg.setLevel(lvl)


# ---------------------------------------------------------------- _helper_call
@pytest.fixture
def fake_ghc(monkeypatch):
    m = types.ModuleType("gama_helper_client")
    m.calls = []
    m.restart_self = lambda **k: m.calls.append(("restart_self", k)) or "RS"
    m.env_set = lambda **k: m.calls.append(("env_set", k)) or "ES"
    m.run_code = lambda **k: m.calls.append(("run_code", k)) or "RC"
    m.ping = lambda **k: m.calls.append(("ping", k)) or "PG"
    m.call = lambda cmd, **k: m.calls.append(("call", cmd, k)) or "CALL"
    monkeypatch.setitem(sys.modules, "gama_helper_client", m)
    return m


def test_helper_call_direct_fns(fake_ghc):
    assert helper_fn(None, "restart_self") == "RS"
    assert helper_fn(None, "restart_self", a=1) == "RS"
    assert helper_fn(None, "env_set", k="v") == "ES"
    assert helper_fn(None, "run_code", code="x") == "RC"
    assert helper_fn(None, "ping") == "PG"
    assert fake_ghc.calls[0] == ("restart_self", {})
    assert fake_ghc.calls[1] == ("restart_self", {"a": 1})


def test_helper_call_generic_route(fake_ghc):
    assert helper_fn(None, "other", x=2) == "CALL"
    assert fake_ghc.calls == [("call", "other", {"x": 2})]
    fake_ghc.other = lambda **k: "NOPE"  # exists but not in whitelist -> still .call
    assert helper_fn(None, "other") == "CALL"


def test_helper_call_error_truncated(fake_ghc):
    def boom(cmd, **k):
        raise RuntimeError("e" * 300)

    fake_ghc.call = boom
    r = helper_fn(None, "zzz")
    assert r["ok"] is False and r["err"] == "helper: " + "e" * 120


def test_helper_call_import_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_helper_client", None)
    r = helper_fn(None, "ping")
    assert r["ok"] is False and r["err"].startswith("helper: ")


# ---------------------------------------------------------------- _gtl_ledger
def test_gtl_ledger_cached():
    logs = []
    h = NS(_GTL_LEDGER="L", log=lambda *a: logs.append(a))
    assert gtl_fn(h) == "L" and logs == []


def test_gtl_ledger_loads_and_sets_global():
    from gama_dsc.tool_receipt import LEDGER
    h = NS(_GTL_LEDGER=None, log=lambda *a: None)
    assert gtl_fn(h) is LEDGER
    assert h._GTL_LEDGER is LEDGER


def test_gtl_ledger_import_failure_logs(monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_dsc.tool_receipt", None)
    logs = []
    h = NS(_GTL_LEDGER=None, log=lambda *a: logs.append(a))
    assert gtl_fn(h) is None
    assert len(logs) == 1 and logs[0][1] == "error" and "GTL_RECEIPT_V1" in logs[0][0]


# ---------------------------------------------------------------- _bench_sids_load
def test_bench_sids_load(tmp_path):
    f = tmp_path / "b.json"
    f.write_text(json.dumps(["a", 2, "a"]))
    h = NS(_BENCH_SIDS={"z"}, _BENCH_SIDS_FILE=str(f), _BENCH_SIDS_LOCK=threading.Lock(), json=json, os=os)
    assert bench_fn(h) is None
    assert h._BENCH_SIDS == {"z", "a", "2"}


def test_bench_sids_load_limit_5000(tmp_path):
    f = tmp_path / "b.json"
    f.write_text(json.dumps([str(i) for i in range(5005)]))
    h = NS(_BENCH_SIDS=set(), _BENCH_SIDS_FILE=str(f), _BENCH_SIDS_LOCK=threading.Lock(), json=json, os=os)
    bench_fn(h)
    assert len(h._BENCH_SIDS) == 5000 and "4999" in h._BENCH_SIDS and "5000" not in h._BENCH_SIDS


def test_bench_sids_load_negative(tmp_path):
    for content in ('{"a": 1}', "null", "[", None):
        f = tmp_path / "b.json"
        if content is None:
            f.unlink(missing_ok=True)
        else:
            f.write_text(content)
        h = NS(_BENCH_SIDS=set(), _BENCH_SIDS_FILE=str(f), _BENCH_SIDS_LOCK=threading.Lock(), json=json, os=os)
        bench_fn(h)
        assert h._BENCH_SIDS == set()


# ---------------------------------------------------------------- _emit_change
def test_emit_change_first_call_creates_queue_and_worker():
    started = []
    h = NS(_EVQ=None, _ev_worker=lambda: started.append(1))
    emit_fn(h, "x" * 500, where="w")
    assert isinstance(h._EVQ, queue.Queue)
    ev = h._EVQ.get_nowait()
    assert ev == {"what": "x" * 300, "where": "w", "by": "harness", "topic": "change"}
    time.sleep(0.05)
    assert started == [1]


def test_emit_change_reuses_queue_and_custom_fields():
    q = queue.Queue()
    h = NS(_EVQ=q, _ev_worker=lambda: (_ for _ in ()).throw(AssertionError("no worker")))
    emit_fn(h, 42, "loc", "me", "tp")
    assert h._EVQ is q
    assert q.get_nowait() == {"what": "42", "where": "loc", "by": "me", "topic": "tp"}


def test_emit_change_error_swallowed():
    class Bad:
        def put(self, x):
            raise RuntimeError

    assert emit_fn(NS(_EVQ=Bad(), _ev_worker=None), "x") is None


# ---------------------------------------------------------------- _subagent_active_update
def test_active_update_existing_and_missing():
    h = NS(_ACTIVE_SUBS={"s": {"a": 1}}, _ACTIVE_SUBS_LOCK=threading.Lock())
    active_fn(h, "s", b=2, a=3)
    active_fn(h, "none", z=1)
    assert h._ACTIVE_SUBS == {"s": {"a": 3, "b": 2}}


def test_active_update_errors_swallowed():
    h = NS(_ACTIVE_SUBS={"s": None}, _ACTIVE_SUBS_LOCK=threading.Lock())
    assert active_fn(h, "s", a=1) is None


# ---------------------------------------------------------------- _update_job_set
def test_update_job_set_merges_and_stamps_ts():
    j = {"old": 1}
    h = NS(_UPDATE_JOB=j, _UPDATE_JOB_LOCK=threading.Lock(), time=NS(time=lambda: 123.5))
    job_fn(h, state="run", pct=5)
    assert j == {"old": 1, "state": "run", "pct": 5, "ts": 123.5}


def test_update_job_set_ts_overrides_and_error_swallowed():
    j = {}
    h = NS(_UPDATE_JOB=j, _UPDATE_JOB_LOCK=threading.Lock(), time=NS(time=lambda: 9))
    job_fn(h, ts=1)
    assert j["ts"] == 9
    h2 = NS(_UPDATE_JOB=None, _UPDATE_JOB_LOCK=threading.Lock(), time=time)
    assert job_fn(h2, a=1) is None


# ---------------------------------------------------------------- main (no server)
def _main_h(**over):
    """Fake harness for main; any server-start stage raises AssertionError('started')."""
    def stop(*a, **k):
        raise AssertionError("main passed the CLI stage")

    base = dict(
        HarnessHandler=object, MCP_TOOLS=[], SM=None, STOP_PATH="/nonexistent/stop", ThreadingHTTPServer=object,
        _REGISTRY=None, _SUBAGENT_TIMEOUT=1, _bind_host=stop, _external_defs=stop, _external_profile=stop,
        _fleet_warm=stop, _install_faulthandler=stop, _local_sql=stop, _lsp_warm=stop, _mcp_mgr=stop,
        _nt3_sched_ensure=stop, _plan_modes_load=stop, _plugin_scan=lambda **k: None, _plugin_sync_tools=lambda: None,
        _re=re, _sandbox_level=stop, _sess_load=stop, _sess_meta_load=stop, _sess_owners_backfill=stop,
        _sess_owners_load=stop, _sigterm_exit=stop, _start_hang_watchdog=stop, _tail_drain=stop, _threading=threading,
        _version=lambda: "9.9.9", all_tools=lambda: [], eyes_loop=stop, hc=stop, heartbeat_loop=stop,
        load_config=stop, load_mcp_tools=stop, log=stop, os=os, start_stream_pump=stop, sys=sys,
        threading=threading, time=time, CONFIG={},
    )
    base.update(over)
    return NS(**base)


@pytest.mark.parametrize("argv", [["version"], ["--version"], ["-V"]])
def test_main_version(capsys, argv):
    assert main_fn(_main_h(), argv) == 0
    assert capsys.readouterr().out.strip() == "gama-harness 9.9.9"


def test_main_unknown_command(capsys):
    assert main_fn(_main_h(), ["bogus"]) == 2
    assert "unknown command 'bogus'" in capsys.readouterr().err


def test_main_safe_mode_applied_then_version(monkeypatch, capsys):
    applied, scans, syncs = [], [], []
    fake = types.ModuleType("gama_safemode")
    fake.apply_safe_mode = lambda: applied.append(1)
    monkeypatch.setitem(sys.modules, "gama_safemode", fake)
    h = _main_h(_plugin_scan=lambda **k: scans.append(k), _plugin_sync_tools=lambda: syncs.append(1))
    assert main_fn(h, ["safe-mode", "--safe-mode", "version"]) == 0
    assert applied == [1] and scans == [{"verbose": False}] and syncs == [1]
    assert "gama-harness 9.9.9" in capsys.readouterr().out


def test_main_safe_mode_failure_returns_2(monkeypatch, capsys):
    fake = types.ModuleType("gama_safemode")

    def boom():
        raise RuntimeError("nope")

    fake.apply_safe_mode = boom
    monkeypatch.setitem(sys.modules, "gama_safemode", fake)
    assert main_fn(_main_h(), ["--safe-mode", "version"]) == 2
    assert "--safe-mode nije primijenjen: nope" in capsys.readouterr().err


@pytest.mark.parametrize("cmd,modname,attr", [
    ("run", "gama_cli_run", "cli_run"), ("ask", "gama_cli_run", "cli_run"),
    ("onboard", "gama_onboard", "onboard"), ("wizard", "gama_onboard", "onboard"),
    ("doctor", "gama_doctor", "main"),
])
def test_main_dispatch_cli_subcommands(monkeypatch, cmd, modname, attr):
    got = []
    fake = types.ModuleType(modname)
    setattr(fake, attr, lambda a: got.append(a) or 7)
    monkeypatch.setitem(sys.modules, modname, fake)
    assert main_fn(_main_h(), [cmd, "x", "y"]) == 7
    assert got == [["x", "y"]]


@pytest.mark.parametrize("cmd", ["init", "show"])
def test_main_dispatch_config_passes_full_args(monkeypatch, cmd):
    got = []
    fake = types.ModuleType("gama_config")
    fake.main = lambda a: got.append(a) or 3
    monkeypatch.setitem(sys.modules, "gama_config", fake)
    assert main_fn(_main_h(), [cmd, "--z"]) == 3
    assert got == [[cmd, "--z"]]


def test_main_plugin_dispatch_and_systemexit(monkeypatch):
    fake = types.ModuleType("gama_plugin_cli")
    fake.main = lambda a: 5
    monkeypatch.setitem(sys.modules, "gama_plugin_cli", fake)
    assert main_fn(_main_h(), ["plugin", "ls"]) == 5

    def ex(a):
        raise SystemExit(4)

    fake.main = ex
    assert main_fn(_main_h(), ["plugin"]) == 4

    def ex0(a):
        raise SystemExit(None)

    fake.main = ex0
    assert main_fn(_main_h(), ["plugin"]) == 0


def test_main_cli_exception_is_logged_and_continues(monkeypatch, capsys):
    """A non-SystemExit error in the CLI stage is swallowed and main proceeds to startup."""
    fake = types.ModuleType("gama_cli_run")

    def boom(a):
        raise RuntimeError("cli boom")

    fake.cli_run = boom
    monkeypatch.setitem(sys.modules, "gama_cli_run", fake)
    monkeypatch.setattr("signal.signal", lambda *a, **k: None)
    h = _main_h(load_config=lambda: (_ for _ in ()).throw(AssertionError("stop here")))
    # _install_faulthandler/_sess_load stubs raise AssertionError (swallowed by their try blocks);
    # load_config is not wrapped, so the AssertionError proves startup was reached without a server.
    with pytest.raises(AssertionError, match="stop here"):
        main_fn(h, ["run"])
    assert "gama-harness cli: cli boom" in capsys.readouterr().err


def test_main_startup_sets_config_and_bind_failure_returns_none(monkeypatch):
    """serve path: config loaded into harness.CONFIG, external profile sets env, bind failure returns (no serve_forever)."""
    monkeypatch.setattr("signal.signal", lambda *a, **k: None)
    monkeypatch.delenv("GAMA_REQUIRE_TOKEN_LOOPBACK", raising=False)
    logs = []

    class NoWarmThread:
        def __init__(self, target=None, daemon=None, **k):
            pass

        def start(self):
            pass

    fake_thr = NS(Thread=NoWarmThread)

    class BadServer:
        request_queue_size = 0

        def __init__(self, *a, **k):
            raise OSError("in use")

    def no(*a, **k):
        pass

    h = _main_h(
        load_config=lambda: {"port": "8123", "model": "m", "llm_base": "b"},
        _external_profile=lambda: True, log=lambda *a: logs.append(a), threading=fake_thr,
        _install_faulthandler=no, _sess_load=no, _sess_meta_load=no, _sess_owners_load=no,
        _sess_owners_backfill=no, _plan_modes_load=no, _bind_host=lambda: "127.0.0.1",
        ThreadingHTTPServer=BadServer, _sandbox_level=lambda: "x",
    )
    assert main_fn(h, ["serve"]) is None
    assert h.CONFIG["port"] == "8123"
    assert os.environ.get("GAMA_REQUIRE_TOKEN_LOOPBACK") == "1"
    assert any("GAMACODE start port=8123" in a[0] for a in logs)
    assert any("Ne mogu bindati port 8123" in a[0] and a[1] == "error" for a in logs)
    monkeypatch.delenv("GAMA_REQUIRE_TOKEN_LOOPBACK", raising=False)


def test_main_non_external_log_and_stop_file_removed(monkeypatch, tmp_path):
    monkeypatch.setattr("signal.signal", lambda *a, **k: None)
    stop_file = tmp_path / "STOP"
    stop_file.write_text("x")
    logs = []

    class NoWarmThread:
        def __init__(self, *a, **k):
            pass

        def start(self):
            pass

    class BadServer:
        def __init__(self, *a, **k):
            raise OSError("in use")

    def no(*a, **k):
        pass

    h = _main_h(
        STOP_PATH=str(stop_file), load_config=lambda: {"hc_host": "H", "hc_port": 1},
        _external_profile=lambda: False, log=lambda *a: logs.append(a), threading=NS(Thread=NoWarmThread),
        _install_faulthandler=no, _sess_load=no, _sess_meta_load=no, _sess_owners_load=no,
        _sess_owners_backfill=no, _plan_modes_load=no, _bind_host=lambda: "h", ThreadingHTTPServer=BadServer,
        _sandbox_level=lambda: "x",
    )
    assert main_fn(h, []) is None
    assert not stop_file.exists()
    assert h.CONFIG == {"hc_host": "H", "hc_port": 1}
    assert any("GAMA Harness start port=7125" in a[0] and "hc=H:1" in a[0] for a in logs)
