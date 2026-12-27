"""OpenCode 2.6.7 MCP OAuth refresh fixes (bez vanjske mreze)."""
import json
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import gama_mcp_oauth as mo  # noqa: E402


def _tok(n, **kw):
    d = {"has_access_token": True, "access_token": "at-%s" % n, "refresh_token": "rt-%s" % n,
         "token_type": "Bearer", "scope": "read", "expires_at": time.time() + 3600,
         "obtained_at": time.time()}
    d.update(kw)
    return d


class OAuthRefreshTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp(prefix="gama-oauth-test-")
        self.reg = os.path.join(self.tmp, "servers.json")
        self.store = os.path.join(self.tmp, "tokens.json")
        with open(self.reg, "w", encoding="utf-8") as fh:
            json.dump({"servers": {"srv": {"oauth": {
                "authorization_endpoint": "https://id.example.com/authorize",
                "token_endpoint": "https://id.example.com/token",
                "client_id": "cid", "scopes": ["read", "write"],
                "redirect_uri": "http://127.0.0.1:9/cb"}}}}, fh)

    def _put(self, tok, pending=None):
        doc = mo._empty_store()
        doc["tokens"]["srv"] = tok
        if pending:
            doc["pending"]["srv"] = pending
        mo._save_store(self.store, doc)

    def test_oauth_error_attrs(self):
        e = mo.OAuthError("x", error="invalid_scope", error_description="d", status=400)
        self.assertEqual((e.error, e.error_description, e.status, e.code), ("invalid_scope", "d", 400, "invalid_scope"))

    def test_invalid_scope_retry_refresh(self):
        self._put(_tok(1, expires_at=time.time() - 10))
        calls = []

        def fake(cfg, form):
            calls.append(dict(form))
            if "scope" in form:
                raise mo.OAuthError("bad", error="invalid_scope", status=400)
            return _tok(2)
        with mock.patch.object(mo, "_token_request", fake):
            mo.refresh("srv", path=self.reg, store=self.store)
        self.assertEqual(len(calls), 2)
        self.assertIn("scope", calls[0])
        self.assertNotIn("scope", calls[1])
        self.assertEqual(mo._load_store(self.store)["tokens"]["srv"]["access_token"], "at-2")

    def test_invalid_scope_retry_complete(self):
        pend = {"state": "S", "verifier": "v", "redirect_uri": "http://127.0.0.1:9/cb",
                "expires_at": time.time() + 100}
        self._put(_tok(1), pending=pend)
        forms = []

        def fake(cfg, form):
            forms.append(dict(form))
            if "scope" in form:
                raise mo.OAuthError("bad", error="invalid_scope")
            return _tok(3)
        with mock.patch.object(mo, "_token_request", fake):
            mo.complete("srv", "code1", "S", path=self.reg, store=self.store)
        self.assertEqual(len(forms), 2)
        self.assertNotIn("scope", forms[1])

    def test_other_errors_not_retried(self):
        calls = []

        def fake(cfg, form):
            calls.append(1)
            raise mo.OAuthError("bad", error="invalid_grant", status=400)
        with mock.patch.object(mo, "_token_request", fake):
            with self.assertRaises(mo.OAuthError) as cm:
                mo._token_request_retry_scope({}, {"scope": "a", "grant_type": "x"})
        self.assertEqual(len(calls), 1)
        self.assertEqual(cm.exception.error, "invalid_grant")

    def test_http_error_fields_parsed(self):
        srv = mo.MockOAuthServer().start()
        try:
            cfg = {"token_url": srv.base + "/token", "client_id": "c", "token_auth_method": "none"}
            with self.assertRaises(mo.OAuthError) as cm:
                mo._token_request(cfg, {"grant_type": "refresh_token", "refresh_token": "nope"})
            self.assertEqual(cm.exception.error, "invalid_grant")
            self.assertEqual(cm.exception.error_description, "bad refresh")
            self.assertEqual(cm.exception.status, 400)
        finally:
            srv.stop()

    def test_complete_callback_error(self):
        with self.assertRaises(mo.OAuthError) as cm:
            mo.complete("srv", "", "", path=self.reg, store=self.store,
                        error="access_denied", error_description="user said no")
        self.assertEqual(cm.exception.error, "access_denied")
        self.assertEqual(cm.exception.error_description, "user said no")

    def test_concurrent_refresh_single_request(self):
        self._put(_tok(1, expires_at=time.time() - 10))
        count = []

        def fake(cfg, form):
            count.append(1)
            time.sleep(0.2)
            return _tok(2)
        results = []

        def work():
            results.append(mo.access_token("srv", path=self.reg, store=self.store))
        with mock.patch.object(mo, "_token_request", fake):
            ts = [threading.Thread(target=work) for _ in range(5)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(10)
        self.assertEqual(len(count), 1)
        self.assertEqual(results, ["at-2"] * 5)

    def test_invalidate_keeps_refresh(self):
        self._put(_tok(1))
        out = mo.invalidate("srv", path=self.reg, store=self.store)
        self.assertTrue(out["ok"] and out["invalidated"] and out["has_refresh_token"])
        tok = mo._load_store(self.store)["tokens"]["srv"]
        self.assertNotIn("access_token", tok)
        self.assertIsNone(tok["expires_at"])
        self.assertEqual(tok["refresh_token"], "rt-1")
        with mock.patch.object(mo, "_token_request", lambda cfg, form: _tok(2)):
            self.assertEqual(mo.access_token("srv", path=self.reg, store=self.store), "at-2")

    def test_invalidate_drop_refresh_and_missing(self):
        self._put(_tok(1))
        out = mo.invalidate("srv", store=self.store, keep_refresh=False)
        self.assertTrue(out["invalidated"])
        self.assertFalse(out["has_refresh_token"])
        out = mo.invalidate("srv", store=self.store)
        self.assertFalse(out["invalidated"])

    def test_force_refresh(self):
        self._put(_tok(1))
        with mock.patch.object(mo, "_token_request", lambda cfg, form: _tok(9)):
            self.assertEqual(mo.access_token("srv", path=self.reg, store=self.store, force_refresh=True), "at-9")


if __name__ == "__main__":
    unittest.main()
