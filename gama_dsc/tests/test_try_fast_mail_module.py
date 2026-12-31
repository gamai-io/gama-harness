"""Offline characterization tests for gama_try_fast_mail.try_fast_mail (no network)."""
import json
import os
import re
import sys
import types
import unicodedata

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_try_fast_mail import try_fast_mail  # noqa: E402


def _fold(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


class FakeIMAP:
    instances = []
    headers = {}  # id(bytes) -> raw header bytes or Exception
    all_ids = b""
    connect_error = None
    login_error = None
    search_error = None
    logout_error = None

    def __init__(self, host, port, timeout=None):
        if FakeIMAP.connect_error:
            raise FakeIMAP.connect_error
        self.host, self.port, self.timeout = host, port, timeout
        self.calls = []
        self.logged_out = False
        FakeIMAP.instances.append(self)

    def login(self, u, p):
        self.calls.append(("login", u, p))
        if FakeIMAP.login_error:
            raise FakeIMAP.login_error

    def select(self, box, readonly=False):
        self.calls.append(("select", box, readonly))

    def search(self, charset, crit):
        self.calls.append(("search", charset, crit))
        if FakeIMAP.search_error:
            raise FakeIMAP.search_error
        return "OK", [FakeIMAP.all_ids]

    def fetch(self, i, spec):
        self.calls.append(("fetch", i, spec))
        v = FakeIMAP.headers[i]
        if isinstance(v, Exception):
            raise v
        return "OK", [(b"1 (BODY...)", v)]

    def logout(self):
        self.logged_out = True
        if FakeIMAP.logout_error:
            raise FakeIMAP.logout_error


def hdr(date="Mon, 1 Jan 2026 10:00:00 +0000", frm="a@b.com", subj="Hello"):
    return ("Date: %s\r\nFrom: %s\r\nSubject: %s\r\n\r\n" % (date, frm, subj)).encode()


@pytest.fixture
def env(tmp_path, monkeypatch):
    FakeIMAP.instances = []
    FakeIMAP.headers = {}
    FakeIMAP.all_ids = b""
    FakeIMAP.connect_error = FakeIMAP.login_error = FakeIMAP.search_error = FakeIMAP.logout_error = None
    fake_imap = types.ModuleType("imaplib")
    fake_imap.IMAP4_SSL = FakeIMAP
    monkeypatch.setitem(sys.modules, "imaplib", fake_imap)
    monkeypatch.delenv("GAMA_MAIL_ACCOUNTS", raising=False)
    logs = []
    h = types.SimpleNamespace(
        WORKDIR=str(tmp_path),
        _biz_fp_allowed=lambda: True,
        _folda=_fold,
        _otp_mask=lambda s: s,
        _re=re,
        json=json,
        log=logs.append,
        os=os,
    )
    h.logs = logs
    h.tmp = tmp_path
    return h


def write_accounts(h, accounts=None, path=None):
    if accounts is None:
        accounts = [{"id": "default", "email": "me@x.com", "app_password": "pw",
                     "imap": {"host": "imap.x.com", "port": 993}}]
    p = path or (h.tmp / "shared" / "mail_accounts.json")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"accounts": accounts}), encoding="utf-8")
    return p


def test_biz_gate_blocks(env):
    env._biz_fp_allowed = lambda: False
    write_accounts(env)
    assert try_fast_mail(env, "zadnjih 3 maila") is None
    assert FakeIMAP.instances == []


@pytest.mark.parametrize("text", [None, "", "hello world", "prikazi nesto", "inbox", "last mails"])
def test_no_intent_returns_none(env, text):
    write_accounts(env)
    assert try_fast_mail(env, text) is None
    assert FakeIMAP.instances == []


@pytest.mark.parametrize("text", [
    "napisi follow-up za zadnjih 3 mailova",
    "nacrtaj odgovor, last 2 mails",
    "pripremi zadnjih 5 mail",
])
def test_draft_words_skip(env, text):
    write_accounts(env)
    assert try_fast_mail(env, text) is None
    assert FakeIMAP.instances == []


def test_draft_with_inbox_override_proceeds(env):
    write_accounts(env)
    FakeIMAP.all_ids = b"1"
    FakeIMAP.headers = {b"1": hdr()}
    r = try_fast_mail(env, "pripremi pregled: pretrazi mail, zadnjih 1 mail")
    assert r and r["ok"]


def test_at_sign_returns_none(env):
    write_accounts(env)
    assert try_fast_mail(env, "zadnjih 3 mailova from bob@x.com") is None
    assert FakeIMAP.instances == []


def test_last_n_success_shape_order_and_imap_calls(env):
    write_accounts(env)
    FakeIMAP.all_ids = b"1 2 3 4"
    FakeIMAP.headers = {
        b"2": hdr(subj="two"), b"3": hdr(subj="three"), b"4": hdr(subj="four"),
    }
    r = try_fast_mail(env, "zadnjih 3 mailova")
    assert r["ok"] is True and r["steps"] == 1 and r["fastpath"] == "mail"
    lines = r["say"].split("\n")
    assert lines[0] == "Zadnjih 3 mailova (me@x.com):"
    assert [l.rsplit("| ", 1)[1] for l in lines[1:]] == ["four", "three", "two"]
    assert lines[1].startswith("- Mon, 1 Jan 2026 10:00:00 ")
    m = FakeIMAP.instances[0]
    assert (m.host, m.port, m.timeout) == ("imap.x.com", 993, 12)
    assert m.calls[0] == ("login", "me@x.com", "pw")
    assert m.calls[1] == ("select", "INBOX", True)
    assert m.calls[2] == ("search", None, "ALL")
    assert m.logged_out


def test_english_last_and_default_n(env):
    write_accounts(env)
    FakeIMAP.all_ids = b" ".join(str(i).encode() for i in range(1, 9))
    FakeIMAP.headers = {str(i).encode(): hdr(subj="s%d" % i) for i in range(1, 9)}
    r = try_fast_mail(env, "last 2 emails")
    assert r["say"].startswith("Zadnjih 2 mailova")
    r = try_fast_mail(env, "prikazi inbox")
    assert r["say"].startswith("Zadnjih 5 mailova")


def test_n_clamped(env):
    write_accounts(env)
    FakeIMAP.all_ids = b" ".join(str(i).encode() for i in range(1, 31))
    FakeIMAP.headers = {str(i).encode(): hdr() for i in range(1, 31)}
    r = try_fast_mail(env, "zadnjih 99 mailova")
    assert r["say"].startswith("Zadnjih 20 mailova")
    # 0 -> 1
    r = try_fast_mail(env, "zadnjih 0 mailova")
    assert r["say"].startswith("Zadnjih 1 mailova")


def test_empty_mailbox(env):
    write_accounts(env)
    FakeIMAP.all_ids = b""
    r = try_fast_mail(env, "zadnjih 3 mailova")
    assert r == {"ok": True, "say": "No emails in mailbox me@x.com.", "steps": 1, "fastpath": "mail"}


def test_fetch_errors_skipped_all_fail_gives_empty(env):
    write_accounts(env)
    FakeIMAP.all_ids = b"1 2"
    FakeIMAP.headers = {b"1": OSError("boom"), b"2": hdr(subj="ok")}
    r = try_fast_mail(env, "zadnjih 2 mailova")
    assert r["say"].startswith("Zadnjih 1 mailova")
    FakeIMAP.headers = {b"1": OSError("x"), b"2": OSError("y")}
    r = try_fast_mail(env, "zadnjih 2 mailova")
    assert r["say"].startswith("No emails in mailbox")


def test_logout_error_ignored(env):
    write_accounts(env)
    FakeIMAP.all_ids = b"1"
    FakeIMAP.headers = {b"1": hdr()}
    FakeIMAP.logout_error = RuntimeError("x")
    assert try_fast_mail(env, "zadnjih 1 mail")["ok"] is True


def test_header_decoding_and_truncation(env):
    write_accounts(env)
    FakeIMAP.all_ids = b"1"
    FakeIMAP.headers = {b"1": hdr(
        frm="=?utf-8?B?xIdhxIc=?= <" + "x" * 60 + "@b.com>",
        subj="=?utf-8?q?=C5=A1=C4=87?= " + "y" * 100)}
    r = try_fast_mail(env, "zadnjih 1 mail")
    row = r["say"].split("\n")[1]
    date, frm, subj = [p.strip() for p in row[2:].split("|")]
    assert frm.startswith("ćać") and len(frm) <= 38
    assert subj.startswith("šć yyy") and len(subj) == 70


def test_missing_headers_empty_fields(env):
    write_accounts(env)
    FakeIMAP.all_ids = b"1"
    FakeIMAP.headers = {b"1": b"X-Other: 1\r\n\r\n"}
    r = try_fast_mail(env, "zadnjih 1 mail")
    assert r["say"].split("\n")[1] == "-  |  | "


def test_otp_mask_applied_to_say_only_on_rows(env):
    write_accounts(env)
    seen = []
    env._otp_mask = lambda s: (seen.append(s), "MASKED")[1]
    FakeIMAP.all_ids = b"1"
    FakeIMAP.headers = {b"1": hdr(subj="code 123456")}
    r = try_fast_mail(env, "zadnjih 1 mail")
    assert r["say"] == "MASKED"
    assert "code 123456" in seen[0]
    # empty mailbox path is not masked
    FakeIMAP.all_ids = b""
    r = try_fast_mail(env, "zadnjih 1 mail")
    assert r["say"].startswith("No emails")


def test_env_accounts_path_override(env, monkeypatch):
    p = write_accounts(env, path=env.tmp / "alt.json")
    monkeypatch.setenv("GAMA_MAIL_ACCOUNTS", str(p))
    FakeIMAP.all_ids = b"1"
    FakeIMAP.headers = {b"1": hdr()}
    assert try_fast_mail(env, "zadnjih 1 mail")["ok"]


def test_password_fallback_and_default_host_port(env):
    write_accounts(env, [{"id": "default", "email": "m@x.com", "password": "p2"}])
    FakeIMAP.all_ids = b"1"
    FakeIMAP.headers = {b"1": hdr()}
    assert try_fast_mail(env, "zadnjih 1 mail")["ok"]
    m = FakeIMAP.instances[0]
    assert (m.host, m.port) == ("example.com", 993)
    assert m.calls[0] == ("login", "m@x.com", "p2")


@pytest.mark.parametrize("accounts", [
    [],
    [{"id": "other", "email": "o@x.com", "app_password": "p"}],
    [{"id": "default", "email": "o@x.com"}],
])
def test_config_none_paths(env, accounts):
    write_accounts(env, accounts)
    assert try_fast_mail(env, "zadnjih 1 mail") is None
    assert FakeIMAP.instances == []


def test_missing_and_bad_config_logs_and_none(env):
    assert try_fast_mail(env, "zadnjih 1 mail") is None
    assert env.logs and env.logs[-1].startswith("try_fast_mail greska: ")
    p = env.tmp / "shared"
    p.mkdir()
    (p / "mail_accounts.json").write_text("{not json", encoding="utf-8")
    assert try_fast_mail(env, "zadnjih 1 mail") is None
    assert len(env.logs) == 2


@pytest.mark.parametrize("attr,exc", [
    ("connect_error", TimeoutError("timed out")),
    ("connect_error", OSError("refused")),
    ("login_error", RuntimeError("AUTHENTICATIONFAILED")),
    ("search_error", RuntimeError("search bad")),
])
def test_imap_errors_log_and_none(env, attr, exc):
    write_accounts(env)
    FakeIMAP.all_ids = b"1"
    FakeIMAP.headers = {b"1": hdr()}
    setattr(FakeIMAP, attr, exc)
    assert try_fast_mail(env, "zadnjih 1 mail") is None
    assert env.logs[-1] == "try_fast_mail greska: %s" % str(exc)


def test_error_log_truncated_to_120(env):
    write_accounts(env)
    FakeIMAP.connect_error = OSError("z" * 500)
    try_fast_mail(env, "zadnjih 1 mail")
    assert env.logs[-1] == "try_fast_mail greska: " + "z" * 120


def test_wrapper_forwards_harness_source():
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    assert "from gama_try_fast_mail import try_fast_mail as try_fast_mail_core" in src
    assert re.search(
        r"def try_fast_mail\(text\):\n\s+return try_fast_mail_core\(sys\.modules\[__name__\], text\)", src)
