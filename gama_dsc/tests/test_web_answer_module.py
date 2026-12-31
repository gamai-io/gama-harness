"""Offline characterization tests for gama_web_answer.web_answer and the harness wrapper."""
import os
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_web_answer import web_answer  # noqa: E402


class FakeReq:
    def __init__(self, items=None, boom=False):
        self.items, self.boom, self.calls = items or [], boom, []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        if self.boom:
            raise RuntimeError("net")
        items = self.items
        return types.SimpleNamespace(json=lambda: {"query": {"search": items}})


def make_h(results=None, llm=None, pages=None, pdfs=None, req="default", search=None):
    h = types.SimpleNamespace()
    h.searches = []
    h.llm_calls = []
    h._re = re
    h.os = os
    h._folda = lambda s: str(s).lower()
    h.requests = FakeReq() if req == "default" else req
    pages = pages if pages is not None else {}
    pdfs = pdfs if pdfs is not None else {}

    def fp(u, limit=0):
        v = pages.get(u, "")
        if isinstance(v, Exception):
            raise v
        return v

    def fpdf(u, limit=0):
        v = pdfs.get(u, "")
        if isinstance(v, Exception):
            raise v
        return v

    h._fetch_page_text, h._fetch_pdf_text = fp, fpdf

    def ws(q, n=10):
        h.searches.append(q)
        if search is not None:
            return search(q, n)
        return {"ok": True, "results": list(results or [])}

    h.web_search = ws

    def lc(msgs, timeout=None):
        h.llm_calls.append((msgs, timeout))
        if isinstance(llm, Exception):
            raise llm
        if callable(llm):
            return llm(msgs)
        return llm if llm is not None else {"ok": False}

    h.llm_chat = lc
    return h


R1 = {"title": "Laptop cijene", "url": "https://shop.ba/laptop", "snippet": "snip1"}
R2 = {"title": "Spec PDF", "url": "https://docs.ba/spec.pdf", "snippet": "snip2"}


def OK(s):
    return {"ok": True, "message": {"content": s}}


class TestWebAnswer(unittest.TestCase):
    def test_requests_missing_returns_none(self):
        h = make_h(req=None)
        self.assertIsNone(web_answer(h, "q"))
        self.assertEqual(h.searches, [])

    def test_empty_query_no_results_none(self):
        for q in ("", None, "   "):
            h = make_h(results=[])
            self.assertIsNone(web_answer(h, q))
            # llm_chat is still invoked once for the single fallback variant, then None returned (no sources)
            self.assertEqual(len(h.llm_calls), 1)
            self.assertIn("Izvori (stranica: 0, PDF: 0)", h.llm_calls[0][0][1]["content"])

    def test_no_results_even_if_llm_ok(self):
        h = make_h(results=[], llm=OK("x http://a"))
        self.assertIsNone(web_answer(h, "laptop"))

    def test_search_failure_and_exception_tolerated(self):
        h = make_h(search=lambda q, n: {"ok": False})
        self.assertIsNone(web_answer(h, "laptop"))

        def bad(q, n):
            raise RuntimeError("x")
        self.assertIsNone(web_answer(make_h(search=bad), "laptop"))

    def test_search_path_with_page_fetch_success(self):
        h = make_h([R1], llm=OK("Cijena 1000 KM (https://shop.ba/laptop)"),
                   pages={R1["url"]: "page text"})
        r = web_answer(h, "laptop")
        self.assertTrue(r["ok"])
        self.assertEqual(r["engine"], "web")
        self.assertEqual(r["steps"], 1)
        self.assertEqual(r["say"], "Cijena 1000 KM (https://shop.ba/laptop)")
        self.assertEqual(r["sources"], [{"title": "Laptop cijene", "url": R1["url"]}])
        self.assertEqual(r["via"], "multi/1 od 1 rund")
        self.assertEqual(r["trajectory"][0]["args"], {"q": "laptop", "variants": ["laptop"]})
        self.assertEqual(h.searches, ["laptop"])

    def test_llm_prompt_contents_and_timeout(self):
        h = make_h([R1, R2], llm=OK("a http://x"), pages={R1["url"]: "BODYTEXT"}, pdfs={R2["url"]: "PDFBODY"})
        web_answer(h, "laptop")
        msgs, to = h.llm_calls[0]
        self.assertEqual(to, 90)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("GAMA", msgs[0]["content"])
        u = msgs[1]["content"]
        self.assertIn("Pitanje: laptop", u)
        self.assertIn("stranica: 1, PDF: 1", u)
        self.assertIn("BODYTEXT", u)
        self.assertIn("### [PDF] Spec PDF (https://docs.ba/spec.pdf)\nPDFBODY", u)
        self.assertIn("- Laptop cijene: snip1", u)

    def test_pdf_url_uses_pdf_fetcher_with_limit(self):
        h = make_h([R2])
        seen = {}

        def fpdf(u, limit=0):
            seen["pdf"] = (u, limit)
            return "T"

        def fpage(u, limit=0):
            seen["page"] = u
            return "P"
        h._fetch_pdf_text, h._fetch_page_text = fpdf, fpage
        h.llm_chat = lambda m, timeout=None: OK("ok http://z")
        web_answer(h, "spec")
        self.assertEqual(seen["pdf"], (R2["url"], 6000))
        self.assertNotIn("page", seen)

    def test_page_fetch_limit_3500(self):
        h = make_h([R1])
        seen = []
        h._fetch_page_text = lambda u, limit=0: seen.append(limit) or "P"
        h.llm_chat = lambda m, timeout=None: OK("ok http://z")
        web_answer(h, "laptop")
        self.assertEqual(seen, [3500])

    def test_fetch_exception_swallowed(self):
        h = make_h([R1], llm=OK("odgovor http://q"), pages={R1["url"]: RuntimeError("x")})
        self.assertTrue(web_answer(h, "laptop")["ok"])

    def test_max_pages_env(self):
        res = [{"title": "t%d" % i, "url": "https://d%d.ba/p" % i, "snippet": "s"} for i in range(6)]
        fetched = []
        h = make_h(res, llm=OK("a http://z"))
        h._fetch_page_text = lambda u, limit=0: fetched.append(u) or "txt"
        with mock.patch.dict(os.environ, {"GAMA_WEB_MAXPAGES": "2"}):
            web_answer(h, "t")
        self.assertEqual(len(fetched), 2)

    def test_dedupe_by_domain_and_skip_non_http(self):
        res = [R1, {"title": "dup", "url": "https://shop.ba/other", "snippet": ""},
               {"title": "bad", "url": "ftp://x.ba/a", "snippet": ""}, {"title": "n", "url": "", "snippet": ""}]
        r = web_answer(make_h(res, llm=OK("a http://z")), "laptop")
        self.assertEqual([s["url"] for s in r["sources"]], [R1["url"]])

    def test_llm_failure_falls_back_to_snippets_with_sources(self):
        for llm in ({"ok": False}, RuntimeError("boom"), OK("   ")):
            h = make_h([R1], llm=llm)
            r = web_answer(h, "laptop")
            self.assertTrue(r["say"].startswith("- Laptop cijene: snip1"))
            self.assertIn("Izvori:", r["say"])
            self.assertIn("https://shop.ba/laptop", r["say"])

    def test_citation_appended_only_when_no_http(self):
        r = web_answer(make_h([R1], llm=OK("bez linka"), pages={R1["url"]: "x"}), "laptop")
        self.assertTrue(r["say"].startswith("bez linka\n\nIzvori:\n"))
        self.assertTrue(r["say"].endswith("- Laptop cijene - https://shop.ba/laptop"))
        r2 = web_answer(make_h([R1], llm=OK("ima http://l"), pages={R1["url"]: "x"}), "laptop")
        self.assertNotIn("Izvori:", r2["say"])

    def test_context_truncated_to_12000(self):
        h = make_h([R1], llm=OK("a http://z"), pages={R1["url"]: "x" * 50000})
        web_answer(h, "laptop")
        user = h.llm_calls[0][0][1]["content"]
        ctx = user.split("PDF: 0):\n", 1)[1]
        self.assertEqual(len(ctx), 12000)

    def test_sources_capped_at_10_snippet_fallback_at_8(self):
        res = [{"title": "t%d" % i, "url": "https://d%d.ba/p" % i, "snippet": "s%d" % i} for i in range(15)]
        r = web_answer(make_h(res, llm={"ok": False}), "q")
        self.assertEqual(len(r["sources"]), 10)
        body = r["say"].split("\n\nIzvori:")[0]
        self.assertEqual(len(body.split("\n")), 8)

    def test_refusal_triggers_next_variant_and_best_kept(self):
        answers = iter([OK("Nemam dovoljno podataka"), OK("Konkretno http://a http://b dugacak odgovor")])
        h = make_h([R1], llm=lambda m: next(answers), pages={R1["url"]: "x"})
        r = web_answer(h, "Da li laptop sa cijenama?")
        self.assertEqual(r["steps"], 2)
        self.assertIn("Konkretno", r["say"])
        self.assertEqual(len(h.searches), 2)
        self.assertEqual(r["trajectory"][0]["args"]["variants"][0], "Da li laptop sa cijenama?")

    def test_all_refusals_returns_best_refusal(self):
        h = make_h([R1], llm=OK("cannot answer http://a"), pages={R1["url"]: "x"})
        r = web_answer(h, "Da li laptop sa cijenama?")
        self.assertEqual(r["steps"], len(r["trajectory"][0]["args"]["variants"]))
        self.assertIn("cannot", r["say"])

    def test_variants_strip_prefixes(self):
        h = make_h([R1], llm={"ok": False})
        q = "na internetu istrazi koje su cijene laptopa sa izvorima"
        r = web_answer(h, q)
        v = r["trajectory"][0]["args"]["variants"]
        self.assertLessEqual(len(v), 3)
        self.assertEqual(v[0], q)
        self.assertEqual(v[1], "cijene laptopa")

    def test_wikipedia_called_first_round_only_and_merged(self):
        wiki = [{"title": "Sarajevo grad", "snippet": "<b>x</b> opis"}]
        req = FakeReq(wiki)
        h = make_h([], req=req, llm={"ok": False})
        r = web_answer(h, "Da li Sarajevo sa izvorima")
        self.assertEqual(len(req.calls), 1)
        self.assertEqual(req.calls[0][1]["srsearch"], "Da li Sarajevo sa izvorima")
        self.assertEqual(r["sources"][0]["url"], "https://bs.wikipedia.org/wiki/Sarajevo_grad")
        self.assertIn("- Sarajevo grad: x opis", r["say"])

    def test_wikipedia_exception_ignored(self):
        h = make_h([R1], req=FakeReq(boom=True), llm=OK("a http://z"))
        self.assertTrue(web_answer(h, "laptop")["ok"])

    def test_url_query_is_treated_as_plain_search_query(self):
        h = make_h([R1], llm=OK("a http://z"))
        web_answer(h, "https://example.com/doc.pdf")
        self.assertEqual(h.searches[0], "https://example.com/doc.pdf")

    def test_missing_harness_attr_raises(self):
        h = make_h([R1])
        del h.llm_chat
        with self.assertRaises(AttributeError):
            web_answer(h, "q")


class TestWrapper(unittest.TestCase):
    def test_wrapper_source_delegates_with_module_namespace(self):
        src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
        self.assertIn("from gama_web_answer import web_answer as _web_answer_core", src)
        self.assertRegex(src, r"def _web_answer\(q\):\n    return _web_answer_core\(sys\.modules\[__name__\], q\)")

    def test_wrapper_delegation_behaviour(self):
        calls = []
        mod = types.ModuleType("fake_h_web_answer")
        mod.sys = sys
        mod._web_answer_core = lambda h, q: calls.append((h, q)) or "R"
        exec("def _web_answer(q):\n    return _web_answer_core(sys.modules[__name__], q)\n", mod.__dict__)
        sys.modules[mod.__name__] = mod
        try:
            self.assertEqual(mod._web_answer("hi"), "R")
            self.assertIs(calls[0][0], mod)
            self.assertEqual(calls[0][1], "hi")
        finally:
            sys.modules.pop(mod.__name__, None)


if __name__ == "__main__":
    unittest.main()
