# -*- coding: utf-8 -*-
"""Small stdlib HTTP helpers shared by the P1 CLI modules.

Reuses gama_cli_run URL/token helpers so all headless tools target the same
harness endpoint and env file chain. Never logs token values.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from gama_cli_run import _api_root_url, _chat_url, _http_get_json, _token_from_envfile


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = urllib.parse.urlsplit(req.full_url)
        new = urllib.parse.urlsplit(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            raise urllib.error.HTTPError(newurl, code, "cross-host redirect blocked", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SameHostRedirect())


def get_token(token=""):
    return (str(token or "").strip()) or _token_from_envfile()


def get_api(base_url, path, token="", timeout=15):
    """GET <root><path>; returns (dict|None, err|None)."""
    root = _api_root_url(base_url)
    if not root:
        return None, "neispravan URL"
    return _http_get_json(root + str(path), token, timeout=timeout)


def post_json(url, body, token="", timeout=120):
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["X-Token"] = token
    req = urllib.request.Request(
        url, data=json.dumps(body or {}, ensure_ascii=False).encode("utf-8"),
        headers=headers, method="POST")
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8", "replace") or "{}")
        if not isinstance(data, dict):
            return None, "odgovor nije JSON objekat"
        return data, None
    except urllib.error.HTTPError as e:
        try:
            detail = e.read(500).decode("utf-8", "replace").strip()
        except Exception:
            detail = ""
        if token and token in detail:
            detail = detail.replace(token, "***")
        return None, "HTTP %s %s%s" % (e.code, str(e.reason)[:60], (" — " + detail) if detail else "")
    except (urllib.error.URLError, OSError, ValueError) as e:
        return None, "veza nije uspjela: %s" % type(e).__name__


def chat_post(base_url, body, token="", timeout=180):
    """POST to /chat (base URL normalized via gama_cli_run._chat_url)."""
    return post_json(_chat_url(base_url), body, token, timeout=timeout)
