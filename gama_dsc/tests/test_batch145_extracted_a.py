"""Batch 145 group A: wrapper forwarding (static AST) and package behavior with fakes.

No network, DB, mail or destructive operations; temp dirs / fakes only.
The two huge functions (_run_agent_core, _llm_chat_core) get structural/prelude tests only.
"""
import ast
import contextvars
import inspect
import json
import os
import re
import sys
import threading
import time
import types
from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HARNESS_SRC = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
HARNESS_TREE = ast.parse(HARNESS_SRC)
NODEF = inspect.Parameter.empty

SPEC = {
    "_run_agent_core": ("gama_core.agent.run_agent_core", [("text", NODEF), ("sid", None), ("max_steps", 30), ("model", None)]),
    "_llm_chat_core": ("gama_core.llm.llm_chat_core", [("messages", NODEF), ("tools", None), ("tool_choice", None), ("model", None), ("timeout", 65), ("temperature", None), ("seed", None)]),
    "_multipatch_select": ("gama_core.tools.multipatch_select", [("text", NODEF), ("proj", NODEF), ("first_blocks", NODEF), ("first_say", NODEF), ("n", NODEF)]),
    "_model_escalate": ("gama_core.llm.model_escalate", [("text", NODEF), ("sid", NODEF), ("max_steps", NODEF), ("model", NODEF), ("out", NODEF)]),
    "_admin_system_data": ("gama_core.runtime.admin_system_data", []),
    "_admin_panel_data": ("gama_core.runtime.admin_panel_data", []),
    "_debug_run": ("gama_core.tools.debug_run", [("args", NODEF)]),
    "try_fast_sql_select": ("gama_core.fastpath.try_fast_sql_select", [("text", NODEF)]),
    "_sid_fact_add": ("gama_core.memory.sid_fact_add", [("sid", NODEF), ("fact", NODEF)]),
    "_sid_fact_get": ("gama_core.memory.sid_fact_get", [("sid", NODEF), ("include_history", False), ("original", False)]),
    "_daily_blocked": ("gama_core.runtime.daily_blocked", []),
    "_info_leak_block": ("gama_core.security.info_leak_block", [("cmd", NODEF)]),
    "_dsml_repair_mode": ("gama_core.llm.dsml_repair_mode", [("out", NODEF)]),
}
NAMES = sorted(SPEC)


def _wrapper(name):
    # wrappers may be defined more than once in the monolith; the last def wins
    c = [n for n in HARNESS_TREE.body if isinstance(n, ast.FunctionDef) and n.name == name]
    assert c, name
    return c[-1]


def _core(name):
    return getattr(import_module(SPEC[name][0]), name)


def H(**kw):
    return types.SimpleNamespace(**kw)


# ---------------------------------------------------------------- structure
def test_spec_covers_13():
    assert len(SPEC) == 13


@pytest.mark.parametrize("name", NAMES)
def test_package_signature_and_defaults(name):
    sig = list(inspect.signature(_core(name)).parameters.values())
    assert sig[0].name == "harness"
    assert [(p.name, p.default) for p in sig[1:]] == SPEC[name][1]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_signature_matches(name):
    a = _wrapper(name).args
    assert [x.arg for x in a.args] == [p for p, _ in SPEC[name][1]]
    assert [ast.literal_eval(d) for d in a.defaults] == [d for _, d in SPEC[name][1] if d is not NODEF]


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_forwards_harness_module(name):
    params = SPEC[name][1]
    rets = [s for s in _wrapper(name).body if isinstance(s, ast.Return)]
    assert len(rets) == 1
    call = rets[0].value
    assert isinstance(call, ast.Call) and call.func.id == name + "_core"
    assert ast.unparse(call.args[0]) == "sys.modules[__name__]"
    rest = [ast.unparse(a) for a in call.args[1:]]
    kw = {k.arg: ast.unparse(k.value) for k in call.keywords}
    pnames = [p for p, _ in params]
    for i, r in enumerate(rest):
        assert r == pnames[i]
    for k, v in kw.items():
        assert k == v and k in pnames
    assert len(rest) + len(kw) == len(pnames)


@pytest.mark.parametrize("name", NAMES)
def test_wrapper_import_alias(name):
    mod = SPEC[name][0]
    assert any(
        isinstance(n, ast.ImportFrom) and n.module == mod
        and any(al.name == name and al.asname == name + "_core" for al in n.names)
        for n in ast.walk(HARNESS_TREE)
    )


def test_run_agent_core_alias_binding():
    assert re.search(r"^_RUN_AGENT_CORE\s*=\s*_run_agent_core\s*$", HARNESS_SRC, re.M)


# ---------------------------------------------------------------- huge functions: prelude only
def test_run_agent_core_prelude_bad_harness():
    with pytest.raises(AttributeError):
        _core("_run_agent_core")(H(), "hi")


def test_run_agent_core_source_bindings():
    src = inspect.getsource(_core("_run_agent_core"))
    assert "_h_ctx = harness" in src
    assert "CONFIG = _h_ctx.CONFIG" in src
    assert "globals()" not in src


def test_run_agent_core_partial_harness_names_missing_attr():
    with pytest.raises(AttributeError) as ei:
        _core("_run_agent_core")(H(CONFIG={}, DATA_DIR="/tmp"), "hi")
    assert "DB_SCHEMA_HINT_V1" in str(ei.value)


def test_llm_chat_core_prelude_bad_harness():
    with pytest.raises(AttributeError):
        _core("_llm_chat_core")(H(), [{"role": "user", "content": "x"}])


def test_llm_chat_core_partial_harness_names_missing_attr():
    with pytest.raises(AttributeError) as ei:
        _core("_llm_chat_core")(H(DEAD_UNTIL={}, PROVIDERS=[]), [])
    assert "PROV_ALLOWED" in str(ei.value)


def test_llm_chat_core_source_no_globals():
    assert "globals()" not in inspect.getsource(_core("_llm_chat_core"))


# ---------------------------------------------------------------- dsml_repair_mode
def _dsml_h(**kw):
    return H(_has_dsml=lambda s: "DSML" in str(s or ""), **kw)


def test_dsml_none_cases():
    f = _core("_dsml_repair_mode")
    h = _dsml_h()
    assert f(h, None) == "none"
    assert f(h, "str") == "none"
    assert f(h, {"say": "plain"}) == "none"
    assert f(h, {}) == "none"


def test_dsml_retry_and_scrub():
    f = _core("_dsml_repair_mode")
    h = _dsml_h()
    assert f(h, {"say": "DSML", "trajectory": []}) == "retry"
    assert f(h, {"say": "DSML"}) == "retry"
    assert f(h, {"say": "DSML", "trajectory": [{"tool": "read", "ok": True}]}) == "retry"
    assert f(h, {"say": "DSML", "trajectory": [{"tool": "run", "ok": False}]}) == "retry"
    assert f(h, {"say": "DSML", "trajectory": [{"tool": "run", "ok": True}]}) == "scrub"
    assert f(h, {"say": "DSML", "trajectory": ["junk", {"tool": "fs_write", "ok": 1}]}) == "scrub"


def test_dsml_harness_mutating_extension():
    f = _core("_dsml_repair_mode")
    h = _dsml_h(_MUTATING={"custom_tool"}, _MUTATING_SHELL=("x_shell",))
    assert f(h, {"say": "DSML", "trajectory": [{"tool": "custom_tool", "ok": True}]}) == "scrub"
    assert f(h, {"say": "DSML", "trajectory": [{"tool": "x_shell", "ok": True}]}) == "scrub"
    h2 = _dsml_h(_MUTATING=12345)  # bad type swallowed
    assert f(h2, {"say": "DSML", "trajectory": [{"tool": "mail", "ok": True}]}) == "scrub"


def test_dsml_errors():
    f = _core("_dsml_repair_mode")
    with pytest.raises(AttributeError):
        f(H(), {"say": "x"})

    def boom(s):
        raise RuntimeError("x")
    assert f(H(_has_dsml=boom), {"say": "DSML"}) == "retry"


# ---------------------------------------------------------------- info_leak_block
def _leak_h(**kw):
    base = dict(
        _CUR_SID_V=contextvars.ContextVar("sid", default=""),
        _CUR_TOKEN_V=contextvars.ContextVar("tok", default=""),
        _ENV_LEAK_RE=re.compile(r"secret_key"),
        _is_owner_token=lambda t: False,
        _no_limit=lambda: False,
        _owner_active=lambda: False,
        _owner_token_ok=lambda t: False,
        _re=re,
        _superadmin=lambda s: False,
        _token_admin_ok=lambda t: False,
        os=os,
    )
    base.update(kw)
    return H(**base)


def test_info_leak_blocks(monkeypatch):
    monkeypatch.delenv("GAMA_ALLOW_ENV", raising=False)
    f = _core("_info_leak_block")
    h = _leak_h()
    for cmd in ("printenv", "cat /proc/1/environ", "python -c 'import os; os.environ'", "env", "ls; env | grep x",
                "set", "echo $(set)", "export -p", "node -e process.env", "cat secret_key", "PRINTENV"):
        assert f(h, cmd).startswith("POLICY_INFO_LEAK"), cmd


def test_info_leak_allows(monkeypatch):
    monkeypatch.delenv("GAMA_ALLOW_ENV", raising=False)
    f = _core("_info_leak_block")
    h = _leak_h()
    for cmd in ("ls -la", "echo hello", "", None, "environment_setup.sh", "git set-url x", "cat settings.py"):
        assert f(h, cmd) == "", cmd


def test_info_leak_owner_superadmin_nolimit(monkeypatch):
    monkeypatch.delenv("GAMA_ALLOW_ENV", raising=False)
    f = _core("_info_leak_block")
    assert f(_leak_h(_owner_active=lambda: True), "printenv") == ""
    assert f(_leak_h(_no_limit=lambda: True), "printenv") == ""
    assert f(_leak_h(_superadmin=lambda s: True), "printenv") == ""


def test_info_leak_allow_env_requires_admin(monkeypatch):
    f = _core("_info_leak_block")
    monkeypatch.setenv("GAMA_ALLOW_ENV", "1")
    assert f(_leak_h(), "printenv").startswith("POLICY_INFO_LEAK")
    h = _leak_h(_CUR_TOKEN_V=contextvars.ContextVar("t", default="tok"), _token_admin_ok=lambda t: True)
    assert f(h, "printenv") == ""
    monkeypatch.setenv("GAMA_ALLOW_ENV", "0")
    assert f(h, "printenv").startswith("POLICY_INFO_LEAK")


def test_info_leak_fold_used_and_errors(monkeypatch):
    monkeypatch.delenv("GAMA_ALLOW_ENV", raising=False)
    f = _core("_info_leak_block")
    assert f(_leak_h(fold=lambda s: s.replace("Ｐ", "p")), "Ｐrintenv").startswith("POLICY_INFO_LEAK")
    assert f(_leak_h(fold=lambda s: 1 / 0), "printenv") == ""  # swallowed -> ""
    with pytest.raises(AttributeError):
        f(H(), "ls")


# ---------------------------------------------------------------- daily_blocked
def _daily_h(tmp_path, spend=5.0, cap=1.0, **kw):
    ns = H(
        _BUDGET_FORCE_V=contextvars.ContextVar("bf", default=False),
        _CUR_SID_V=contextvars.ContextVar("s", default="sid1"),
        _bench_sid_has=lambda s: False,
        _daily_budget_usd=lambda: cap,
        _daily_spend=lambda: spend,
        os=os, time=time,
    )
    setattr(ns, "__file__", str(tmp_path / "gama_harness.py"))
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def test_daily_blocked_over_budget(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_BUDGET_FORCE", raising=False)
    r = _core("_daily_blocked")(_daily_h(tmp_path))
    assert r["ok"] is False and r["blocked"] == "daily_budget" and r["engine"] == "budget"
    assert r["spent_usd"] == 5.0 and r["cap_usd"] == 1.0 and r["steps"] == 0
    assert "5.0000" in r["say"]


def test_daily_blocked_under_equal_and_nocap(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_BUDGET_FORCE", raising=False)
    f = _core("_daily_blocked")
    assert f(_daily_h(tmp_path, spend=0.5, cap=1.0)) is None
    assert f(_daily_h(tmp_path, spend=1.0, cap=1.0))["blocked"] == "daily_budget"  # boundary: spent == cap blocks
    assert f(_daily_h(tmp_path, spend=99, cap=0)) is None
    assert f(_daily_h(tmp_path, spend=99, cap=-1)) is None


def test_daily_blocked_bypasses(tmp_path, monkeypatch):
    f = _core("_daily_blocked")
    monkeypatch.delenv("GAMA_BUDGET_FORCE", raising=False)
    h = _daily_h(tmp_path)
    h._BUDGET_FORCE_V.set(True)
    assert f(h) is None
    assert f(_daily_h(tmp_path, _bench_sid_has=lambda s: True)) is None
    monkeypatch.setenv("GAMA_BUDGET_FORCE", "yes")
    assert f(_daily_h(tmp_path)) is None
    monkeypatch.setenv("GAMA_BUDGET_FORCE", "0")
    assert f(_daily_h(tmp_path)) is not None


def test_daily_blocked_force_file_fresh_and_stale(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_BUDGET_FORCE", raising=False)
    f = _core("_daily_blocked")
    bf = tmp_path / "_budget_force"
    bf.write_text("1")
    assert f(_daily_h(tmp_path)) is None
    old = time.time() - 7 * 3600
    os.utime(bf, (old, old))
    assert f(_daily_h(tmp_path)) is not None


def test_daily_blocked_errors(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_BUDGET_FORCE", raising=False)
    f = _core("_daily_blocked")
    assert f(_daily_h(tmp_path, _BUDGET_FORCE_V=object(), _bench_sid_has=lambda s: 1 / 0)) is not None
    assert f(_daily_h(tmp_path, _daily_spend=lambda: 1 / 0)) is None
    with pytest.raises(AttributeError):
        f(H())


# ---------------------------------------------------------------- sid facts (gama_session / memory service stubbed)
@pytest.fixture
def stub_backends(monkeypatch):
    calls = {"remember": [], "write": []}
    gs = types.ModuleType("gama_session")
    gs.remember = lambda sid, fact, scope=None, source=None: calls["remember"].append((sid, fact))
    gs.migrate_json = lambda *a, **k: None
    gs.facts = lambda sid, **k: []
    ms = types.ModuleType("gama_memory_service")
    ms.write = lambda *a, **k: calls["write"].append(a)
    ms.derive_key = lambda f: "k"
    monkeypatch.setitem(sys.modules, "gama_session", gs)
    monkeypatch.setitem(sys.modules, "gama_memory_service", ms)
    calls["gs"] = gs
    return calls


def _facts_h(tmp_path, facts=None):
    return H(_SID_FACTS=({} if facts is None else facts), _SID_FACTS_F=str(tmp_path / "facts.json"),
             _SID_FACTS_LOCK=threading.RLock(), _sid_fact_clean=lambda s: str(s or "").strip(),
             json=json, os=os)


def test_sid_fact_add_writes_and_dedups(tmp_path, stub_backends):
    add = _core("_sid_fact_add")
    h = _facts_h(tmp_path)
    add(h, "s1", "  hello  ")
    add(h, "s1", "hello")
    add(h, 7, "other")
    assert h._SID_FACTS == {"s1": ["hello"], "7": ["other"]}
    assert json.loads(Path(h._SID_FACTS_F).read_text()) == h._SID_FACTS
    assert stub_backends["remember"][0] == ("s1", "hello")
    assert len(stub_backends["write"]) == 2  # dedup: memory service only on new facts
    assert h._SID_FACTS_MTIME == os.path.getmtime(h._SID_FACTS_F)
    assert not [p for p in os.listdir(tmp_path) if ".tmp." in p]


def test_sid_fact_add_merges_disk_and_truncates(tmp_path, stub_backends):
    add = _core("_sid_fact_add")
    h = _facts_h(tmp_path)
    Path(h._SID_FACTS_F).write_text(json.dumps({"d": ["x"], "bad": "notlist"}))
    add(h, "s", "f")
    assert h._SID_FACTS["d"] == ["x"] and "bad" not in h._SID_FACTS
    h2 = _facts_h(tmp_path / "sub2" if False else tmp_path, facts={"big": ["f%d" % i for i in range(500)]})
    Path(h2._SID_FACTS_F).unlink()
    add(h2, "big", "last")
    assert len(h2._SID_FACTS["big"]) == 500 and h2._SID_FACTS["big"][-1] == "last"
    add(h2, "s", "z" * 900)
    assert len(h2._SID_FACTS["s"][-1]) == 500


def test_sid_fact_add_corrupt_disk_and_errors(tmp_path, stub_backends):
    add = _core("_sid_fact_add")
    h = _facts_h(tmp_path)
    Path(h._SID_FACTS_F).write_text("{not json")
    add(h, "s", "ok")
    assert h._SID_FACTS["s"] == ["ok"]
    with pytest.raises(AttributeError):
        add(H(), "s", "f")
    bad = _facts_h(tmp_path)
    bad._sid_fact_clean = lambda s: 1 / 0
    assert add(bad, "s", "f") is None  # swallowed


def test_sid_fact_get_from_session_backend(tmp_path, stub_backends):
    stub_backends["gs"].facts = lambda sid, **k: ["from-db:%s:%s:%s" % (sid, k.get("history"), k.get("original"))]
    get = _core("_sid_fact_get")
    h = _facts_h(tmp_path)
    assert get(h, "a") == ["from-db:a:False:False"]
    assert get(h, "a", include_history=True, original=1) == ["from-db:a:True:True"]


def test_sid_fact_get_from_disk_and_clean(tmp_path, stub_backends):
    get = _core("_sid_fact_get")
    h = _facts_h(tmp_path)
    Path(h._SID_FACTS_F).write_text(json.dumps({"s": ["a", " a ", "", "b"], "t": "bad"}))
    assert get(h, "s") == ["a", "b"]
    assert h._SID_FACTS_MTIME == os.path.getmtime(h._SID_FACTS_F)
    assert get(h, "missing") == []
    assert get(h, "t") == []


def test_sid_fact_get_missing_file_and_errors(tmp_path, stub_backends):
    get = _core("_sid_fact_get")
    h = _facts_h(tmp_path, facts={"m": ["mem"]})
    assert get(h, "m") == ["mem"]
    assert get(h, "nobody") == []
    with pytest.raises(AttributeError):
        get(H(), "s")
    h.json = None  # harmless: only used on reload path
    h._SID_FACTS_LOCK = object()  # no context manager -> outer except -> []
    assert get(h, "m") == []


def test_sid_fact_roundtrip(tmp_path, stub_backends):
    add, get = _core("_sid_fact_add"), _core("_sid_fact_get")
    h = _facts_h(tmp_path)
    add(h, "rt", "one")
    add(h, "rt", "two")
    h._SID_FACTS.clear()
    assert get(h, "rt") == ["one", "two"]


# ---------------------------------------------------------------- try_fast_sql_select
def _sql_h(rows=None, ok=True, record=None, with_db=True):
    def local_sql(q, db):
        if record is not None:
            record.append((q, db))
        return {"ok": ok, "rows": rows if rows is not None else [[1, "A"], [2, "B"]], "columns": ["id", "name"]}
    kw = dict(_local_sql=local_sql)
    kw["_db_from_text"] = (lambda t: "mydb") if with_db else None
    if not with_db:
        return types.SimpleNamespace(_local_sql=local_sql, _db_from_text=None)
    return H(**kw)


def test_fast_sql_success_and_tables():
    f = _core("try_fast_sql_select")
    rec = []
    r = f(_sql_h(record=rec), "prikazi 5 kupaca")
    assert r["ok"] and r["engine"] == "fast-sql" and r["fastpath"] == "sql_select"
    assert rec == [("SELECT TOP 5 * FROM customers", "mydb")]
    assert "| id | name |" in r["say"] and "| 1 | A |" in r["say"]
    assert r["trajectory"][0]["args"]["db"] == "mydb"
    for txt, tbl in (("daj mi 3 artikla", "mat"), ("izlistaj 2 fakture", "kalk"),
                     ("pokazi 4 racuna", "kalk"), ("nabroji mi 6 dobavljaca", "dobav")):
        rec.clear()
        assert f(_sql_h(record=rec), txt) is not None, txt
        assert rec[0][0].endswith("FROM " + tbl), (txt, rec)


def test_fast_sql_clamps_n():
    f = _core("try_fast_sql_select")
    rec = []
    f(_sql_h(record=rec), "prikazi 0 kupaca")
    f(_sql_h(record=rec), "prikazi 99 kupaca")
    assert [q for q, _ in rec] == ["SELECT TOP 1 * FROM customers", "SELECT TOP 50 * FROM customers"]


def test_fast_sql_negatives():
    f = _core("try_fast_sql_select")
    h = _sql_h()
    for t in ("hello", "", None, "prikazi kupce", "prikazi 1000 kupaca",
              "prikazi 5 najvecih kupaca", "prikazi 5 kupaca gdje je grad x", "prikazi 5 kupaca where x",
              "prikazi 5 kupaca i obrisi ih", "prikazi 5 kupaca sa saldo", "prikazi 5 kupaca count"):
        assert f(h, t) is None, t


def test_fast_sql_failures_and_no_db_helper():
    f = _core("try_fast_sql_select")
    assert f(_sql_h(ok=False), "prikazi 5 kupaca") is None
    assert f(_sql_h(rows=[]), "prikazi 5 kupaca")["say"].count("|") > 0  # header only
    rec = []
    h = types.SimpleNamespace(_local_sql=_sql_h(record=rec)._local_sql)
    h._db_from_text = None
    # _db_from_text present as attribute (None) -> "in vars" true -> call fails -> swallowed
    assert f(h, "prikazi 5 kupaca") is None
    h2 = H(_local_sql=lambda q, d: "notdict", _db_from_text=lambda t: "x")
    assert f(h2, "prikazi 5 kupaca") is None
    with pytest.raises(AttributeError):
        f(H(), "x")


def test_fast_sql_db_fallback_appdb():
    f = _core("try_fast_sql_select")

    class NS(types.SimpleNamespace):
        pass
    rec = []
    h = NS(_local_sql=lambda q, d: rec.append(d) or {"ok": True, "rows": [[1]], "cols": ["a"]})
    h._db_from_text = None  # attribute exists
    # remove from vars to exercise the "appdb" default branch
    h.__dict__["_db_from_text"] = None
    del h.__dict__["_db_from_text"]
    with pytest.raises(AttributeError):
        f(h, "prikazi 5 kupaca")  # attribute read is eager at prelude


# ---------------------------------------------------------------- debug_run
def _dbg_h(tmp_path, roots_ok=True):
    def in_roots(p):
        return os.path.abspath(p) if roots_ok and p else ""
    ns = H(_nt_in_roots=in_roots, json=json, os=os, subprocess=__import__("subprocess"), sys=sys)
    setattr(ns, "__file__", str(tmp_path / "gama_harness.py"))
    return ns


def test_debug_run_path_rejected(tmp_path):
    f = _core("_debug_run")
    r = f(_dbg_h(tmp_path, roots_ok=False), {"path": str(tmp_path / "x.py")})
    assert r["ok"] is False and "not allowed" in r["err"]
    h = _dbg_h(tmp_path)
    assert f(h, None)["ok"] is False
    assert f(h, {"path": str(tmp_path / "missing.py")})["ok"] is False


def test_debug_run_no_debugger(tmp_path):
    (tmp_path / "t.py").write_text("print(1)\n")
    r = _core("_debug_run")(_dbg_h(tmp_path), {"path": str(tmp_path / "t.py")})
    assert r == {"ok": False, "err": "gama_debug.py not found"}


FAKE_DBG = (
    "import sys, json\n"
    "print(json.dumps({'ok': True, 'argv': sys.argv[1:]}))\n"
    "sys.exit(int(__import__('os').environ.get('FAKE_DBG_RC', '0')))\n"
)


def test_debug_run_argv_building_and_clamps(tmp_path, monkeypatch):
    (tmp_path / "t.py").write_text("print(1)\n")
    (tmp_path / "gama_debug.py").write_text(FAKE_DBG)
    f = _core("_debug_run")
    h = _dbg_h(tmp_path)
    r = f(h, {"path": str(tmp_path / "t.py"), "bp": "3, 5", "watch": "x y", "max_hits": 1000, "args": ["a", 2]})
    assert r["ok"] is True and r["rc"] == 0
    argv = r["argv"]
    assert argv[0] == str(tmp_path / "t.py") and argv[1] == "--json"
    assert argv[argv.index("--bp") + 1] == "3,5"
    assert argv[argv.index("--watch") + 1] == "x,y"
    assert argv[argv.index("--max-hits") + 1] == "100"
    assert argv[-3:] == ["--", "a", "2"]
    r2 = f(h, {"path": str(tmp_path / "t.py"), "breakpoints": [7], "max_hits": "bad", "timeout": "bad"})
    a2 = r2["argv"]
    assert a2[a2.index("--bp") + 1] == "7" and a2[a2.index("--max-hits") + 1] == "10"
    assert "--" not in a2
    r3 = f(h, {"path": str(tmp_path / "t.py"), "max_hits": -5})
    assert r3["argv"][r3["argv"].index("--max-hits") + 1] == "1"


def test_debug_run_nonzero_rc_and_bad_json(tmp_path, monkeypatch):
    (tmp_path / "t.py").write_text("x=1\n")
    f = _core("_debug_run")
    h = _dbg_h(tmp_path)
    (tmp_path / "gama_debug.py").write_text(FAKE_DBG)
    monkeypatch.setenv("FAKE_DBG_RC", "3")
    r = f(h, {"path": str(tmp_path / "t.py")})
    assert r["ok"] is False and r["rc"] == 3
    (tmp_path / "gama_debug.py").write_text("print('not json')\n")
    r = f(h, {"path": str(tmp_path / "t.py")})
    assert r["ok"] is False and r["err"].startswith("debug json parse") and r["rc"] == 0


def test_debug_run_timeout_and_exception(tmp_path):
    (tmp_path / "t.py").write_text("x=1\n")
    (tmp_path / "gama_debug.py").write_text("import time\ntime.sleep(30)\n")
    real_sub = __import__("subprocess")

    class FakeSub:
        TimeoutExpired = real_sub.TimeoutExpired

        @staticmethod
        def run(*a, **k):
            raise real_sub.TimeoutExpired(a[0], k["timeout"])
    h = _dbg_h(tmp_path)
    h.subprocess = FakeSub
    r = _core("_debug_run")(h, {"path": str(tmp_path / "t.py"), "timeout": 1})
    assert r["timeout"] is True and "5s" in r["err"]  # timeout clamped to >= 5

    class BoomSub(FakeSub):
        @staticmethod
        def run(*a, **k):
            raise OSError("nope")
    h.subprocess = BoomSub
    r = _core("_debug_run")(h, {"path": str(tmp_path / "t.py")})
    assert r["ok"] is False and "debug_run: nope" in r["err"]
    with pytest.raises(AttributeError):
        _core("_debug_run")(H(), {})


# ---------------------------------------------------------------- admin_system_data
def test_admin_system_data(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no 'workspace' dir -> git calls fail quietly
    now = time.time()
    provs = [
        {"name": "p1", "model": "m1", "tier": "t", "base": "https://api.example.com/v1", "key": "{env:B145_KEY}"},
        {"name": "p2", "model": "m2", "base": "http://h:1", "key": "placeholder-key", "disabled": True},
        {"name": "p3", "key": "{file:%s}" % (tmp_path / "keyfile")},
        "junk",
    ]
    (tmp_path / "keyfile").write_text("k")
    monkeypatch.setenv("B145_KEY", "v")
    h = H(CONFIG={"model": "cfg"}, DEAD_UNTIL={"p1": now + 100, "p2": now - 5},
          PROVIDERS=provs, _provider_list=lambda k: [], _version=lambda: "9.9", os=os, time=time,
          _BOOT_TS=now - 50)
    r = _core("_admin_system_data")(h)
    assert r["ok"] is True and r["version"] == "9.9" and r["model"] == "cfg"
    assert r["build_sha"] == "" and r["git_head"] == "" and r["git_dirty"] == 0
    assert r["pid"] == os.getpid() and 49 <= r["uptime_s"] <= 60
    assert r["providers_count"] == 3
    p = {x["name"]: x for x in r["providers"]}
    assert p["p1"]["key_configured"] is True and p["p1"]["dead"] is True and p["p1"]["base"] == "api.example.com"
    assert p["p2"]["key_configured"] is False and p["p2"]["enabled"] is False and p["p2"]["dead"] is False
    assert p["p3"]["key_configured"] is True
    assert "key" not in p["p1"]


def test_admin_system_data_defaults_and_errors(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "workspace").mkdir()
    (tmp_path / "workspace" / "gama_harness.py").write_bytes(b"abc")
    h = H(CONFIG={}, DEAD_UNTIL={}, PROVIDERS=None, _provider_list=lambda k: [{"name": "x"}],
          _version=lambda: "v", os=os, time=time)
    r = _core("_admin_system_data")(h)
    assert r["ok"] and r["uptime_s"] is None and r["providers_count"] == 1
    assert r["build_sha"] == "ba7816bf8f01cfea"  # sha256("abc")[:16]
    bad = H(CONFIG={}, DEAD_UNTIL={}, PROVIDERS=[], _provider_list=None, _version=lambda: 1 / 0, os=os, time=time)
    r = _core("_admin_system_data")(bad)
    assert r["ok"] is False and "division" in r["err"]
    with pytest.raises(AttributeError):
        _core("_admin_system_data")(H())


# ---------------------------------------------------------------- admin_panel_data
def _panel_h(**kw):
    base = dict(
        CONFIG={"model": "m"}, DEAD_UNTIL={"a": time.time() + 99, "b": 0}, SESSIONS={"1": 1, "2": 2},
        TOOLS=[1, 2, 3], _approvals_public=lambda it: {"id": it["id"]},
        _approvals_read=lambda: {"items": {}}, _external_profile=lambda: False,
        _health_ident=lambda: {"ident": "x"}, all_tools=lambda: [1],
        job_list=lambda: {"jobs": [], "count": 0}, threading=threading, time=time,
    )
    base.update(kw)
    return H(**base)


def test_admin_panel_basic():
    r = _core("_admin_panel_data")(_panel_h())
    assert r["ok"] is True and r["ident"] == "x"
    assert r["sessions"] == 2 and r["providers_dead"] == 1 and r["uptime_s"] is None
    assert r["stats"]["tools"] == 3 and r["stats"]["service"] == "gama-harness"
    assert r["stats"]["threads"] == r["threads"] >= 1
    assert r["jobs"] == [] and r["approvals_pending"] == []


def test_admin_panel_external_profile_and_boot():
    r = _core("_admin_panel_data")(_panel_h(_external_profile=lambda: True, all_tools=lambda: [1] * 7,
                                            _BOOT_TS=time.time() - 10))
    assert r["stats"]["tools"] == 7 and 9 <= r["uptime_s"] <= 20


def test_admin_panel_jobs_redacted_and_capped():
    jobs = [{"id": i, "args": "secret", "result": "r", "out": "o", "err": "e", "body": "b",
             "prompt": "p", "text": "t", "content": "c", "status": "ok"} for i in range(25)]
    r = _core("_admin_panel_data")(_panel_h(job_list=lambda: {"jobs": jobs + ["str"], "count": 99}))
    assert len(r["jobs"]) == 20
    assert r["jobs"][0] == {"id": 0, "status": "ok"}
    assert r["stats"]["jobs"] == 99
    r = _core("_admin_panel_data")(_panel_h(job_list=lambda: {"jobs": ["s", 3]}))
    assert r["jobs"] == ["s", 3] and r["stats"]["jobs"] == 2


def test_admin_panel_approvals_filtering():
    now = int(time.time())
    items = {
        "a": {"id": "a", "expires": now + 100},
        "b": {"id": "b", "expires": now + 100, "used": True},
        "c": {"id": "c", "expires": now + 100, "approved": True},
        "d": {"id": "d", "expires": now - 1},
        "e": "notdict",
    }
    r = _core("_admin_panel_data")(_panel_h(_approvals_read=lambda: {"items": items}))
    assert r["approvals_pending"] == [{"id": "a"}]


def test_admin_panel_errors_swallowed_and_missing_attr():
    def boom(*a):
        raise RuntimeError("x")
    r = _core("_admin_panel_data")(_panel_h(job_list=boom, _approvals_read=boom, SESSIONS=None, DEAD_UNTIL=None))
    assert r["ok"] and r["jobs"] == [] and r["approvals_pending"] == [] and r["sessions"] == 0
    assert r["providers_dead"] == 0
    with pytest.raises(AttributeError):
        _core("_admin_panel_data")(H())
    with pytest.raises(RuntimeError):
        _core("_admin_panel_data")(_panel_h(_health_ident=boom))  # outside try


# ---------------------------------------------------------------- model_escalate
def _esc_h(runner=None, budget=(0, 10), **kw):
    base = dict(
        _EVID_TEST_CMD_RE=r"pytest|unittest",
        _code_like=lambda t: "code" in str(t),
        _daily_budget_usd=lambda: budget[1],
        _daily_spend=lambda: budget[0],
        _intent_allows=lambda *a, **k: True,
        _re=re,
        log=lambda *a, **k: None,
        os=os, threading=threading,
    )
    if runner is not None:
        base["_RUN_AGENT_CORE"] = runner
    base.update(kw)
    return H(**base)


def _failed_out(**kw):
    o = {"ok": False, "engine": "agent", "note": "unverified_partial",
         "trajectory": [{"tool": "run", "ok": False, "args": {"cmd": "ls"}}]}
    o.update(kw)
    return o


def test_escalate_success(monkeypatch):
    monkeypatch.delenv("GAMA_ESCALATE", raising=False)
    monkeypatch.delenv("GAMA_ESCALATE_MODEL", raising=False)
    seen = {}

    def runner(text, sid=None, max_steps=None, model=None):
        seen.update(text=text, sid=sid, max_steps=max_steps, model=model)
        return {"ok": True, "say": "fixed", "trajectory": [{"tool": "x"}]}
    out = _failed_out()
    r = _core("_model_escalate")(_esc_h(runner), "fix code", "S", 50, "orig", out)
    assert r["escalated"] is True and r["escalated_from"] == "orig" and r["escalated_note"] == "unverified_partial"
    assert seen == {"text": "fix code", "sid": "S-esc", "max_steps": 12, "model": "deepseek/deepseek-flash"}
    assert r["trajectory"] == out["trajectory"] + [{"tool": "x"}]


def test_escalate_env_and_model_overrides(monkeypatch):
    f = _core("_model_escalate")
    out = _failed_out()
    monkeypatch.setenv("GAMA_ESCALATE", "off")
    assert f(_esc_h(lambda *a, **k: {"ok": True}), "code", "s", 5, None, out) is out
    monkeypatch.setenv("GAMA_ESCALATE", "1")
    monkeypatch.setenv("GAMA_ESCALATE_MODEL", "  ")
    assert f(_esc_h(lambda *a, **k: {"ok": True}), "code", "s", 5, None, out) is out
    monkeypatch.setenv("GAMA_ESCALATE_MODEL", "my/model")
    seen = []
    r = f(_esc_h(lambda t, sid=None, max_steps=None, model=None: seen.append((model, max_steps)) or {"ok": True}),
          "code", "s", 0, None, out)
    assert seen == [("my/model", 12)] and r["escalated_from"] == "default"


def test_escalate_skip_conditions(monkeypatch):
    monkeypatch.delenv("GAMA_ESCALATE", raising=False)
    monkeypatch.delenv("GAMA_ESCALATE_MODEL", raising=False)
    f = _core("_model_escalate")
    called = []
    run = lambda *a, **k: called.append(1) or {"ok": True}
    for out in (_failed_out(ok=True), _failed_out(engine="fast"), _failed_out(gate=True), _failed_out(stopped=1),
                _failed_out(timeout=1), _failed_out(note="other"), _failed_out(escalated=True), "notdict", None):
        assert f(_esc_h(run), "code", "s", 5, None, out) is out
    assert f(_esc_h(run), "plain text", "s", 5, None, _failed_out()) is not None
    h = _esc_h(run, _intent_allows=lambda *a, **k: False)
    o = _failed_out()
    assert f(h, "code", "s", 5, None, o) is o
    assert called == []


def test_escalate_failed_test_note_inferred(monkeypatch):
    monkeypatch.delenv("GAMA_ESCALATE", raising=False)
    monkeypatch.delenv("GAMA_ESCALATE_MODEL", raising=False)
    out = {"ok": False, "engine": "code_mode",
           "trajectory": [{"tool": "bash", "ok": False, "args": {"cmd": "python -m pytest -q"}}]}
    r = _core("_model_escalate")(_esc_h(lambda *a, **k: {"ok": True}), "code", "s", 5, "m", out)
    assert r["escalated_note"] == "failed_test"


def test_escalate_budget_skip(monkeypatch):
    monkeypatch.delenv("GAMA_ESCALATE", raising=False)
    monkeypatch.delenv("GAMA_ESCALATE_MODEL", raising=False)
    called = []
    out = _failed_out()
    r = _core("_model_escalate")(_esc_h(lambda *a, **k: called.append(1), budget=(7, 10)), "code", "s", 5, None, out)
    assert r is out and not called


def test_escalate_no_runner_and_bad_runner_results(monkeypatch):
    monkeypatch.delenv("GAMA_ESCALATE", raising=False)
    monkeypatch.delenv("GAMA_ESCALATE_MODEL", raising=False)
    f = _core("_model_escalate")
    out = _failed_out()
    assert f(_esc_h(), "code", "s", 5, None, out) is out  # no _RUN_AGENT_CORE
    assert f(_esc_h(lambda *a, **k: "notdict"), "code", "s", 5, None, out) is out

    def boom(*a, **k):
        raise RuntimeError("x")
    assert f(_esc_h(boom), "code", "s", 5, None, out) is out


def test_escalate_timeout_returns_original(monkeypatch):
    monkeypatch.delenv("GAMA_ESCALATE", raising=False)
    monkeypatch.delenv("GAMA_ESCALATE_MODEL", raising=False)
    monkeypatch.setenv("GAMA_ESCALATE_MAX_S", "0.05")
    ev = threading.Event()

    def slow(*a, **k):
        ev.wait(5)
        return {"ok": True}
    out = _failed_out()
    try:
        assert _core("_model_escalate")(_esc_h(slow), "code", "s", 5, None, out) is out
    finally:
        ev.set()


def test_escalate_bad_timeout_env_and_missing_attr(monkeypatch):
    monkeypatch.delenv("GAMA_ESCALATE", raising=False)
    monkeypatch.delenv("GAMA_ESCALATE_MODEL", raising=False)
    monkeypatch.setenv("GAMA_ESCALATE_MAX_S", "junk")
    r = _core("_model_escalate")(_esc_h(lambda *a, **k: {"ok": True}), "code", "s", 5, None, _failed_out())
    assert r["escalated"] is True
    with pytest.raises(AttributeError):
        _core("_model_escalate")(H(), "t", "s", 1, None, {})


# ---------------------------------------------------------------- multipatch_select
@pytest.fixture
def fake_pm(monkeypatch):
    applied = []
    pm = types.ModuleType("gama_patch_mode")
    pm.plan_block = lambda *a, **k: ""
    pm.parse_blocks = lambda s: []

    def apply_blocks(root, blocks):
        applied.append((root, blocks))
        return (["a.py"], "") if blocks else ([], "empty")
    pm.apply_blocks = apply_blocks
    ip = types.ModuleType("gama_issue_parser")
    ip.tests_from_issue = lambda proj, text, limit=2: []
    monkeypatch.setitem(sys.modules, "gama_patch_mode", pm)
    monkeypatch.setitem(sys.modules, "gama_issue_parser", ip)
    return applied


def _mp_h(logs):
    return H(_repo_py=lambda p: "", json=json, log=lambda *a, **k: logs.append(a), os=os, time=time)


def test_multipatch_single_candidate(tmp_path, fake_pm):
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "a.py").write_text("x = 1\n")
    logs = []
    r = _core("_multipatch_select")(_mp_h(logs), "issue", str(proj), [{"f": 1}], "say", 1)
    assert r["engine"] == "multipatch" and r["_pm_fallback"] is True
    assert r["_multipatch"] == {"n": 1, "passing": 0, "chosen": 0, "tail": ""}
    assert r["ok"] is False and r["steps"] == 1
    assert r["trajectory"][0]["args"]["files"] == ["a.py"]
    assert len(fake_pm) == 2 and fake_pm[1][0] == str(proj)  # trial copy, then real project
    assert fake_pm[0][0] != str(proj)
    assert any("MULTIPATCH_V1" in str(a[0]) for a in logs)
    assert not os.path.exists(fake_pm[0][0])  # temp copy cleaned up


def test_multipatch_no_candidates_applied(tmp_path, fake_pm):
    proj = tmp_path / "p2"
    proj.mkdir()
    logs = []
    assert _core("_multipatch_select")(_mp_h(logs), "t", str(proj), [], "s", 1) is None


def test_multipatch_errors_logged_and_swallowed(tmp_path, fake_pm):
    logs = []
    r = _core("_multipatch_select")(_mp_h(logs), "t", str(tmp_path / "missing"), [1], "s", 1)
    assert r is None
    assert logs and "greska" in logs[-1][0] and logs[-1][1] == "warn"


def test_multipatch_loop_stops_when_no_plan_block(tmp_path, fake_pm):
    proj = tmp_path / "p3"
    proj.mkdir()
    r = _core("_multipatch_select")(_mp_h([]), "t", str(proj), [1], "s", 5)  # plan_block "" -> break, no network
    assert r["_multipatch"]["n"] == 1


def test_multipatch_missing_attr(fake_pm):
    with pytest.raises(AttributeError):
        _core("_multipatch_select")(H(), "t", "/tmp", [], "", 1)
