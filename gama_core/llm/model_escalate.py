"""Extracted from gama_harness (_model_escalate) into gama_core.llm.model_escalate; live harness context resolved at call time."""


def _model_escalate(harness, text, sid, max_steps, model, out):
    """MODEL_ESCALATE_V1: one attempt with a stronger model when the task fails VERIFICATION.

    Measured: Aider 12 default 10/12 (22.9 s/task, $0.21) vs v4-pro 11/12 (64.6 s/task, $0.28)
    -> worth it only on failure. Conditions: agent/code_mode, no gate/stop/timeout, note is
    unverified_*/failed_test, budget < 60% of cap, not already escalated.
    """
    h = harness
    _EVID_TEST_CMD_RE = h._EVID_TEST_CMD_RE
    _code_like = h._code_like
    _daily_budget_usd = h._daily_budget_usd
    _daily_spend = h._daily_spend
    _intent_allows = h._intent_allows
    _re = h._re
    log = h.log
    os = h.os
    threading = h.threading
    try:
        if str(os.environ.get("GAMA_ESCALATE", "1")).strip().lower() in ("0", "false", "off", "no"):
            return out
        _esc_model = str(os.environ.get("GAMA_ESCALATE_MODEL", "deepseek/deepseek-flash")).strip()
        if not _esc_model:
            return out
        _esc_note = str((out or {}).get("note") or "")
        try:
            _tr_e = [t for t in ((out or {}).get("trajectory") or []) if isinstance(t, dict)]
            if (not _esc_note) and any(
                    (not t.get("ok")) and str(t.get("tool") or "") in ("run", "shell", "bash", "test_run")
                    and _re.search(_EVID_TEST_CMD_RE, str((t.get("args") or {}).get("cmd") or ""))
                    for t in _tr_e[-4:]):
                _esc_note = "failed_test"
        except Exception:
            pass
        _esc_write = True
        try:
            _esc_write = bool(_intent_allows("write_force", text=text, sid=sid))
        except Exception:
            pass
        _esc_fail = (isinstance(out, dict) and not out.get("ok")
                     and str(out.get("engine") or "") in ("agent", "code_mode")
                     and not out.get("gate") and not out.get("stopped") and not out.get("timeout")
                     and _esc_note in ("unverified_partial", "max_steps_partial", "max_steps_final",
                                       "unverified_code", "failed_test")
                     and _esc_write)
        if not (_esc_fail and _code_like(text) and not (out or {}).get("escalated")):
            return out
        try:
            if float(_daily_spend() or 0) > 0.6 * _daily_budget_usd():
                log("MODEL_ESCALATE_V1 skip: budzet")
                return out
        except Exception:
            pass
        log("MODEL_ESCALATE_V1: %s -> %s (note=%s)" % (str(model or "default")[:40], _esc_model, _esc_note))
        _runner = vars(harness).get("_RUN_AGENT_CORE")
        if _runner is None:
            return out
        # ESCALATE_TIMEOUT_V1 (2026-12-02): escalation is the rule tail of 60-163 s in the bench.
        # Cap GAMA_ESCALATE_MAX_S (default 60); isolated sid (-esc) so it does not corrupt session history.
        try:
            _esc_cap = float(os.environ.get("GAMA_ESCALATE_MAX_S", "60") or 60)
        except Exception:
            _esc_cap = 60.0
        _esc_box = {}

        def _esc_work():
            try:
                _esc_box["r"] = _runner(text, sid=str(sid) + "-esc",
                                        max_steps=min(int(max_steps or 12), 12), model=_esc_model)
            except Exception as _ee:
                _esc_box["e"] = str(_ee)[:160]
        _eth = threading.Thread(target=_esc_work, daemon=True, name="model-escalate")
        _eth.start()
        _eth.join(_esc_cap)
        if _eth.is_alive():
            log("MODEL_ESCALATE_V1: timeout %.0fs -> ostajem na originalnom rezultatu" % _esc_cap, "warn")
            return out
        _oe = _esc_box.get("r")
        if not isinstance(_oe, dict):
            return out
        _oe["escalated"] = True
        _oe["escalated_from"] = str(model or "default")
        _oe["escalated_note"] = _esc_note
        _oe["trajectory"] = list((out or {}).get("trajectory") or []) + list(_oe.get("trajectory") or [])
        return _oe
    except Exception as _e:
        log("MODEL_ESCALATE_V1 skip: %s" % str(_e)[:100], "warn")
        return out

