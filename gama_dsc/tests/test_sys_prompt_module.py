"""Offline characterization tests for gama_sys_prompt.sys_prompt and harness wrapper g._sys_prompt."""
import contextvars
import os
import re
import sys
import types

import pytest

import gama_sys_prompt as mod


class FakeLang:
    def __init__(self, lang="bs", boom=False):
        self.lang, self.boom, self.calls = lang, boom, []

    def detect(self, t, sid=""):
        self.calls.append((t, sid))
        if self.boom:
            raise RuntimeError("x")
        return {"lang": self.lang}

    def lock(self, lg):
        return "LANGUAGE_LOCK[%s]" % lg


class FakePlan:
    def __init__(self, res=None, boom=False):
        self.res, self.boom, self.calls = res, boom, []

    def classify(self, t, sid=""):
        self.calls.append((t, sid))
        if self.boom:
            raise RuntimeError("x")
        return self.res


def _ns(tmp_path, external=False, user="", sid=None, base="BASE", ws="", logs=None):
    live = contextvars.ContextVar("sid", default="")
    if sid is not None:
        live.set(sid)
    logs = logs if logs is not None else []

    def _ensure(t, s):
        logs.append(("ensure", t, s))
        return ws

    ns = types.SimpleNamespace(
        OPENCODE_TOOL_FIRST_V1="\nTOOLFIRST",
        PRODUCT_SYSTEM_PROMPT="PRODUCT",
        SYSTEM_PROMPT="SYSTEM",
        _CUR_SID_V=live,
        _GAMA_AGENTS_DIR=str(tmp_path / "agents"),
        _app_workspace_ensure=_ensure,
        _cur_user=lambda: user,
        _external_profile=lambda: external,
        _re=re,
        _sys_prompt_base=lambda: base,
        _system_state_block=lambda: "\nSTATE",
        os=os,
    )
    ns.logs = logs
    return ns


@pytest.fixture
def fakes(monkeypatch):
    lang, plan = FakeLang(), FakePlan()
    monkeypatch.setitem(sys.modules, "gama_lang", lang)
    monkeypatch.setitem(sys.modules, "gama_turnplan", plan)
    monkeypatch.chdir(os.getcwd() if False else os.getcwd())
    return lang, plan


@pytest.fixture(autouse=True)
def _cwd(tmp_path, monkeypatch):
    # relative "workspace/.agents/memory/gama" must resolve inside tmp
    monkeypatch.chdir(tmp_path)


def test_fallback_and_tail_read_live_globals_in_order(tmp_path, fakes):
    ns = _ns(tmp_path)

    def base():
        ns.SYSTEM_PROMPT = "LIVE_SYS"
        raise RuntimeError("x")

    def state():
        ns.OPENCODE_TOOL_FIRST_V1 = "\nLIVE_TOOL"
        return "\nSTATE"
    ns._sys_prompt_base = base
    ns._system_state_block = state
    out = mod.sys_prompt(ns)
    assert out.startswith("LIVE_SYS\n") and out.endswith("\nSTATE\nLIVE_TOOL")


def test_external_profile(tmp_path, fakes):
    ns = _ns(tmp_path, external=True, base="B")
    out = mod.sys_prompt(ns)
    assert out == ("B\nAlways respond in the user's language (use English if the user's language is unclear)."
                   "\nSTATE\nTOOLFIRST")
    assert fakes[0].calls == []


def test_external_base_error_uses_product(tmp_path, fakes):
    ns = _ns(tmp_path, external=True)
    ns._sys_prompt_base = lambda: (_ for _ in ()).throw(RuntimeError("x"))
    assert mod.sys_prompt(ns).startswith("PRODUCT\nAlways respond")


def test_internal_base_error_uses_system(tmp_path, fakes):
    ns = _ns(tmp_path)
    ns._sys_prompt_base = lambda: (_ for _ in ()).throw(RuntimeError("x"))
    assert mod.sys_prompt(ns) == "SYSTEM\nLANGUAGE_LOCK[bs]\nSTATE\nTOOLFIRST"


def test_basic_lang_lock_and_sid(tmp_path, fakes):
    ns = _ns(tmp_path, user="zdravo", sid="s1")
    out = mod.sys_prompt(ns)
    assert out == "BASE\nLANGUAGE_LOCK[bs]\nSTATE\nTOOLFIRST"
    assert fakes[0].calls == [("zdravo", "s1")]


def test_lang_value_used_and_empty_defaults_bs(tmp_path, monkeypatch, fakes):
    monkeypatch.setitem(sys.modules, "gama_lang", FakeLang("en"))
    assert "LANGUAGE_LOCK[en]" in mod.sys_prompt(_ns(tmp_path, user="hi"))
    monkeypatch.setitem(sys.modules, "gama_lang", FakeLang(""))
    assert "LANGUAGE_LOCK[bs]" in mod.sys_prompt(_ns(tmp_path, user="hi"))


def test_cur_user_and_sid_errors_tolerated(tmp_path, fakes):
    ns = _ns(tmp_path)
    ns._cur_user = lambda: (_ for _ in ()).throw(RuntimeError("x"))
    ns._CUR_SID_V = None
    assert mod.sys_prompt(ns) == "BASE\nLANGUAGE_LOCK[bs]\nSTATE\nTOOLFIRST"
    assert fakes[0].calls == [("", "")]


def test_cur_user_none(tmp_path, fakes):
    ns = _ns(tmp_path)
    ns._cur_user = lambda: None
    mod.sys_prompt(ns)
    assert fakes[0].calls == [("", "")]


def test_lang_failure_skips_lock_and_rest(tmp_path, monkeypatch, fakes):
    monkeypatch.setitem(sys.modules, "gama_lang", FakeLang(boom=True))
    assert mod.sys_prompt(_ns(tmp_path, user="x")) == "BASE\nSTATE\nTOOLFIRST"


def test_app_workspace_hint(tmp_path, monkeypatch, fakes):
    plan = FakePlan({"allow_write": True, "artifact": "app"})
    monkeypatch.setitem(sys.modules, "gama_turnplan", plan)
    ns = _ns(tmp_path, user="build app", sid="s2", ws="/tmp/app1")
    out = mod.sys_prompt(ns)
    assert "\nAPP_WORKSPACE: Work ONLY inside `/tmp/app1` (create the app files there; never write into workspace). " in out
    assert out.endswith("report exact paths and output.\nSTATE\nTOOLFIRST")
    assert ns.logs == [("ensure", "build app", "s2")]
    assert plan.calls == [("build app", "s2")]


@pytest.mark.parametrize("res", [
    {"allow_write": False, "artifact": "app"},
    {"allow_write": True, "artifact": "doc"},
    {"allow_write": True},
    None,
])
def test_no_hint_when_not_app(tmp_path, monkeypatch, fakes, res):
    monkeypatch.setitem(sys.modules, "gama_turnplan", FakePlan(res))
    ns = _ns(tmp_path, user="u", ws="/w")
    assert "APP_WORKSPACE" not in mod.sys_prompt(ns)
    assert ns.logs == []


def test_empty_user_skips_classify(tmp_path, fakes):
    ns = _ns(tmp_path)
    mod.sys_prompt(ns)
    assert fakes[1].calls == []


def test_empty_workspace_no_hint(tmp_path, monkeypatch, fakes):
    monkeypatch.setitem(sys.modules, "gama_turnplan", FakePlan({"allow_write": True, "artifact": "app"}))
    ns = _ns(tmp_path, user="u", ws="")
    assert "APP_WORKSPACE" not in mod.sys_prompt(ns)
    assert len(ns.logs) == 1


def test_turnplan_error_swallowed(tmp_path, monkeypatch, fakes):
    monkeypatch.setitem(sys.modules, "gama_turnplan", FakePlan(boom=True))
    assert mod.sys_prompt(_ns(tmp_path, user="u")) == "BASE\nLANGUAGE_LOCK[bs]\nSTATE\nTOOLFIRST"


def test_workspace_ensure_error_swallowed(tmp_path, monkeypatch, fakes):
    monkeypatch.setitem(sys.modules, "gama_turnplan", FakePlan({"allow_write": True, "artifact": "app"}))
    ns = _ns(tmp_path, user="u")

    def boom(t, s):
        raise RuntimeError("x")
    ns._app_workspace_ensure = boom
    assert mod.sys_prompt(ns) == "BASE\nLANGUAGE_LOCK[bs]\nSTATE\nTOOLFIRST"


def _mem(tmp_path, root, name, text, mtime=None):
    d = tmp_path / root
    d.mkdir(parents=True, exist_ok=True)
    p = d / name
    p.write_text(text, encoding="utf-8")
    if mtime:
        os.utime(p, (mtime, mtime))
    return p


def test_profile_memory_injected_from_both_roots(tmp_path, fakes):
    _mem(tmp_path, "workspace/.agents/memory/gama", "korisnik-a.md",
         "# head\n---\ntags: x\n- [a] [b] Zovem se Pero [GAMA-MEM sha256:abc123]\nirrelevant line here\nshort\n")
    _mem(tmp_path, "agents/memory/gama", "moji-projekti.md", "Radim u firmi Acme\nprojektu Foo ide dobro\n")
    _mem(tmp_path, "agents/memory/gama", "other.md", "Radim u nigdje\n")
    out = mod.sys_prompt(_ns(tmp_path, user="u"))
    assert "\nTRAJNE CINJENICE O KORISNIKU (PROFILE_MEMORY_V1; koristi ih bez ponovnog trazenja):\n" in out
    assert "- Zovem se Pero" in out
    assert "GAMA-MEM" not in out
    assert "- Radim u firmi Acme" in out
    assert "- projektu Foo ide dobro" in out
    assert "irrelevant" not in out and "nigdje" not in out
    assert out.endswith("\nSTATE\nTOOLFIRST")


def test_profile_memory_dedupe_and_cap_and_truncate(tmp_path, fakes):
    lines = "\n".join("korisnik: cinjenica broj %d" % i for i in range(12))
    _mem(tmp_path, "workspace/.agents/memory/gama", "korisnik-x.md",
         "korisnik: dup\nkorisnik: dup\n" + lines + "\nkorisnik: " + "z" * 400 + "\n")
    out = mod.sys_prompt(_ns(tmp_path, user="u"))
    block = out.split("koristi ih bez ponovnog trazenja):\n")[1].split("\nSTATE")[0].split("\n")
    assert len(block) == 8
    assert block[0] == "- korisnik: dup"
    assert block.count("- korisnik: dup") == 1


def test_profile_memory_truncates_240(tmp_path, fakes):
    _mem(tmp_path, "workspace/.agents/memory/gama", "korisnik-x.md", "korisnik: " + "z" * 400 + "\n")
    out = mod.sys_prompt(_ns(tmp_path, user="u"))
    line = out.split("trazenja):\n")[1].split("\nSTATE")[0]
    assert line == "- " + ("korisnik: " + "z" * 400)[:240]


def test_profile_memory_preferenc_pattern(tmp_path, fakes):
    _mem(tmp_path, "workspace/.agents/memory/gama", "moje-preferencije.md", "korisnik: voli kavu\n")
    assert "- korisnik: voli kavu" in mod.sys_prompt(_ns(tmp_path, user="u"))


def test_no_memory_files_no_block(tmp_path, fakes):
    assert "TRAJNE" not in mod.sys_prompt(_ns(tmp_path, user="u"))


def test_memory_regex_case_insensitive(tmp_path, fakes):
    _mem(tmp_path, "workspace/.agents/memory/gama", "korisnik-x.md", "RADIM U Firmi\nnoise only\n")
    assert "- RADIM U Firmi" in mod.sys_prompt(_ns(tmp_path, user="u"))


def test_memory_only_eight_newest_files(tmp_path, fakes):
    for i in range(10):
        _mem(tmp_path, "workspace/.agents/memory/gama", "korisnik-%d.md" % i,
             "korisnik: fact%d\n" % i, mtime=1000 + i)
    out = mod.sys_prompt(_ns(tmp_path, user="u"))
    block = out.split("trazenja):\n")[1].split("\nSTATE")[0].split("\n")
    assert block == ["- korisnik: fact%d" % i for i in (9, 8, 7, 6, 5, 4, 3, 2)]


def test_memory_error_swallowed(tmp_path, monkeypatch, fakes):
    _mem(tmp_path, "workspace/.agents/memory/gama", "korisnik-x.md", "korisnik: a long fact\n")
    ns = _ns(tmp_path, user="u")
    ns._re = None  # re.sub fails -> block skipped
    out = mod.sys_prompt(ns)
    assert "TRAJNE" not in out and out.endswith("\nSTATE\nTOOLFIRST")


def test_agents_dir_used_for_memory(tmp_path, fakes):
    ns = _ns(tmp_path, user="u")
    ns._GAMA_AGENTS_DIR = str(tmp_path / "custom")
    _mem(tmp_path, "custom/memory/gama", "korisnik-c.md", "korisnik: iz custom\n")
    assert "- korisnik: iz custom" in mod.sys_prompt(ns)


def test_wrapper_forwards(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(h):
        seen["h"] = h
        return "FAKE"
    monkeypatch.setattr(g, "_sys_prompt_core", fake)
    assert g._sys_prompt() == "FAKE"
    assert seen["h"] is g
