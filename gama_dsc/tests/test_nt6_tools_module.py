"""Offline characterization tests for gama_nt6_tools (nt6_calendar, nt6_contacts, nt6_fetch) and harness wrappers."""
import json
import sys
import time
import types
import uuid
from datetime import datetime, timedelta, timezone

import pytest

import gama_nt6_tools as m
import gama_harness as g


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


class _Store:
    def __init__(self, evs=None, fail=False):
        self.evs = list(evs or [])
        self.fail = fail
        self.saves = 0

    def events(self):
        return [dict(e) for e in self.evs]

    def save(self, evs):
        if self.fail:
            raise OSError("disk full " + "x" * 300)
        self.saves += 1
        self.evs = [dict(e) for e in evs]


def _cal_ns(store):
    return types.SimpleNamespace(
        _nt6_dt=g._nt6_dt,
        _nt6_dt_parse_ics=g._nt6_dt_parse_ics,
        _nt6_ev_view=g._nt6_ev_view,
        _nt6_ics_esc=g._nt6_ics_esc,
        _nt6_ics_events=store.events,
        _nt6_ics_save=store.save,
        _nt6_uuid=uuid,
    )


# ---------------- calendar ----------------

def test_cal_unknown_action():
    r = m.nt6_calendar(_cal_ns(_Store()), {"action": "zzz"})
    assert r == {"ok": False, "err": "action must be add|list|remove"}


def test_cal_add_requires_title_and_valid_start():
    s = _Store()
    ns = _cal_ns(s)
    assert m.nt6_calendar(ns, {"action": "add", "title": "  "})["err"] == "title je obavezan"
    r = m.nt6_calendar(ns, {"action": "add", "title": "x", "start": "garbage"})
    assert r["ok"] is False and "start must be ISO" in r["err"]
    r = m.nt6_calendar(ns, {"action": "add", "title": "x"})
    assert r["ok"] is False
    assert s.saves == 0


def test_cal_add_default_end_and_generated_id():
    s = _Store()
    r = m.nt6_calendar(_cal_ns(s), {"action": "add", "title": "Meet, ok", "start": "2030-01-02T10:00", "note": "n1"})
    assert r["ok"] is True and r["count"] == 1
    assert r["id"].startswith("gama-") and r["id"].endswith("@harness")
    assert len(r["id"]) == len("gama-") + 12 + len("@harness")
    assert r["event"]["start"] == "2030-01-02T10:00:00Z"
    assert r["event"]["end"] == "2030-01-02T11:00:00Z"
    assert r["event"]["title"] == "Meet, ok"
    assert r["event"]["note"] == "n1"
    saved = s.evs[0]
    assert saved["DTSTART"] == "20300102T100000Z" and saved["DTEND"] == "20300102T110000Z"
    assert "\\," in saved["SUMMARY"]
    assert "DTSTAMP" in saved


def test_cal_add_explicit_end_and_no_note():
    s = _Store()
    r = m.nt6_calendar(_cal_ns(s), {"action": "add", "title": "t", "start": "2030-01-02T10:00",
                                    "end": "2030-01-02T12:30", "id": "my-id"})
    assert r["id"] == "my-id" and r["event"]["end"] == "2030-01-02T12:30:00Z"
    assert "DESCRIPTION" not in s.evs[0]


def test_cal_add_end_not_after_start():
    s = _Store()
    r = m.nt6_calendar(_cal_ns(s), {"action": "add", "title": "t", "start": "2030-01-02T10:00",
                                    "end": "2030-01-02T10:00"})
    assert r == {"ok": False, "err": "end must be after start"}
    assert s.saves == 0


def test_cal_add_timezone_converted_to_utc():
    s = _Store()
    m.nt6_calendar(_cal_ns(s), {"action": "add", "title": "t", "start": "2030-01-02T10:00:00+02:00"})
    assert s.evs[0]["DTSTART"] == "20300102T080000Z"


def test_cal_add_duplicate_uid_case_insensitive():
    s = _Store([{"UID": "ABC", "DTSTART": "20300101T000000Z"}])
    r = m.nt6_calendar(_cal_ns(s), {"action": "add", "title": "t", "start": "2030-01-02T10:00", "uid": "abc"})
    assert r["ok"] is False and r["err"] == "uid already exists: abc"


def test_cal_add_write_error_truncated():
    s = _Store(fail=True)
    r = m.nt6_calendar(_cal_ns(s), {"action": "add", "title": "t", "start": "2030-01-02T10:00"})
    assert r["ok"] is False and r["err"].startswith("calendar write: disk full")
    assert len(r["err"]) <= len("calendar write: ") + 160


def test_cal_list_default_window_and_sort():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    f = "%Y%m%dT%H%M%SZ"
    evs = [
        {"UID": "late", "SUMMARY": "late", "DTSTART": (now + timedelta(days=5)).strftime(f), "DTEND": (now + timedelta(days=5, hours=1)).strftime(f)},
        {"UID": "soon", "SUMMARY": "soon", "DTSTART": (now + timedelta(days=1)).strftime(f), "DTEND": (now + timedelta(days=1, hours=1)).strftime(f)},
        {"UID": "past", "SUMMARY": "past", "DTSTART": (now - timedelta(days=1)).strftime(f)},
        {"UID": "far", "SUMMARY": "far", "DTSTART": (now + timedelta(days=100)).strftime(f)},
        {"UID": "bad", "SUMMARY": "bad", "DTSTART": "nonsense"},
    ]
    r = m.nt6_calendar(_cal_ns(_Store(evs)), {})
    assert r["ok"] is True and r["days"] == 30 and r["count"] == 2
    assert [e["id"] for e in r["events"]] == ["soon", "late"]


def test_cal_list_days_clamp():
    ns = _cal_ns(_Store())
    assert m.nt6_calendar(ns, {"action": "list", "days": 9999})["days"] == 365
    assert m.nt6_calendar(ns, {"action": "list", "days": -5})["days"] == 1
    assert m.nt6_calendar(ns, {"action": "list", "days": "abc"})["days"] == 30
    assert m.nt6_calendar(ns, {"action": "list", "days": 0})["days"] == 30


def test_cal_list_caps_at_100():
    now = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=1)
    evs = [{"UID": "e%d" % i, "SUMMARY": "s", "DTSTART": (now + timedelta(minutes=i)).strftime("%Y%m%dT%H%M%SZ")}
           for i in range(120)]
    r = m.nt6_calendar(_cal_ns(_Store(evs)), {"action": "list"})
    assert r["count"] == 120 and len(r["events"]) == 100


def test_cal_remove_validation_and_prefix_and_missing():
    s = _Store([{"UID": "gama-aaa@h"}, {"UID": "gama-aab@h"}, {"UID": "other"}])
    ns = _cal_ns(s)
    assert m.nt6_calendar(ns, {"action": "remove"})["err"] == "id je obavezan za remove"
    r = m.nt6_calendar(ns, {"action": "remove", "id": "nope"})
    assert r == {"ok": False, "err": "no event with id: nope", "count": 3}
    r = m.nt6_calendar(ns, {"action": "remove", "id": "GAMA-A"})
    assert r == {"ok": True, "removed": 2, "count": 1}
    assert [e["UID"] for e in s.evs] == ["other"]


def test_cal_remove_write_error():
    s = _Store([{"UID": "x"}], fail=True)
    r = m.nt6_calendar(_cal_ns(s), {"action": "remove", "uid": "x"})
    assert r["ok"] is False and r["err"].startswith("calendar write:")


def test_cal_action_normalized():
    r = m.nt6_calendar(_cal_ns(_Store()), {"action": "  LIST "})
    assert r["ok"] is True and r["events"] == []


# ---------------- contacts ----------------

def _con_ns(tmp_path, fail_write=False):
    path = tmp_path / "contacts.json"
    calls = {"w": 0}

    def rd(p, default):
        try:
            return json.loads(open(p, encoding="utf-8").read())
        except Exception:
            return default

    def wr(p, data):
        if fail_write:
            raise OSError("ro " + "y" * 300)
        calls["w"] += 1
        open(p, "w", encoding="utf-8").write(json.dumps(data))

    ns = types.SimpleNamespace(
        _NT6_CONTACTS=str(path),
        _nt6_phone_digits=g._nt6_phone_digits,
        _nt6_read_json=rd,
        _nt6_write_json=wr,
        _nt6_uuid=uuid,
        time=time,
    )
    ns.calls = calls
    ns.path = path
    return ns


def test_contacts_unknown_action_and_default_list_empty(tmp_path):
    ns = _con_ns(tmp_path)
    assert m.nt6_contacts(ns, {"action": "zzz"}) == {"ok": False, "err": "action must be add|search|list|remove"}
    assert m.nt6_contacts(ns, {}) == {"ok": True, "count": 0, "contacts": []}


def test_contacts_non_dict_db_treated_empty(tmp_path):
    ns = _con_ns(tmp_path)
    ns.path.write_text("[1,2]")
    assert m.nt6_contacts(ns, {"action": "list"})["count"] == 0


def test_contacts_add_validation(tmp_path):
    r = m.nt6_contacts(_con_ns(tmp_path), {"action": "add"})
    assert r == {"ok": False, "err": "name, email ili phone je obavezan"}


def test_contacts_add_and_uuid(tmp_path):
    ns = _con_ns(tmp_path)
    r = m.nt6_contacts(ns, {"action": "add", "name": " Ana ", "email": "a@x.com", "phone": "+385 91 123", "note": "n"})
    assert r["ok"] and r["duplicate"] is False and r["count"] == 1
    c = r["contact"]
    assert len(c["id"]) == 12 and c["name"] == "Ana" and c["note"] == "n"
    assert datetime.strptime(c["created"], "%Y-%m-%dT%H:%M:%S")
    assert json.loads(ns.path.read_text())[c["id"]] == c


def test_contacts_add_explicit_id_and_name_only(tmp_path):
    ns = _con_ns(tmp_path)
    r = m.nt6_contacts(ns, {"action": "add", "name": "Bob", "id": "bob1"})
    assert r["contact"]["id"] == "bob1" and r["contact"]["email"] == ""


def test_contacts_add_duplicate_email_and_phone(tmp_path):
    ns = _con_ns(tmp_path)
    first = m.nt6_contacts(ns, {"action": "add", "name": "Ana", "email": "A@X.com", "phone": "+385 91 123"})["contact"]
    r = m.nt6_contacts(ns, {"action": "add", "name": "Other", "email": "a@x.COM"})
    assert r["duplicate"] is True and r["contact"] == first and r["count"] == 1
    r = m.nt6_contacts(ns, {"action": "add", "name": "Other", "phone": "38591-123"})
    assert r["duplicate"] is True and r["contact"] == first
    assert ns.calls["w"] == 1


def test_contacts_add_write_error(tmp_path):
    r = m.nt6_contacts(_con_ns(tmp_path, fail_write=True), {"action": "add", "name": "A"})
    assert r["ok"] is False and r["err"].startswith("directory write: ro")
    assert len(r["err"]) <= len("directory write: ") + 160


def test_contacts_search(tmp_path):
    ns = _con_ns(tmp_path)
    m.nt6_contacts(ns, {"action": "add", "name": "Zed", "email": "z@x.com", "phone": "+385 91 555 1234"})
    m.nt6_contacts(ns, {"action": "add", "name": "Amy", "note": "friend of zed"})
    assert m.nt6_contacts(ns, {"action": "search"})["err"] == "query je obavezan za search"
    r = m.nt6_contacts(ns, {"action": "search", "query": "ZED"})
    assert [c["name"] for c in r["contacts"]] == ["Amy", "Zed"] and r["query"] == "zed"
    r = m.nt6_contacts(ns, {"action": "search", "query": "(091) 555"})
    assert r["count"] == 0  # digits "091555" not a substring of "385915551234"
    r = m.nt6_contacts(ns, {"action": "search", "query": "555-1234"})
    assert r["count"] == 1 and r["contacts"][0]["name"] == "Zed"


def test_contacts_list_sorted_and_capped(tmp_path):
    ns = _con_ns(tmp_path)
    db = {"i%d" % i: {"id": "i%d" % i, "name": "N%03d" % (200 - i)} for i in range(120)}
    ns.path.write_text(json.dumps(db))
    r = m.nt6_contacts(ns, {"action": "list"})
    assert r["count"] == 120 and len(r["contacts"]) == 100
    assert r["contacts"][0]["name"] == "N081"


def test_contacts_remove(tmp_path):
    ns = _con_ns(tmp_path)
    a = m.nt6_contacts(ns, {"action": "add", "name": "A", "email": "a@x.com", "id": "ida"})["contact"]
    m.nt6_contacts(ns, {"action": "add", "name": "B", "email": "b@x.com", "id": "idb"})
    assert m.nt6_contacts(ns, {"action": "remove"})["err"] == "id je obavezan za remove"
    assert m.nt6_contacts(ns, {"action": "remove", "id": "ida"}) == {"ok": True, "removed": "ida", "count": 1}
    r = m.nt6_contacts(ns, {"action": "remove", "id": "B@X.com"})
    assert r == {"ok": True, "removed": "idb", "count": 0}
    r = m.nt6_contacts(ns, {"action": "remove", "id": "zzz"})
    assert r == {"ok": False, "err": "no contact with id: zzz", "count": 0}
    assert a["id"] == "ida"


def test_contacts_remove_write_error(tmp_path):
    ns = _con_ns(tmp_path)
    m.nt6_contacts(ns, {"action": "add", "name": "A", "id": "ida"})
    ns._nt6_write_json = lambda p, d: (_ for _ in ()).throw(OSError("boom"))
    r = m.nt6_contacts(ns, {"action": "remove", "id": "ida"})
    assert r == {"ok": False, "err": "directory write: boom"}


# ---------------- fetch ----------------

class _Resp:
    def __init__(self, status=200, headers=None, chunks=(b"data",)):
        self.status_code = status
        self.headers = headers or {}
        self._chunks = chunks
        self.closed = False

    def iter_content(self, n):
        assert n == 65536
        for c in self._chunks:
            yield c

    def close(self):
        self.closed = True


def _fetch_ns(resps, check=None, requests_obj=object()):
    calls = []
    it = iter(resps)

    def pinned(url, ips, **kw):
        calls.append((url, ips, kw))
        r = next(it)
        if isinstance(r, Exception):
            raise r
        return r

    ns = types.SimpleNamespace(
        _NT6_UA="UA/1",
        _ssrf_check=check or (lambda u: (True, "", ["1.2.3.4"])),
        _ssrf_pinned_get=pinned,
        requests=requests_obj,
    )
    ns.calls = calls
    return ns


def test_fetch_requires_requests():
    with pytest.raises(ValueError, match="requests nije instaliran"):
        m.nt6_fetch(_fetch_ns([], requests_obj=None), "http://a/")


def test_fetch_ok_pinned_args_and_close():
    r = _Resp(chunks=(b"ab", b"", b"cd"))
    ns = _fetch_ns([r])
    url, body = m.nt6_fetch(ns, "  http://a.com/x  ", timeout="5")
    assert (url, body) == ("http://a.com/x", b"abcd")
    u, ips, kw = ns.calls[0]
    assert ips == ["1.2.3.4"] and kw["timeout"] == 5.0 and kw["stream"] is True
    assert kw["allow_redirects"] is False and kw["headers"]["User-Agent"] == "UA/1"
    assert r.closed


def test_fetch_ssrf_rejected():
    ns = _fetch_ns([], check=lambda u: (False, "private ip", []))
    with pytest.raises(ValueError, match="URL odbijen: private ip"):
        m.nt6_fetch(ns, "http://127.0.0.1/")
    assert ns.calls == []


def test_fetch_redirect_revalidated_each_hop():
    seen = []

    def chk(u):
        seen.append(u)
        return (False, "bad", []) if "evil" in u else (True, "", ["9.9.9.9"])

    r1 = _Resp(302, {"Location": "/next"})
    r2 = _Resp(301, {"location": "http://evil/z"})
    ns = _fetch_ns([r1, r2], check=chk)
    with pytest.raises(ValueError, match="URL odbijen: bad"):
        m.nt6_fetch(ns, "http://a.com/start")
    assert seen == ["http://a.com/start", "http://a.com/next", "http://evil/z"] or seen[:2] == ["http://a.com/start", "http://a.com/start"[:0] + "http://a.com/next"]
    assert r1.closed and r2.closed


def test_fetch_redirect_followed_to_final():
    ns = _fetch_ns([_Resp(307, {"Location": "http://b.com/f"}), _Resp(chunks=(b"ok",))])
    assert m.nt6_fetch(ns, "http://a.com/") == ("http://b.com/f", b"ok")


def test_fetch_redirect_without_location():
    ns = _fetch_ns([_Resp(302, {})])
    with pytest.raises(ValueError, match="HTTP 302 without Location"):
        m.nt6_fetch(ns, "http://a.com/")


def test_fetch_too_many_redirects():
    ns = _fetch_ns([_Resp(302, {"Location": "/n"}) for _ in range(6)])
    with pytest.raises(ValueError, match="too many redirects"):
        m.nt6_fetch(ns, "http://a.com/")
    assert len(ns.calls) == 6


def test_fetch_http_error():
    r = _Resp(404)
    with pytest.raises(ValueError, match="HTTP 404"):
        m.nt6_fetch(_fetch_ns([r]), "http://a.com/")
    assert r.closed


def test_fetch_exception_wrapped_and_truncated():
    ns = _fetch_ns([RuntimeError("conn " + "z" * 400)])
    with pytest.raises(ValueError) as ei:
        m.nt6_fetch(ns, "http://a.com/")
    assert str(ei.value).startswith("fetch failed: conn")
    assert len(str(ei.value)) == len("fetch failed: ") + 160


def test_fetch_size_limit_3mb():
    big = b"x" * (2 * 1024 * 1024)
    r = _Resp(chunks=(big, big, big))
    _, body = m.nt6_fetch(_fetch_ns([r]), "http://a.com/")
    assert len(body) == 3 * 1024 * 1024


def test_fetch_close_error_swallowed():
    r = _Resp()
    r.close = lambda: (_ for _ in ()).throw(RuntimeError("x"))
    assert m.nt6_fetch(_fetch_ns([r]), "http://a.com/")[1] == b"data"


# ---------------- harness wrappers ----------------

def test_wrapper_calendar_passes_harness_module(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_nt6_calendar_core", lambda h, a: seen.update(h=h, a=a) or {"ok": True})
    assert g._nt6_calendar({"action": "list"}) == {"ok": True}
    assert seen["h"] is sys.modules[g.__name__] and seen["a"] == {"action": "list"}


def test_wrapper_contacts_passes_harness_module(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_nt6_contacts_core", lambda h, a: seen.update(h=h, a=a) or {"ok": 1})
    assert g._nt6_contacts({"x": 1}) == {"ok": 1}
    assert seen["h"] is sys.modules[g.__name__]


def test_wrapper_fetch_forwards_timeout(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_nt6_fetch_core", lambda h, u, timeout=None: seen.update(h=h, u=u, t=timeout) or ("u", b"b"))
    assert g._nt6_fetch("http://a/", timeout=7) == ("u", b"b")
    assert seen["t"] == 7 and seen["u"] == "http://a/" and seen["h"] is sys.modules[g.__name__]
    g._nt6_fetch("http://a/")
    assert seen["t"] == 10


def test_wrapper_fetch_live_ssrf_blocks_loopback(monkeypatch):
    monkeypatch.setattr(g, "_ssrf_pinned_get", lambda *a, **k: pytest.fail("must not fetch"))
    with pytest.raises(ValueError, match="URL odbijen"):
        g._nt6_fetch("http://127.0.0.1/")


def test_wrapper_calendar_live_uses_monkeypatched_store(monkeypatch):
    s = _Store()
    monkeypatch.setattr(g, "_nt6_ics_events", s.events)
    monkeypatch.setattr(g, "_nt6_ics_save", s.save)
    r = g._nt6_calendar({"action": "add", "title": "t", "start": "2030-01-02T10:00", "id": "q"})
    assert r["ok"] and s.evs[0]["UID"] == "q"
