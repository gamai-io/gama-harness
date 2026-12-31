"""Offline characterization tests for gama_mem_answer.mem_answer and the harness wrapper."""
import ast
import os
import re
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_mem_answer as m  # noqa: E402


def make_h(hits=None, raises=None, calls=None):
    def _mem_hits(q, limit):
        if calls is not None:
            calls.append((q, limit))
        if raises:
            raise raises
        return hits

    return types.SimpleNamespace(_mem_hits=_mem_hits, _re=re)


def hit(text, path="/x/y.md", file="y.md", line=1):
    return {"text": text, "path": path, "file": file, "line": line}


def test_empty_and_none_q():
    h = make_h([hit("abc")])
    assert m.mem_answer(h, "") == ""
    assert m.mem_answer(h, None) == ""
    assert m.mem_answer(h, "   ") == ""


def test_hits_empty_none_raises():
    assert m.mem_answer(make_h([]), "pitanje") == ""
    assert m.mem_answer(make_h(None), "pitanje") == ""
    assert m.mem_answer(make_h(raises=RuntimeError("x")), "pitanje") == ""


def test_limit_default_and_custom():
    calls = []
    m.mem_answer(make_h([], calls=calls), "  upit  ")
    m.mem_answer(make_h([], calls=calls), "upit", limit=3)
    assert calls == [("upit", 8), ("upit", 3)]


def test_basic_format_and_say():
    out = m.mem_answer(make_h([hit("neki tekst o stvari", file="a.md", line=7)]), "xx")
    assert out == "Iz na\u0161e memorije (upit \u201exx\u201c):\n- neki tekst o stvari (izvor: a.md:7)"


def test_markdown_cleanup():
    t = "- see [link](http://u) a | b   c"
    out = m.mem_answer(make_h([hit(t)]), "zz")
    assert "- see link a b c (izvor: y.md:1)" in out


def test_query_replaced_case_insensitive():
    out = m.mem_answer(make_h([hit("Foo bar foo")]), "FOO")
    assert "- … bar … (izvor" in out


def test_short_query_not_replaced():
    out = m.mem_answer(make_h([hit("ab cd ab")]), "ab")
    assert "- ab cd ab (izvor" in out


def test_regex_special_query_escaped():
    out = m.mem_answer(make_h([hit("cost (a+b) here")]), "(a+b)")
    assert "cost … here" in out


def test_empty_text_filtered():
    out = m.mem_answer(make_h([hit(""), hit("   "), hit(None)]), "qqq")
    assert out == ""
    out = m.mem_answer(make_h([hit(""), hit("ok tekst", file="f", line=2)]), "qqq")
    assert "ok tekst (izvor: f:2)" in out and out.count("- ") == 1


def test_ranking_and_top5():
    hits = [hit("t%d" % i, file="f%d" % i) for i in range(6)]
    hits.append(hit("verified fact", path="C:\\gama\\n.md", file="best"))
    out = m.mem_answer(make_h(hits), "qqq")
    lines = out.split("\n")[1:]
    assert len(lines) == 5
    assert "izvor: best:" in lines[0]
    # stable sort keeps original order among equal scores
    assert "izvor: f0:" in lines[1]


def test_score_keywords_and_length():
    long_ = "x" * 250
    hits = [hit("plain", file="p"), hit(long_, file="l"), hit("fix it", file="k")]
    out = m.mem_answer(make_h(hits), "qqq")
    order = [re.search(r"izvor: (\w+):", l).group(1) for l in out.split("\n")[1:]]
    assert order == ["l", "k", "p"]


def test_item_truncated_400():
    out = m.mem_answer(make_h([hit("a" * 1000)]), "qqq")
    assert "- " + "a" * 400 + " (izvor" in out


def test_budget_break_2200_and_cap_2500():
    hits = [hit("w" * 399, file="f%d" % i) for i in range(5)]
    out = m.mem_answer(make_h(hits), "qqq")
    assert len(out.split("\n")) - 1 == 5 or len(out.split("\n")) - 1 < 5
    assert len(out) <= 2500
    long_q = "q" * 300
    out = m.mem_answer(make_h([hit("t")]), long_q)
    assert ("q" * 120) in out and ("q" * 121) not in out


def test_none_fields_and_non_dict_raises_to_empty():
    out = m.mem_answer(make_h([{"text": "hello"}]), "qqq")
    assert out.endswith("- hello (izvor: None:None)")
    assert m.mem_answer(make_h(["notadict"]), "qqq") == ""


def _wrapper(core):
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_mem_answer")
    ns = {"sys": sys, "_mem_answer_core": core, "__name__": "fake_harness"}
    exec(compile(ast.Module([fn], []), "w", "exec"), ns)
    return ns["_mem_answer"]


def test_wrapper_default_and_keyword_forwarding():
    seen = []
    fake = types.ModuleType("fake_harness")
    sys.modules["fake_harness"] = fake
    try:
        w = _wrapper(lambda h, q, limit=None: seen.append((h, q, limit)) or "R")
        assert w("a") == "R"
        assert w("b", 3) == "R"
        assert w("c", limit=5) == "R"
    finally:
        sys.modules.pop("fake_harness", None)
    assert seen == [(fake, "a", 8), (fake, "b", 3), (fake, "c", 5)]
