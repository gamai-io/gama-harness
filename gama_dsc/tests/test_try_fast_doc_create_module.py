"""Offline characterization tests for gama_try_fast_doc_create.try_fast_doc_create and the harness wrapper."""
import os
import re
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_doc_create import try_fast_doc_create  # noqa: E402

Q_PDF = "napravi pdf o klimatskim promjenama"
Q_DOCX = "napravi docx o klimatskim promjenama"
BODY = ("Uvod u temu koja je dovoljno dugacka.\n\nPodnaslov jedan sa dosta teksta ovdje.\n\n"
        "Podnaslov dva sa jos malo teksta ovdje.")


class Env:
    def __init__(self, tmp_path):
        self.tmp = tmp_path
        self.logs = []
        self.llm_calls = []
        self.tool_calls = []
        self.llm_ret = {"message": {"content": BODY}}
        self.llm_exc = None
        self.docx = tmp_path / "out.docx"
        self.docx.write_bytes(b"x" * 10)
        self.pdf = tmp_path / "out.pdf"
        self.pdf.write_bytes(b"y" * 25)
        self.make_doc_ret = {"ok": True, "path": str(self.docx)}
        self.make_pdf_ret = {"ok": True, "path": str(self.pdf)}
        self.tool_exc = {}

    def llm_chat(self, messages, **kw):
        self.llm_calls.append((messages, kw))
        if self.llm_exc:
            raise self.llm_exc
        return self.llm_ret

    def exec_tool(self, name, args):
        self.tool_calls.append((name, args))
        if name in self.tool_exc:
            raise self.tool_exc[name]
        return self.make_doc_ret if name == "make_doc" else self.make_pdf_ret


def make_h(env):
    return types.SimpleNamespace(
        _re=re, _sane_model=lambda m: "sane:" + m, exec_tool=env.exec_tool,
        llm_chat=env.llm_chat, log=env.logs.append, os=os)


def run(env, text=Q_PDF):
    return try_fast_doc_create(make_h(env), text)


# ---------- gates ----------

def test_length_gates(tmp_path):
    env = Env(tmp_path)
    assert run(env, None) is None
    assert run(env, "") is None
    assert run(env, "napravi pd") is None  # < 10
    assert run(env, "napravi pdf o " + "a" * 200) is None  # > 200
    assert env.llm_calls == []


def test_intent_gate(tmp_path):
    env = Env(tmp_path)
    assert run(env, "kako si danas prijatelju") is None
    assert run(env, "napravi tabelu o klimatskim promjenama") is None
    assert run(env, "napravi pdf klimatske promjene") is None  # missing o/za
    assert env.llm_calls == []


def test_blocked_words(tmp_path):
    env = Env(tmp_path)
    for w in ["sql", "baza", "kupca", "cijene", "zalihe", "ponudu", "fakturu", "mail",
              "mejl", "email", "posalji", "pošalji", "excel", "xlsx", "na osnovu", "iz fajla",
              "dodaj", "ubaci u"]:
        assert run(env, "napravi pdf o %s promjenama" % w) is None, w
    assert env.llm_calls == []


# ---------- detection ----------

def test_pdf_kinds_make_pdf(tmp_path):
    for kind in ["pdf", "dokument", "izvjestaj", "izvještaj", "report"]:
        env = Env(tmp_path)
        r = run(env, "napravi %s o klimatskim promjenama" % kind)
        assert r and r["ok"], kind
        assert [c[0] for c in env.tool_calls] == ["make_doc", "make_pdf"], kind


def test_docx_word_no_pdf(tmp_path):
    for kind in ["docx", "word"]:
        env = Env(tmp_path)
        r = run(env, "Napravi mi kratak %s o klimatskim promjenama" % kind)
        assert r and r["ok"], kind
        assert [c[0] for c in env.tool_calls] == ["make_doc"]
        assert "`%s` (10 B)" % env.docx in r["say"]
        assert "DOCX" not in r["say"]


def test_xlsx_not_matched(tmp_path):
    env = Env(tmp_path)
    assert run(env, "napravi xlsx o klimatskim promjenama") is None
    assert env.llm_calls == []


def test_verb_variants_and_trailing_noun(tmp_path):
    env = Env(tmp_path)
    r = run(env, "pripremi pdf izvještaj za klimatske promjene.")
    assert r and env.tool_calls[0][1]["title"] == "Klimatske promjene"


# ---------- LLM ----------

def test_llm_call_shape(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_DOC_MODEL", raising=False)
    env = Env(tmp_path)
    run(env)
    msgs, kw = env.llm_calls[0]
    assert msgs[0]["role"] == "system" and msgs[1] == {"role": "user", "content": "Tema: klimatskim promjenama"}
    assert kw == {"tools": None, "timeout": 60, "temperature": 0.4, "model": "sane:deepseek/deepseek-flash"}


def test_llm_model_env(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_DOC_MODEL", "x/y")
    env = Env(tmp_path)
    run(env)
    assert env.llm_calls[0][1]["model"] == "sane:x/y"


def test_llm_empty_or_short(tmp_path):
    for ret in [None, {}, {"message": None}, {"message": {"content": None}},
                {"message": {"content": "kratko"}}, {"message": {"content": " " * 200}}]:
        env = Env(tmp_path)
        env.llm_ret = ret
        assert run(env) is None
        assert env.tool_calls == []
        assert env.logs == []


def test_llm_exception_logged(tmp_path):
    env = Env(tmp_path)
    env.llm_exc = RuntimeError("boom")
    assert run(env) is None
    assert env.logs == ["DOC_CREATE_FAST_V1 greska: boom"]


# ---------- tools ----------

def test_make_doc_args_and_paras(tmp_path):
    env = Env(tmp_path)
    env.llm_ret = {"message": {"content": "\n\n".join("Paragraf broj %d i jos teksta." % i for i in range(20))}}
    r = run(env)
    name, args = env.tool_calls[0]
    assert name == "make_doc" and args["kind"] == "docx"
    assert args["title"] == "Klimatskim promjenama"
    assert len(args["paras"]) == 12
    assert "**Paragrafa:** 12" in r["say"]


def test_title_truncated(tmp_path):
    env = Env(tmp_path)
    run(env, "napravi pdf o " + "a" * 100)
    assert env.tool_calls[0][1]["title"] == "A" + "a" * 79


def test_make_doc_path_keys(tmp_path):
    for key in ["file", "out"]:
        env = Env(tmp_path)
        env.make_doc_ret = {key: str(env.docx)}
        assert run(env, Q_DOCX)["ok"]


def test_make_doc_failures(tmp_path):
    for ret in [None, {}, {"path": ""}, {"path": str(tmp_path / "missing.docx")}, {"path": str(tmp_path)}]:
        env = Env(tmp_path)
        env.make_doc_ret = ret
        assert run(env) is None
        assert [c[0] for c in env.tool_calls] == ["make_doc"]


def test_make_doc_exception(tmp_path):
    env = Env(tmp_path)
    env.tool_exc["make_doc"] = ValueError("bad")
    assert run(env) is None
    assert env.logs == ["DOC_CREATE_FAST_V1 greska: bad"]


def test_pdf_success_shape(tmp_path):
    env = Env(tmp_path)
    r = run(env)
    assert env.tool_calls[1] == ("make_pdf", {"docx": str(env.docx)})
    assert r["ok"] and r["engine"] == "doc" and r["fastpath"] == "doc_create"
    assert r["steps"] == 2 and r["verified"] is True
    assert "`%s` (25 B)" % env.pdf in r["say"]
    assert "**Naslov:** Klimatskim promjenama" in r["say"]
    assert "**Paragrafa:** 3" in r["say"]
    assert "- **DOCX:** `%s`" % env.docx in r["say"]
    assert r["trajectory"] == [
        {"tool": "make_doc", "args": {"title": "Klimatskim promjenama"}, "ok": True},
        {"tool": "make_pdf", "args": {"docx": str(env.docx)}, "ok": True}]
    assert env.logs == ["DOC_CREATE_FAST_V1: %s (25 B) pdf=True" % env.pdf]


def test_pdf_failure_falls_back_to_docx(tmp_path):
    for ret in [None, {}, {"path": str(tmp_path / "nope.pdf")}]:
        env = Env(tmp_path)
        env.make_pdf_ret = ret
        r = run(env)
        assert "`%s` (10 B)" % env.docx in r["say"]
        if ret and ret.get("path"):
            assert "- **DOCX:**" in r["say"]
        else:
            assert "DOCX" not in r["say"]
        assert len(r["trajectory"]) == (2 if ret and ret.get("path") else 1)
        assert env.logs[0].endswith("(10 B) pdf=%s" % bool(ret and ret.get("path")))


def test_pdf_missing_file_trajectory_includes_pdf(tmp_path):
    env = Env(tmp_path)
    env.make_pdf_ret = {"path": str(tmp_path / "nope.pdf")}
    r = run(env)
    assert [t["tool"] for t in r["trajectory"]] == ["make_doc", "make_pdf"]


def test_pdf_file_key(tmp_path):
    env = Env(tmp_path)
    env.make_pdf_ret = {"file": str(env.pdf)}
    assert "(25 B)" in run(env)["say"]


def test_make_pdf_exception(tmp_path):
    env = Env(tmp_path)
    env.tool_exc["make_pdf"] = OSError("nopdf")
    assert run(env) is None
    assert env.logs == ["DOC_CREATE_FAST_V1 greska: nopdf"]


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_doc_create import try_fast_doc_create as try_fast_doc_create_core" in src
    assert ("def try_fast_doc_create(text):\n"
            "    return try_fast_doc_create_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding(tmp_path):
    env = Env(tmp_path)
    h = make_h(env)
    mod = types.ModuleType("fake_harness_doc_create")
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_doc_create_core = try_fast_doc_create
    exec("def try_fast_doc_create(text):\n"
         "    return try_fast_doc_create_core(sys.modules[__name__], text)\n", mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_doc_create(Q_DOCX)
        assert r["fastpath"] == "doc_create" and r["ok"]
        assert env.tool_calls[0][0] == "make_doc"
        assert mod.try_fast_doc_create("zdravo svijete") is None
    finally:
        sys.modules.pop(mod.__name__, None)
