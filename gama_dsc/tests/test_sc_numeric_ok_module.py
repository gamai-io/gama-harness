"""Offline characterization tests for gama_sc_numeric_ok.sc_numeric_ok
and the harness wrapper g._sc_numeric_ok."""
import re
import types

import pytest

import gama_sc_numeric_ok as m
import gama_harness as g


class _OS:
    def __init__(self, env=None):
        self.environ = dict(env or {})


def _h(env=None, re_mod=re):
    return types.SimpleNamespace(_re=re_mod, os=_OS(env))


def ok(raw, env=None):
    return m.sc_numeric_ok(_h(env), raw)


@pytest.mark.parametrize("val", ["0", "false", "off", "no", " OFF ", "False", "NO"])
def test_disable_values(val):
    assert ok("20% od 100", {"GAMA_SC_NUMERIC": val}) is False


@pytest.mark.parametrize("val", ["1", "true", "", "yes", "on"])
def test_enable_values(val):
    assert ok("20% od 100", {"GAMA_SC_NUMERIC": val}) is True


def test_default_env_enabled():
    assert ok("20% od 100") is True


@pytest.mark.parametrize("raw", [
    "pdv na 100", "koliki je pdv 100 km", "pdv od 250", "100 sa pdv", "100 bez pdv",
    "100+pdv", "iznos 50 pdv", "pdv na 12,5 eur", "pdv 10 €", "osnovica 100 pdv",
])
def test_pdv_positive(raw):
    assert ok(raw) is True


@pytest.mark.parametrize("raw", [
    "pdv", "sta je pdv", "pdv na ponudu 100", "pdv faktura 100 km", "pdv broj 5",
    "pdv kupac 100 km", "pdv narudzba 100", "pdv sifra 5 km",
])
def test_pdv_negative(raw):
    assert ok(raw) is False


@pytest.mark.parametrize("raw", [
    "20% od 100", "15,5 posto od 200", "10 procenata od 50", "7.5% od 3",
])
def test_percent_positive(raw):
    assert ok(raw) is True


@pytest.mark.parametrize("raw", ["20% od", "postotak od sto", "20 od 100"])
def test_percent_negative(raw):
    assert ok(raw) is False


@pytest.mark.parametrize("raw", [
    "100 eur u km", "50,5 eura na bam", "10 € -> maraka", "5 euro => km",
    "100 km u eur", "20 bam na eura", "30 maraka -> €", "7 marak => euro",
])
def test_exchange_positive(raw):
    assert ok(raw) is True


@pytest.mark.parametrize("raw", ["eur u km", "100 usd u km", "100 eur km", "100 eur u usd"])
def test_exchange_negative(raw):
    assert ok(raw) is False


@pytest.mark.parametrize("raw", [
    "datum", "dan", "dan danas", "danas datum", "koji je datum", "koji je danas datum",
    "koji je danas dan", "koji je dan danas?", "Datum?!", "koji je danas dan.",
])
def test_date_positive(raw):
    assert ok(raw) is True


@pytest.mark.parametrize("raw", ["datum rodjenja", "koji datum", "koji je sutra dan", "dan i noc"])
def test_date_negative(raw):
    assert ok(raw) is False


@pytest.mark.parametrize("raw", [
    "uporedi 20% od 100", "razlika 20% od 100", "objasni 20% od 100",
    "analiziraj 100 eur u km", "dokaži 100 km u eur", "dokazi pdv na 100",
    "korak po korak 20% od 100", "izvedi 20% od 100",
])
def test_agent_keywords_block(raw):
    assert ok(raw) is False


def test_length_cap():
    assert ok("20% od 100" + " " * 200) is True  # stripped -> short
    s120 = "20% od 100" + "x" * 110
    assert len(s120) == 120 and ok(s120) is True
    assert ok(s120 + "x") is False
    assert ok("20% od 100 " + "a" * 200) is False


def test_newline_replaced():
    assert ok("20%\nod 100") is True
    assert ok("20% od\n100") is True


def test_case_insensitive():
    assert ok("20% OD 100") is True
    assert ok("PDV NA 100") is True


@pytest.mark.parametrize("raw", [None, "", "   ", "\n", 0, False])
def test_empty_like_false(raw):
    assert ok(raw) is False


def test_non_string_inputs():
    assert ok(12345) is False
    assert ok(["20% od 100"]) is True  # str(list) contains a matching pattern
    assert ok(b"20% od 100") is True  # str(bytes) contains a matching pattern
    assert ok(b"hello") is False


def test_unicode():
    assert ok("100 € u km") is True
    assert ok("šifra pdv 100 km") is False
    assert ok("čšž ђ 20% od 100") is True
    assert ok("😀" * 10) is False
    assert ok("😀" * 121) is False


def test_regex_error_returns_false():
    class Boom:
        def search(self, *a, **k):
            raise RuntimeError("x")
        fullmatch = search
    assert m.sc_numeric_ok(_h(re_mod=Boom()), "20% od 100") is False


def test_env_error_returns_false():
    class BadEnv:
        class environ:
            @staticmethod
            def get(*a, **k):
                raise OSError("env")
    h = types.SimpleNamespace(_re=re, os=BadEnv())
    assert m.sc_numeric_ok(h, "20% od 100") is False


def test_missing_namespace_attr_raises():
    with pytest.raises(AttributeError):
        m.sc_numeric_ok(types.SimpleNamespace(os=_OS()), "x")
    with pytest.raises(AttributeError):
        m.sc_numeric_ok(types.SimpleNamespace(_re=re), "x")


def test_result_is_bool():
    for raw in ["20% od 100", "foo", None, "pdv", "datum"]:
        assert type(ok(raw)) is bool


def test_wrapper_forwards_live_harness(monkeypatch):
    seen = []

    def fake(h, raw):
        seen.append((h, raw))
        return "sentinel"
    monkeypatch.setattr(g, "_sc_numeric_ok_core", fake)
    assert g._sc_numeric_ok("abc") == "sentinel"
    assert seen[0][0] is g.sys.modules[g.__name__]
    assert seen[0][1] == "abc"


def test_wrapper_real_behaviour(monkeypatch):
    monkeypatch.delenv("GAMA_SC_NUMERIC", raising=False)
    assert g._sc_numeric_ok("20% od 100") is True
    assert g._sc_numeric_ok("neki tekst") is False
    monkeypatch.setenv("GAMA_SC_NUMERIC", "off")
    assert g._sc_numeric_ok("20% od 100") is False
