"""Batch 151: behavior tests for gama_core.web.handler_methods using fakes (no gama_harness, no network)."""
import importlib
import io
import json
import types
import urllib.parse
from email.message import Message

M = importlib.import_module("gama_core.web.handler_methods")
X = M._ExtractedHarnessHandlerMethods


def _hdrs(**kw):
    m = Message()
    for k, v in kw.items():
        m[k.replace("_", "-")] = v
    return m


def _hdrs_list(pairs):
    m = Message()
    for k, v in pairs:
        m[k] = v
    return m


def _harness(config=None, env=None, oidc=False, eph=None):
    calls = []

    def http_json(self, code, obj, headers=None):
        calls.append((code, obj, headers))
        return None

    h = types.SimpleNamespace(
        CONFIG=config or {},
        os=types.SimpleNamespace(environ=env if env is not None else {}),
        urllib=urllib,
        json=json,
        _http_json=http_json,
        _hmac_eq=lambda a, b: a == b,
        _eph_token=lambda t: (eph or {}).get(t),
        _oidc_token_ok=lambda t, s: oidc,
        _route_scope=lambda p, c: "read",
    )
    h.calls = calls
    return h


class FakeSelf:
    def __init__(self, h, headers=None, client="127.0.0.1", body=b"", path="/x", command="GET"):
        self._h = h
        self.headers = headers if headers is not None else Message()
        self.client_address = (client, 1234)
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.path = path
        self.command = command
        self.sent = []
        self.close_connection = False

    def send_response(self, c):
        self.sent.append(("resp", c))

    def send_header(self, k, v):
        self.sent.append(("hdr", k, v))

    def end_headers(self):
        self.sent.append(("end",))

    def _bearer_token(self):
        return X._bearer_token(self._h, self)

    def _loopback_host_ok(self):
        return X._loopback_host_ok(self._h, self)

    def _read_body(self, max_bytes=None):
        return X._read_body(self._h, self, max_bytes)


def test_handle_super_calls_base_class_and_releases_sem():
    class _Sem:
        def __init__(self): self.n = 0; self.acq = []
        def acquire(self, timeout=None): self.n += 1; self.acq.append(timeout); return True
        def release(self): self.n -= 1
    class Base:
        def handle(self): return "BASE_HANDLE"
    class H(Base):
        pass
    h = _harness()
    h.HarnessHandler = H
    h._HANDLER_REJECTED = [0]
    h._HANDLER_SEM = _Sem()
    h._LONG_STREAM_SEM = _Sem()
    s = H(); s.path = "/x"; s.close_connection = False
    assert X.handle(h, s) == "BASE_HANDLE"
    assert h._HANDLER_SEM.n == 0 and h._HANDLER_SEM.acq == [20]
    assert h._LONG_STREAM_SEM.n == 0


def test_method_not_allowed():
    h = _harness()
    s = FakeSelf(h, command="PUT")
    X._method_not_allowed(h, s)
    code, obj, hdrs = h.calls[0]
    assert code == 405 and obj["method"] == "PUT" and obj["ok"] is False
    assert hdrs["Allow"] == "GET, POST" and s.close_connection is True


def test_bearer_token():
    h = _harness()
    assert X._bearer_token(h, FakeSelf(h, _hdrs(Authorization="Bearer  abc "))) == "abc"
    assert X._bearer_token(h, FakeSelf(h, _hdrs(Authorization="bearer t"))) == "t"
    assert X._bearer_token(h, FakeSelf(h, _hdrs(Authorization="Basic abc"))) == ""
    assert X._bearer_token(h, FakeSelf(h)) == ""


def test_loopback_host_ok():
    h = _harness(config={"host": "Example.org"}, env={"GAMA_HOST": "0.0.0.0"})

    def ok(host):
        return X._loopback_host_ok(h, FakeSelf(h, _hdrs(Host=host)))

    assert X._loopback_host_ok(h, FakeSelf(h)) is True  # no Host header
    assert ok("localhost:8080") and ok("127.0.0.1") and ok("[::1]:80")
    assert ok("example.org:443")  # configured host
    assert not ok("evil.com")
    assert not ok("0.0.0.0.evil.com")


def test_is_loopback_client():
    h = _harness()
    assert X._is_loopback_client(h, FakeSelf(h, client="127.0.0.1")) is True
    assert X._is_loopback_client(h, FakeSelf(h, client="::1")) is True
    assert X._is_loopback_client(h, FakeSelf(h, client="10.0.0.1")) is False
    assert X._is_loopback_client(h, FakeSelf(h, _hdrs(X_Forwarded_For="1.2.3.4"))) is False


def test_private_client():
    h = _harness()

    def pc(ip):
        return X._private_client(h, FakeSelf(h, client=ip))

    assert pc("127.0.0.1") and pc("192.168.1.5") and pc("10.1.2.3") and pc("100.64.0.1")
    assert not pc("8.8.8.8")
    assert not pc("not-an-ip")


def test_body_dict_or_400():
    h = _harness()
    s = FakeSelf(h)
    s._read_body = lambda max_bytes=None: {"a": 1}
    assert X._body_dict_or_400(h, s) == {"a": 1}
    s._read_body = lambda max_bytes=None: None
    assert X._body_dict_or_400(h, s) is None and h.calls == []
    s._read_body = lambda max_bytes=None: [1]
    assert X._body_dict_or_400(h, s) is None
    assert h.calls[0][0] == 400


def test_read_body_ok_empty_null_invalid():
    h = _harness()
    body = b'{"k": "v"}'
    s = FakeSelf(h, _hdrs(Content_Length=str(len(body))), body=body)
    assert X._read_body(h, s) == {"k": "v"}
    assert FakeSelf(h)._read_body() == {}
    s = FakeSelf(h, _hdrs(Content_Length="4"), body=b"null")
    assert X._read_body(h, s) == {}
    s = FakeSelf(h, _hdrs(Content_Length="3"), body=b"{{{")
    assert X._read_body(h, s) is None
    assert h.calls[-1][0] == 400


def test_read_body_too_large_413():
    h = _harness()
    s = FakeSelf(h, _hdrs(Content_Length="100"), body=b"x" * 100)
    assert X._read_body(h, s, max_bytes=10) is None
    assert ("resp", 413) in s.sent and s.close_connection is True
    out = json.loads(s.wfile.getvalue())
    assert out["err"] == "body too large" and out["max_bytes"] == 10
    assert s.rfile.tell() == 0  # body not consumed
    s = FakeSelf(h, _hdrs(Content_Length=str(2 * 1024 * 1024 + 1)))
    assert X._read_body(h, s) is None and ("resp", 413) in s.sent


def test_read_body_rejects_te_and_dup_cl():
    h = _harness()
    s = FakeSelf(h, _hdrs(Transfer_Encoding="chunked"))
    assert X._read_body(h, s) is None and ("resp", 411) in s.sent and s.close_connection
    s = FakeSelf(h, _hdrs_list([("Content-Length", "1"), ("Content-Length", "2")]), body=b"{}")
    assert X._read_body(h, s) is None and ("resp", 400) in s.sent and s.close_connection


def test_auth_ok_single_token():
    h = _harness(config={"token": "sekret", "token_old": "old"})

    def au(**kw):
        return X._auth_ok(h, FakeSelf(h, _hdrs(**kw), client="10.0.0.2"))

    assert au(X_Token="sekret")
    assert au(Authorization="Bearer sekret")
    assert au(X_Token="old")
    assert not au(X_Token="wrong")
    assert not X._auth_ok(h, FakeSelf(h, client="10.0.0.2"))


def test_auth_ok_no_token_configured_and_oidc():
    h = _harness(config={})
    assert not X._auth_ok(h, FakeSelf(h, _hdrs(X_Token="a")))
    h = _harness(config={}, oidc=True)
    assert X._auth_ok(h, FakeSelf(h, _hdrs(X_Token="a")))
    assert not X._auth_ok(h, FakeSelf(h))


def test_auth_ok_loopback_bypass_and_ephemeral():
    h = _harness(config={"token": "t"}, env={"GAMA_REQUIRE_TOKEN_LOOPBACK": "0"})
    assert X._auth_ok(h, FakeSelf(h))  # loopback, no token required
    assert not X._auth_ok(h, FakeSelf(h, _hdrs(X_Forwarded_For="1.1.1.1")))  # proxied
    h = _harness(config={"token": "t"}, eph={"e1": {"scopes": ["read"]}, "e2": {"scopes": ["admin"]}})
    assert X._auth_ok(h, FakeSelf(h, _hdrs(X_Token="e1"), client="10.0.0.2"))
    assert not X._auth_ok(h, FakeSelf(h, _hdrs(X_Token="e2"), client="10.0.0.2"))
