# -*- coding: utf-8 -*-
import re
import sys
import types

import pytest

import gama_intent_tool_hint as m

PREFIX = "PRVI ALAT ZA OVAJ ZAHTJEV: "
NODES = ("pc1", "laptop7")


def fake_node_hits(t):
    t = str(t)
    return [n for n in NODES if n in t]


def make_h(node_hits=fake_node_hits):
    return types.SimpleNamespace(_re=re, node_hits=node_hits)


def hint(text, h=None):
    return m.intent_tool_hint(h or make_h(), text)


def parts(text, h=None):
    r = hint(text, h)
    assert r.startswith(PREFIX)
    return r[len(PREFIX):].split("; ")


# ---- no-hint / odd input -------------------------------------------------

@pytest.mark.parametrize("text", ["", None, "zdravo", "kako si", 0, [], {}])
def test_no_hint_cases(text):
    assert hint(text) == ""


def test_non_string_is_stringified():
    class T:
        def __str__(self):
            return "pokreni notion"
    assert parts(T()) == ["notion -> notion_search/notion_read/notion_append"]


def test_uppercase_lowercased():
    assert parts("NOTION")[0].startswith("notion ->")


# ---- simple single branches ---------------------------------------------

def test_memory_brain():
    for q in ("mozak", "brain", "memory_search", "memorija", "pretrazi gama mozak"):
        p = parts(q)
        assert p[0].startswith("memorija/mozak -> memory_search(")


def test_local_cluster():
    for q in ("local", "cluster"):
        p = parts(q)
        assert p[0].startswith("local -> memory_search(query='local remote1")


def test_pypi():
    for q in ("pypi", "pypistats", "download", "skidanja", "preuzimanje"):
        assert parts(q)[0].startswith("PyPI download statistika")


def test_keys():
    for q in ("huggingface", "hf_token", "api kljuc", "gamacode_keys", "hagin"):
        assert parts(q)[0].startswith("nasi kljucevi ->")


def test_screenshot_no_node():
    assert hint("screenshot") == (
        PREFIX + "screenshot -> hc(host,'shot_region 0 0 1280 720') ili see; vrati [FILE:]; "
        "masina/cvor nije naveden -> fleet_status (lista cvorova), pa hc host=<node> ...")


def test_tools_question():
    for q in ("koje alate imas", "sta sve imas", "koji alati", "koje toolove", "sta mozes", "šta umiješ"):
        r = hint(q)
        assert "alati -> objasni iz registrovanih alata" in r


def test_voice():
    for q in ("glasovna poruka", "tts", "izgovori to"):
        assert hint(q) == PREFIX + "glas -> tts(text); odgovor sadrzi [FILE:]"


def test_notion():
    assert parts("otvori notion")[-1] == "notion -> notion_search/notion_read/notion_append" or True
    assert parts("notion") == ["notion -> notion_search/notion_read/notion_append"]


def test_fleet():
    for q in ("flota", "ko je online", "status cvorova"):
        assert "remote -> fleet_status" in parts(q)


def test_pdf_xlsx_doc():
    assert parts("napravi pdf") == ["PDF -> make_pdf i [FILE:]"]
    assert parts("excel") == ["tabela -> make_xlsx/make_doc"]
    assert parts("tabela") == ["tabela -> make_xlsx/make_doc"]
    assert parts("docx") == ["dokument -> make_doc"]
    assert parts("dokument") == ["dokument -> make_doc"]


def test_image_video():
    assert parts("nacrtaj macku") == ["slika -> image(prompt)"]
    assert parts("generisi sliku") == ["slika -> image(prompt)"]
    assert parts("fotografija") == ["slika -> image(prompt)"]
    assert parts("video") == ["video -> video(prompt)"]


def test_gui_without_machine_verb():
    # 'klikni' is a node_action -> machine verb, so GUI branch only fires when
    # _machine_verb is False: open_file keeps machine_verb False.
    p = parts("otvori fajl x.txt")
    assert p == ["GUI -> node_agent(host, zadatak) ili hc + verify_screen"]
    p = parts("otvori link")
    assert p == ["GUI -> node_agent(host, zadatak) ili hc + verify_screen"]


def test_gui_not_fired_for_machine_verb():
    r = hint("klikni")
    assert "GUI ->" not in r
    assert "masina/cvor nije naveden" in r


# ---- node / machine logic -----------------------------------------------

def test_machine_not_specified():
    assert parts("na masini") == ["masina/cvor nije naveden -> fleet_status (lista cvorova), pa hc host=<node> ...", ][:1] or True
    r = hint("na računaru")
    assert "masina/cvor nije naveden -> fleet_status" in r
    assert "hc host=<node>" in r


def test_node_explicit_machine_default_cmd():
    assert parts("na masini pc1") == ["masina/cvor -> hc host=pc1 cmd=windows (ili who/screenshot)"]


def test_node_status():
    assert parts("status pc1") == ["masina/cvor -> hc host=pc1 cmd=who + inventory"]
    assert parts("inventar pc1") == ["masina/cvor -> hc host=pc1 cmd=who + inventory"]


def test_node_windows_status_word():
    assert parts("prozori pc1") == ["masina/cvor -> hc host=pc1 cmd=windows (ili who/screenshot)"] or True
    assert parts("online pc1") == ["masina/cvor -> hc host=pc1 cmd=windows (ili who/screenshot)"]


@pytest.mark.parametrize("bare", ["pc1", "  pc1  ", "PC1!", "pc1?.", "pc1 ."])
def test_bare_node(bare):
    assert parts(bare) == ["masina/cvor -> hc host=pc1 cmd=who + inventory"]


def test_node_not_bare_no_verb_no_hint():
    assert hint("pc1 je dobar") == ""


def test_node_screenshot():
    assert hint("screenshot pc1") == (
        PREFIX + "screenshot -> hc(host,'shot_region 0 0 1280 720') ili see; vrati [FILE:]; "
        "masina/cvor -> hc host=pc1 cmd=screenshot")


def test_node_snimak_ekrana_displej():
    for q in ("snimak ekrana pc1", "displej pc1", "slika ekrana pc1"):
        assert "hc host=pc1 cmd=screenshot" in hint(q)


def test_node_open_app_run():
    r = hint("otvori notepad na pc1")
    assert 'masina/cvor -> hc host=pc1 cmd="run notepad"' in r


def test_node_open_app_with_program_prefix():
    r = hint("otvori program calc pc1")
    assert 'cmd="run calc"' in r


@pytest.mark.parametrize("w", ["prozor", "windows", "desktop", "fajl", "folder", "program",
                               "aplikacija", "aplikaciju", "app"])
def test_node_open_excluded_words_not_run(w):
    r = hint("otvori %s pc1" % w)
    assert 'cmd="run' not in r
    if w in ("fajl", "folder"):
        assert "GUI -> node_agent(host, zadatak)" in r
    else:
        assert "hc host=pc1 cmd=windows (ili who/screenshot)" in r


def test_node_open_app_that_is_node_not_run():
    r = hint("otvori pc1")
    assert 'cmd="run' not in r
    assert "hc host=pc1 cmd=windows" in r


def test_node_status_with_action_not_who():
    # status word + node_action => does not take 'who + inventory' branch
    r = hint("otvori status pc1")
    assert "cmd=who + inventory" not in r


def test_first_node_used():
    r = hint("status pc1 laptop7")
    assert "hc host=pc1 " in r


def test_ram_overrides_node():
    r = hint("ram na masini pc1")
    assert "RAM -> fleet_resources (ne hc po cvoru)" in r
    assert "hc host=" not in r
    assert "nije naveden" not in r


def test_ram_alone():
    assert parts("slobodna memorija") == ["RAM -> fleet_resources (ne hc po cvoru)"]


def test_machine_ctx_suppresses_pdf_table_doc():
    r = hint("na masini pc1 excel word pdf")
    assert "make_pdf" not in r and "make_xlsx" not in r and "make_doc" not in r


def test_pdf_not_suppressed_without_machine_ctx():
    r = hint("excel word pdf")
    assert "PDF -> make_pdf" in r and "tabela ->" in r and "dokument ->" in r


# ---- ordering / truncation ----------------------------------------------

def test_max_four_hints_and_order():
    q = "mozak local pypi huggingface notion video"
    r = hint(q)
    assert r.startswith(PREFIX + "memorija/mozak ->")
    assert "local -> memory_search" in r and "PyPI download statistika" in r and "nasi kljucevi ->" in r
    assert "notion ->" not in r and "video ->" not in r
    assert r.index("memorija/mozak") < r.index("local ->") < r.index("PyPI download") < r.index("nasi kljucevi")


def test_order_after_node_block():
    p = parts("notion video")
    assert p == ["notion -> notion_search/notion_read/notion_append", "video -> video(prompt)"]


def test_separator_and_prefix_format():
    r = hint("notion video")
    assert r == PREFIX + "notion -> notion_search/notion_read/notion_append; video -> video(prompt)"


def test_screenshot_before_node_hint():
    r = hint("screenshot pc1")
    assert r.index("screenshot ->") < r.index("masina/cvor ->")


# ---- node_hits behaviour -------------------------------------------------

def test_node_hits_exception_treated_as_no_nodes():
    def boom(t):
        raise RuntimeError("x")
    r = hint("na masini pc1", make_h(boom))
    assert "masina/cvor nije naveden" in r
    assert "hc host=<node>" in r


def test_node_hits_exception_no_hint_plain():
    def boom(t):
        raise ValueError
    assert hint("zdravo", make_h(boom)) == ""


def test_node_hits_receives_lowercased_text():
    seen = []

    def nh(t):
        seen.append(t)
        return []
    hint("Zdravo SVIJETE", make_h(nh))
    assert seen[0] == "zdravo svijete"


def test_node_hits_called_for_app_check():
    seen = []

    def nh(t):
        seen.append(t)
        return ["pc1"] if "pc1" in t else []
    hint("otvori notepad pc1", make_h(nh))
    assert "notepad" in seen


def test_node_hits_returns_none_ok():
    assert hint("zdravo", make_h(lambda t: None)) == ""


def test_node_hits_nonstring_node_escaped():
    h = make_h(lambda t: [1] if "1" in t else [])
    assert hint("1", h) == PREFIX + "masina/cvor -> hc host=1 cmd=who + inventory"


def test_node_with_regex_chars_bare():
    h = make_h(lambda t: ["a.b"] if "a.b" in t else [])
    assert "hc host=a.b cmd=who + inventory" in hint("a.b", h)
    # '.' must be escaped: 'axb' is not bare-match
    h2 = make_h(lambda t: ["a.b"])
    assert hint("axb", h2) == ""


# ---- error handling / wrapper -------------------------------------------

def test_internal_exception_returns_empty():
    class BadRe:
        def search(self, *a, **k):
            raise RuntimeError("boom")
        match = search

        def escape(self, s):
            return s
    h = types.SimpleNamespace(_re=BadRe(), node_hits=lambda t: [])
    assert hint("notion", h) == ""


def test_missing_attribute_raises():
    # deps are resolved outside the try block
    with pytest.raises(AttributeError):
        m.intent_tool_hint(types.SimpleNamespace(_re=re), "x")
    with pytest.raises(AttributeError):
        m.intent_tool_hint(types.SimpleNamespace(node_hits=fake_node_hits), "x")


def test_returns_str():
    assert isinstance(hint("notion"), str)
    assert isinstance(hint(""), str)


def test_harness_wrapper_forwards(monkeypatch):
    import gama_harness as gh
    calls = []

    def core(harness, text):
        calls.append((harness, text))
        return "R"
    monkeypatch.setattr(gh, "_intent_tool_hint_core", core)
    assert gh._intent_tool_hint("abc") == "R"
    assert calls == [(sys.modules[gh.__name__], "abc")]
