"""Offline characterization tests for gama_send_mail.send_mail and the
harness wrapper g.send_mail. smtplib.SMTP is always faked; no mail is sent."""
import os as _real_os
import smtplib
import types

import pytest

import gama_harness as g
import gama_send_mail as gsm


class FakeSMTP:
    instances = []
    fail_on = None  # method name that raises

    def __init__(self, host, port, timeout=None):
        self.host, self.port, self.timeout = host, port, timeout
        self.calls = []
        self.sent = []
        FakeSMTP.instances.append(self)
        if FakeSMTP.fail_on == "connect":
            raise OSError("connect refused")

    def _maybe(self, name):
        self.calls.append(name)
        if FakeSMTP.fail_on == name:
            raise smtplib.SMTPException("%s failed" % name)

    def ehlo(self):
        self._maybe("ehlo")

    def starttls(self, context=None):
        self._maybe("starttls")
        self.ctx = context

    def login(self, u, p):
        self._maybe("login")
        self.creds = (u, p)

    def send_message(self, msg):
        self._maybe("send_message")
        self.sent.append(msg)

    def quit(self):
        self._maybe("quit")


@pytest.fixture
def env(monkeypatch):
    FakeSMTP.instances = []
    FakeSMTP.fail_on = None
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    environ = {
        "GAMA_SMTP_HOST": "smtp.test",
        "GAMA_SMTP_PORT": "587",
        "GAMA_SMTP_USER": "user@test",
        "GAMA_SMTP_PASS": "secret",
    }
    h = types.SimpleNamespace(os=types.SimpleNamespace(environ=environ, path=_real_os.path))
    return h, environ


def test_success_shape_and_message(env):
    h, _ = env
    r = gsm.send_mail(h, "a@b.c", "Subj", "Body text")
    assert r == {"ok": True, "to": "a@b.c", "subject": "Subj"}
    s = FakeSMTP.instances[0]
    assert (s.host, s.port, s.timeout) == ("smtp.test", 587, 30)
    assert s.calls == ["ehlo", "starttls", "login", "send_message", "quit"]
    assert s.creds == ("user@test", "secret")
    m = s.sent[0]
    assert m["From"] == "user@test" and m["To"] == "a@b.c" and m["Subject"] == "Subj"
    assert m.get_content().strip() == "Body text"


@pytest.mark.parametrize("body,expected", [(None, ""), ("", ""), (123, "123"), ("héllo ✓", "héllo ✓")])
def test_body_variants(env, body, expected):
    h, _ = env
    assert gsm.send_mail(h, "a@b.c", "s", body)["ok"] is True
    assert FakeSMTP.instances[0].sent[0].get_content().strip() == expected


def test_unicode_subject_and_to(env):
    h, _ = env
    r = gsm.send_mail(h, "a@b.c", "Olá ✓ assunto", "x")
    assert r["ok"] is True and r["subject"] == "Olá ✓ assunto"


def test_multiple_recipients_string(env):
    h, _ = env
    r = gsm.send_mail(h, "a@b.c, d@e.f", "s", "b")
    assert r["ok"] is True and r["to"] == "a@b.c, d@e.f"
    assert FakeSMTP.instances[0].sent[0]["To"] == "a@b.c, d@e.f"


def test_missing_host_config_error(env):
    h, environ = env
    environ["GAMA_SMTP_HOST"] = "  "
    r = gsm.send_mail(h, "a@b.c", "s", "b")
    assert r["ok"] is False and r["err"].startswith("mail: configure GAMA_SMTP_HOST")
    assert FakeSMTP.instances == []


def test_missing_sender_config_error(env):
    h, environ = env
    del environ["GAMA_SMTP_USER"]
    r = gsm.send_mail(h, "a@b.c", "s", "b")
    assert r["ok"] is False and "configure" in r["err"]
    assert FakeSMTP.instances == []


def test_sender_from_env_overrides_user(env):
    h, environ = env
    environ["GAMA_MAIL_FROM"] = " from@test "
    gsm.send_mail(h, "a@b.c", "s", "b")
    assert FakeSMTP.instances[0].sent[0]["From"] == "from@test"


def test_port_25_skips_starttls(env):
    h, environ = env
    environ["GAMA_SMTP_PORT"] = "25"
    gsm.send_mail(h, "a@b.c", "s", "b")
    s = FakeSMTP.instances[0]
    assert s.port == 25 and "starttls" not in s.calls


def test_empty_port_defaults_587(env):
    h, environ = env
    environ["GAMA_SMTP_PORT"] = ""
    gsm.send_mail(h, "a@b.c", "s", "b")
    assert FakeSMTP.instances[0].port == 587


def test_invalid_port_raises_valueerror(env):
    h, environ = env
    environ["GAMA_SMTP_PORT"] = "abc"
    with pytest.raises(ValueError):
        gsm.send_mail(h, "a@b.c", "s", "b")


def test_no_login_without_password(env):
    h, environ = env
    environ["GAMA_SMTP_PASS"] = ""
    gsm.send_mail(h, "a@b.c", "s", "b")
    assert "login" not in FakeSMTP.instances[0].calls


def test_no_login_without_user_but_with_from(env):
    h, environ = env
    environ["GAMA_SMTP_USER"] = ""
    environ["GAMA_MAIL_FROM"] = "f@test"
    r = gsm.send_mail(h, "a@b.c", "s", "b")
    assert r["ok"] is True and "login" not in FakeSMTP.instances[0].calls


@pytest.mark.parametrize("att", [None, [], ()])
def test_no_attachments(env, att):
    h, _ = env
    gsm.send_mail(h, "a@b.c", "s", "b", att)
    assert list(FakeSMTP.instances[0].sent[0].iter_attachments()) == []


def test_attachments_added(env, tmp_path):
    h, _ = env
    p1 = tmp_path / "a.txt"
    p1.write_bytes(b"hello")
    p2 = tmp_path / "ü✓.bin"
    p2.write_bytes(b"\x00\x01")
    r = gsm.send_mail(h, "a@b.c", "s", "b", [str(p1), str(p2)])
    assert r["ok"] is True
    atts = list(FakeSMTP.instances[0].sent[0].iter_attachments())
    assert [a.get_filename() for a in atts] == ["a.txt", "ü✓.bin"]
    assert atts[0].get_content_type() == "application/octet-stream"
    assert atts[0].get_payload(decode=True) == b"hello"
    assert atts[1].get_payload(decode=True) == b"\x00\x01"


def test_missing_attachment_silently_skipped(env, tmp_path):
    h, _ = env
    good = tmp_path / "g.txt"
    good.write_bytes(b"x")
    r = gsm.send_mail(h, "a@b.c", "s", "b", [str(tmp_path / "nope"), str(good), str(tmp_path)])
    assert r["ok"] is True
    atts = list(FakeSMTP.instances[0].sent[0].iter_attachments())
    assert [a.get_filename() for a in atts] == ["g.txt"]


@pytest.mark.parametrize("stage", ["connect", "ehlo", "starttls", "login", "send_message"])
def test_transport_errors_return_err_dict(env, stage):
    h, _ = env
    FakeSMTP.fail_on = stage
    r = gsm.send_mail(h, "a@b.c", "s", "b")
    assert r["ok"] is False and r["err"].startswith("mail: ")
    assert ("connect refused" if stage == "connect" else stage + " failed") in r["err"]


def test_quit_error_reported_as_failure(env):
    h, _ = env
    FakeSMTP.fail_on = "quit"
    r = gsm.send_mail(h, "a@b.c", "s", "b")
    assert r["ok"] is False and "quit failed" in r["err"]


def test_none_subject_and_to_are_forwarded_without_validation(env):
    h, _ = env
    r = gsm.send_mail(h, None, None, "b")
    assert r == {"ok": True, "to": None, "subject": None}
    assert len(FakeSMTP.instances) == 1


def test_result_never_none_or_bool(env):
    h, _ = env
    assert isinstance(gsm.send_mail(h, "a@b.c", "s", "b"), dict)


# ---- harness wrapper ----

def test_wrapper_default_attachments_none(monkeypatch):
    seen = {}

    def fake(harness, to, subject, body, attachments="UNSET"):
        seen.update(harness=harness, to=to, subject=subject, body=body, attachments=attachments)
        return {"ok": True}

    monkeypatch.setattr(g, "send_mail_core", fake)
    assert g.send_mail("t", "s", "b") == {"ok": True}
    assert seen["attachments"] is None
    assert seen["harness"] is g
    assert (seen["to"], seen["subject"], seen["body"]) == ("t", "s", "b")


def test_wrapper_forwards_attachments_and_keywords(monkeypatch):
    seen = {}

    def fake(harness, to, subject, body, attachments=None):
        seen.update(to=to, subject=subject, body=body, attachments=attachments)
        return None

    monkeypatch.setattr(g, "send_mail_core", fake)
    assert g.send_mail(to="t", subject="s", body="b", attachments=["/x"]) is None
    assert seen == {"to": "t", "subject": "s", "body": "b", "attachments": ["/x"]}


def test_wrapper_end_to_end_unconfigured(monkeypatch):
    for k in ("GAMA_SMTP_HOST", "GAMA_MAIL_FROM", "GAMA_SMTP_USER"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    FakeSMTP.instances = []
    r = g.send_mail("a@b.c", "s", "b")
    assert r["ok"] is False and "configure" in r["err"]
    assert FakeSMTP.instances == []
