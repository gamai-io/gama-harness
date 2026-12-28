"""Optional SIGIL guard for GAMACODE tool calls.

Design goal: grant + authorize BEFORE a mutating tool runs, then record a
signed receipt after it. Default OFF; enable with SIGIL_GUARD_ENFORCE=1.
If the gate is unavailable, enforce mode fails closed; shadow mode is a no-op.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import uuid

GATE = os.environ.get("SIGIL_GATE_URL", "http://127.0.0.1:18100").rstrip("/")
VERIFY = os.environ.get("SIGIL_VERIFY_URL", "http://127.0.0.1:18101").rstrip("/")
def _token_file():
    return os.path.expanduser(os.environ.get("SIGIL_GUARD_TOKEN_FILE", "~/.gamacode/sigil_control_token"))
ENFORCE = os.environ.get("SIGIL_GUARD_ENFORCE", "0").strip().lower() in ("1", "true", "yes", "on")
TOOLS = {x.strip() for x in os.environ.get(
    "SIGIL_GUARD_TOOLS",
    "shell,run,sql_write,mail,wa_send,wa_send_file,send_file,ponuda,fs_write,fs_edit,multi_file_edit"
).split(",") if x.strip()}
TTL_MS = int(os.environ.get("SIGIL_GUARD_TTL_MS", "300000"))
MAX_USES = int(os.environ.get("SIGIL_GUARD_MAX_USES", "1"))


def _token() -> str:
    try:
        return open(_token_file(), encoding="utf-8").read().strip()
    except OSError:
        return ""


def _post(path: str, body: dict, base: str = GATE) -> dict:
    req = urllib.request.Request(base + path, data=json.dumps(body, ensure_ascii=False).encode(),
                                 headers={"Content-Type": "application/json",
                                          "X-SIGIL-Token": _token()}, method="POST")
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read(2 * 1024 * 1024).decode("utf-8", "replace"))


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


# COMMITMENT_BIND_V1: deterministic business fingerprint (never an LLM call).
# It freezes counterparty/amount/quantity into the signed intent + grant
# constraints so a later step cannot silently change the commitment.
_MONEY_KEYS = ("total", "total_bam", "iznos", "amount", "cijena", "unit_price",
               "price", "rabat", "discount", "vrijednost")
_QTY_KEYS = ("kolicina", "količina", "qty", "quantity", "kom", "pieces")
_BUSINESS_TOOLS = {"ponuda", "sql_write", "mail", "wa_send", "wa_send_file",
                   "send_file"}


def _num(value):
    try:
        return float(str(value).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError):
        return None


def _commitment(tool: str, args: dict) -> dict | None:
    if str(tool) not in _BUSINESS_TOOLS:
        return None
    a = args if isinstance(args, dict) else {}
    money: dict[str, float] = {}
    qty: dict[str, float] = {}
    for key, value in a.items():
        num = _num(value)
        if num is None:
            continue
        low = str(key).lower()
        if any(m in low for m in _MONEY_KEYS):
            money[str(key)] = num
        elif any(q in low for q in _QTY_KEYS):
            qty[str(key)] = num
    total = None
    for key in ("total", "total_bam", "iznos", "amount"):
        if key in money:
            total = money[key]
            break
    if total is None and money:
        total = max(money.values())
    return {
        "tool": str(tool),
        "args_sha256": _sha(a),
        "total": total,
        "currency": str(a.get("currency") or a.get("valuta") or "BAM"),
        "money_keys": sorted(money),
        "qty_keys": sorted(qty),
        "counterparty": a.get("kupac") or a.get("customer") or a.get("partner"),
        "deadline": a.get("rok") or a.get("deadline") or a.get("isporuka"),
    }


SHADOW_LOG = os.path.expanduser(os.environ.get("GAMA_POLICY_SHADOW_LOG", "~/.gamacode/policy_shadow.log"))


def _shadow_log(tool: str, args: dict, decision: dict) -> None:
    try:
        entry = {"ts": time.time(), "tool": str(tool),
                 "args_sha256": _sha(args if isinstance(args, dict) else {}),
                 "decision": decision.get("decision"), "reason": decision.get("reason"),
                 "rule": decision.get("rule")}
        path = os.environ.get("GAMA_POLICY_SHADOW_LOG", SHADOW_LOG)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def authorize(tool: str, args: dict | None = None, sid: str = "") -> dict | None:
    """Return a context for record(), or a denied dict. None = guard disabled/skip."""
    # NATIVE_SHELL_DENY_V1: native host shell is denied; the GAMA path is run/gama-local_bash/gamashell.
    if str(tool) in ("shell", "bash", "sh", "exec") and os.environ.get(
            "SIGIL_DENY_NATIVE_SHELL", "1").strip().lower() in ("1", "true", "yes", "on"):
        return {"denied": True, "err": "native shell '%s' blokiran; koristi GAMA 'run' (fleet) ili gama-local_bash/gamashell." % tool}
    _penforce = os.environ.get("GAMA_POLICY_ENFORCE", "0").strip().lower() in (
        "1", "true", "yes", "on")
    _pshadow = os.environ.get("GAMA_POLICY_SHADOW", "0").strip().lower() in (
        "1", "true", "yes", "on")
    if _penforce or _pshadow:
        try:
            from gama_policy import check as _policy_check
            p = _policy_check(tool, args if isinstance(args, dict) else {})
            if _pshadow and not _penforce:
                _shadow_log(tool, args if isinstance(args, dict) else {}, p)
                p = dict(p, decision="allow", shadow=True)
            if p.get("decision") in ("deny", "ask"):
                if p.get("decision") == "ask" and os.environ.get(
                        "GAMA_APPROVAL_AUTO", "0").strip().lower() in (
                        "1", "true", "yes", "on"):
                    try:
                        import gama_approval as _approval
                        aid = os.environ.get("GAMA_APPROVAL_ID", "").strip()
                        run_id = os.environ.get("GAMA_RUN_ID") or None
                        if aid and _approval.consume_request(aid, str(tool), args, run_id):
                            p = dict(p, decision="allow", approved=aid,
                                     consumed=True)
                        elif aid:
                            return {"denied": True, "policy": p,
                                    "approval_id": aid, "approval_status": _approval.status(aid),
                                    "err": "approval not approved: %s" % aid}
                        else:
                            used = _approval.consume_approved(str(tool), args, run_id)
                            if used:
                                p = dict(p, decision="allow", approved=used,
                                         consumed=True)
                            else:
                                new_id = _approval.create_request(
                                    str(tool), args, p.get("reason") or "",
                                    run_id, None,
                                    requested_by=str(sid or "")[:80] or None)
                                return {"denied": True, "policy": p,
                                        "approval_id": new_id, "approval_status": "pending",
                                        "err": "approval required: %s" % new_id}
                    except Exception as _ae:
                        return {"denied": True, "policy": p,
                                "err": "approval error: %s" % str(_ae)[:160]}
                if p.get("decision") != "allow":
                    return {"denied": True, "policy": p,
                            "err": "policy %s: %s" % (p.get("decision"), p.get("reason") or "no reason")}
        except Exception as e:
            return {"denied": True, "err": "policy check failed: %s" % str(e)[:160]}
    if not ENFORCE or tool not in TOOLS:
        return None
    args = args if isinstance(args, dict) else {}
    op = "mcp.gama." + str(tool)
    commitment = _commitment(tool, args)
    intent_args = {"tool": tool, "args_sha256": _sha(args), "sid": str(sid or "")[:80]}
    # SIGIL gate v0.22 derives server capabilities with EMPTY constraints and
    # rejects any custom constraint (E_CAPABILITY_ESCALATION). The commitment
    # is therefore bound inside the signed intent -> grant.bound_to and the
    # receipt's intent_hash, not as a client-supplied constraint.
    if commitment is not None:
        intent_args["commitment"] = commitment
    intent = {
        "id": "guard-" + uuid.uuid4().hex[:16],
        "op": op,
        "args": intent_args,
        "contract": {"id": "gama.tool/v1", "version": "1"},
    }
    try:
        g = _post("/grant", {"intent": intent,
                             "capabilities": [{"id": op, "constraints": {}}],
                             "ttl_ms": TTL_MS, "max_uses": MAX_USES})
        grant = g["grant"]
        idem = "guard-" + intent["id"]
        a = _post("/authorize", {"intent": intent, "grant": grant, "idem_key": idem})
        return {"intent": intent, "grant": grant, "idem": idem,
                "claim_id": a.get("claim_id") or idem, "tool": tool}
    except Exception as e:
        if ENFORCE:
            return {"denied": True, "err": "SIGIL gate: %s" % str(e)[:200]}
        return None


def record(ctx: dict, result, ok: bool = True) -> dict | None:
    if not ctx or ctx.get("denied") or not ok:
        return None
    try:
        body = {"intent": ctx["intent"], "grant": ctx["grant"], "idem_key": ctx["idem"],
                "claim_id": ctx["claim_id"], "result": result,
                "effects": [{"kind": "tool.call", "target": ctx["tool"],
                             "result_digest": _sha(result)}]}
        r = _post("/record", body)
        rec = r.get("receipt")
        if rec:
            try:
                v = _post("/verify", {"receipt": rec}, base=VERIFY)
                r["verified"] = bool(v.get("valid"))
            except Exception as e:
                r["verify_error"] = str(e)[:120]
        return r
    except Exception as e:
        return {"error": "record:%s" % str(e)[:160]}


def status() -> dict:
    return {"enforce": ENFORCE, "gate": GATE, "verify": VERIFY,
            "tools": sorted(TOOLS), "token": bool(_token()),
            "policy_enforce": os.environ.get("GAMA_POLICY_ENFORCE", "0").strip().lower() in ("1", "true", "yes", "on")}
