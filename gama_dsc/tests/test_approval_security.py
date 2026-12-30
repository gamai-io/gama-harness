# -*- coding: utf-8 -*-
"""APPROVAL_ROLE_GATE_V1: roles enforced + legacy shared-token decisions disabled."""
import json
import os
import threading
import urllib.error
import urllib.request

import pytest

import gama_approval as ga
import gama_approval_web as gaw


def _req(port, method, path, token, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Authorization": "Bearer " + token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path),
                                 data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def _serve(monkeypatch, tmp_path, ops_file=None, token=None):
    monkeypatch.setattr(ga, "DB_PATH", str(tmp_path / "approvals.db"))
    srv = gaw.make_server("127.0.0.1", 0, token=token, db_path=str(tmp_path / "approvals.db"),
                          operators_file=str(ops_file) if ops_file else None)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, srv.server_address[1]


def _ops_file(tmp_path):
    p = tmp_path / "ops.json"
    p.write_text(json.dumps({
        "tok-viewer": {"name": "Vera", "role": "viewer"},
        "tok-dev": {"name": "Dev", "role": "developer"},
        "tok-approver": {"name": "Ana", "role": "approver"},
        "tok-admin": {"name": "Admin", "role": "admin"},
    }), encoding="utf-8")
    os.chmod(str(p), 0o600)
    return p


def test_roles_enforced_for_decisions(tmp_path, monkeypatch):
    ops = _ops_file(tmp_path)
    srv, port = _serve(monkeypatch, tmp_path, ops_file=ops)
    try:
        for tok in ("tok-viewer", "tok-dev"):
            code, body = _req(port, "POST", "/approve/missing", tok, {})
            assert code == 403 and "role" in body.get("error", "")
            code2, _ = _req(port, "POST", "/expire", tok, {})
            assert code2 == 403
        # approver/admin pass role gate (missing approval -> 404)
        for tok in ("tok-approver", "tok-admin"):
            code, body = _req(port, "POST", "/deny/missing", tok, {})
            assert code == 404, (tok, code, body)
            code2, b2 = _req(port, "POST", "/expire", tok, {})
            assert code2 == 200 and b2.get("ok") is True
    finally:
        srv.shutdown(); srv.server_close()


def test_legacy_shared_token_is_read_only(tmp_path, monkeypatch):
    srv, port = _serve(monkeypatch, tmp_path, token="legacy-token")
    try:
        code, body = _req(port, "POST", "/approve/missing", "legacy-token", {"by": "someone"})
        assert code == 403 and "operator tokens" in body.get("error", "")
        code2, body2 = _req(port, "GET", "/api/pending", "legacy-token")
        assert code2 == 200 and body2.get("ok") is True
    finally:
        srv.shutdown(); srv.server_close()


def test_approval_library_requires_operator_role(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_APPROVAL_OPERATORS_FILE", raising=False)
    monkeypatch.delenv("GAMA_APPROVAL_WEB_OPERATORS_FILE", raising=False)
    monkeypatch.setattr(ga, "DB_PATH", str(tmp_path / "approvals.db"))
    with pytest.raises(ga.ApprovalConflict):
        ga.approve("missing", "anyone")
    ops = _ops_file(tmp_path)
    monkeypatch.setenv("GAMA_APPROVAL_OPERATORS_FILE", str(ops))
    with pytest.raises(ga.ApprovalConflict):
        ga.approve("missing", "Vera", operator_token="tok-viewer")
    # approver reaches the normal not-found path (auth + role passed)
    with pytest.raises(ga.ApprovalNotFound):
        ga.approve("missing", "Ana", operator_token="tok-approver")
