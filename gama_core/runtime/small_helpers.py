"""Small runtime helper functions extracted from gama_harness.py (2027-01-01)."""
from gama_core.runtime.harness_state import _MEM_SNIP_MAX


def _wt_active(harness):
    _gama_h_ctx = harness
    try:
        return bool(getattr(_gama_h_ctx._WT_TLS, 'dir', None))
    except Exception:
        return False


def _health_ident(harness):
    _gama_h_ctx = harness
    _si = _gama_h_ctx._stale_info()
    return {'ver': _si['running_ver'], 'build': _si['running_build'], 'stale': _si['stale'], 'file_ver': _si['file_ver'], 'file_build': _si['file_build'], 'changed': _si.get('changed') or []}


def _model_canon(harness, model):
    _gama_h_ctx = harness
    _m = str(model or '').strip()
    if not _m:
        return _gama_h_ctx._model_canonical()
    return str(_gama_h_ctx.MODEL_ALIASES.get(_m) or _m)


def _prov_retry_attempts(harness):
    _gama_h_ctx = harness
    try:
        return max(0, min(3, int(_gama_h_ctx.os.environ.get('GAMA_PROV_RETRY_ATTEMPTS', '1') or 0)))
    except Exception:
        return 1


def _prov_retryable_status(harness, code):
    _gama_h_ctx = harness
    try:
        return int(code or 0) in (408, 429, 500, 502, 503, 504)
    except Exception:
        return False


def _prov_legacy_dk(harness, p):
    _gama_h_ctx = harness
    p = p or {}
    return str(p.get('name') or '') + '|' + str(p.get('base') or '')[:40]


def _prov_dead_remaining(harness, p, model=None, now=None):
    _gama_h_ctx = harness
    _now = _gama_h_ctx.time.time() if now is None else now
    _d = max(float(_gama_h_ctx.DEAD_UNTIL.get(_gama_h_ctx._prov_dk(p, model), 0) or 0), float(_gama_h_ctx.DEAD_UNTIL.get(_gama_h_ctx._prov_legacy_dk(p), 0) or 0))
    return max(0.0, _d - _now)


def _llm_key_ok(harness, key):
    _gama_h_ctx = harness
    _k = str(key or '').strip()
    return bool(_k) and len(_k) >= 8 and (_k.lower() not in _gama_h_ctx._LLM_PLACEHOLDER_KEYS)


def _daily_budget_usd(harness):
    _gama_h_ctx = harness
    try:
        return float(_gama_h_ctx.os.environ.get('GAMA_DAILY_BUDGET', '2.0'))
    except Exception:
        return 2.0


def _req_model_set(harness, mid):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._REQ_MODEL.name = str(mid or '')
    except Exception:
        pass


def _req_model_get(harness):
    _gama_h_ctx = harness
    try:
        return str(getattr(_gama_h_ctx._REQ_MODEL, 'name', '') or '')
    except Exception:
        return ''


def _model_main(harness):
    _gama_h_ctx = harness
    lst = _gama_h_ctx._provider_list('llm')
    return str((lst[0] or {}).get('model') or _gama_h_ctx.CONFIG.get('model') or 'deepseek-flash')


def _esc_est_usd(harness):
    _gama_h_ctx = harness
    try:
        return max(0.0, float(_gama_h_ctx.os.environ.get('GAMA_OPENCODE_EST_USD', '0.01') or 0.01))
    except Exception:
        return 0.01


def _esc_req_id(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx._llm_ctx_get('request_id') or '') or 'global'
    except Exception:
        return 'global'


def _esc_used_usd(harness):
    _gama_h_ctx = harness
    try:
        return float((_gama_h_ctx._req_usage(_gama_h_ctx._esc_req_id()) or {}).get('cost_usd') or 0.0)
    except Exception:
        return 0.0


def _eq_attempts_state(harness, sid):
    """List of modification attempts for sid (append-able)."""
    _gama_h_ctx = harness
    with _gama_h_ctx._EQ_LOCK:
        return _gama_h_ctx._EQ_ATTEMPTS.setdefault(str(sid or 'default'), [])


def _eq_test_outcome(harness, sid):
    """Last recorded test outcome for sid (hashable) or None."""
    _gama_h_ctx = harness
    with _gama_h_ctx._EQ_LOCK:
        return _gama_h_ctx._EQ_LAST_TEST.get(str(sid or 'default'))


def _eq_record_test(harness, sid, ok, sig=''):
    """Zapamti test ishod za sid (poziva se iz test_run/run handlera; best-effort)."""
    _gama_h_ctx = harness
    with _gama_h_ctx._EQ_LOCK:
        _gama_h_ctx._EQ_LAST_TEST[str(sid or 'default')] = (bool(ok), str(sig)[:160])


def _cc_target_py(harness, sid, out, since=None):
    _gama_h_ctx = harness
    _c = _gama_h_ctx._cc_py_files(sid, out, since)
    return _c[-1] if _c else None


def _wa_chatid(harness, n):
    _gama_h_ctx = harness
    s = str(n or '')
    return s if '@' in s else _gama_h_ctx._wa_num(s) + '@c.us'


def node_hits(harness, text):
    _gama_h_ctx = harness
    t = (text or '').lower()
    return sorted({n for n, al in _gama_h_ctx.NODE_ALIASES.items() if any((a in t for a in al))})


def free_api(harness, api, params=None):
    _gama_h_ctx = harness
    m = _gama_h_ctx._free_api()
    if not m:
        return {'ok': False, 'err': 'gama_free_api nedostupan'}
    return m.call(api, params or {})


def _ct_iso(harness, ts=None):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx.time.strftime('%Y-%m-%dT%H:%M:%S', _gama_h_ctx.time.localtime(float(ts or _gama_h_ctx.time.time())))
    except Exception:
        return ''


def _ct_req_get(harness):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx._CT_REQ.get()
    except Exception:
        return None


def _ct_req_set(harness, rid):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._CT_REQ.set(rid or None)
    except Exception:
        pass


def _ct_index_load(harness):
    _gama_h_ctx = harness
    with _gama_h_ctx._CT_INDEX_LOCK:
        if _gama_h_ctx._CT_IDX['items'] is None:
            _gama_h_ctx._CT_IDX['items'] = _gama_h_ctx._ct_index_read_disk()
        return list(_gama_h_ctx._CT_IDX['items'])


def _ct_index_timer_done(harness):
    _gama_h_ctx = harness
    with _gama_h_ctx._CT_INDEX_LOCK:
        _gama_h_ctx._CT_IDX['timer'] = None


def machine_info(harness, name):
    _gama_h_ctx = harness
    m = _gama_h_ctx._fleet_mod()
    return m.info(name) if m else {'ok': False, 'err': 'gama_fleet nedostupan'}


def _is_free_model(harness, mid):
    _gama_h_ctx = harness
    try:
        return bool(_gama_h_ctx._free_model_id(mid))
    except Exception:
        return False


def _looks_mojibake(harness, s):
    """Gruba detekcija dvostruko dekodiranog UTF-8."""
    _gama_h_ctx = harness
    if not isinstance(s, str) or not s:
        return False
    return any((mk in s for mk in _gama_h_ctx._MOJIBAKE_MARKERS))


def _free_sem_acquire(harness, timeout=None):
    _gama_h_ctx = harness
    try:
        return bool(_gama_h_ctx._FREE_SEM.acquire(timeout=_gama_h_ctx._FREE_SEM_WAIT if timeout is None else timeout))
    except Exception:
        return False


def _free_sem_release(harness):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._FREE_SEM.release()
    except Exception:
        pass


def _lean_tool_name(harness, t):
    _gama_h_ctx = harness
    try:
        return str(((t or {}).get('function') or {}).get('name') or (t or {}).get('name') or '')
    except Exception:
        return ''


def _parallel_readonly_on(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx.os.environ.get('GAMA_PARALLEL_READONLY', '1')).strip().lower() not in ('0', 'false', 'off', 'no')
    except Exception:
        return False


def _ro_canon(harness, name):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx._ALIAS_TOOLS.get(str(name), str(name))
    except Exception:
        return str(name)


def _clear_cur_text(harness):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._CUR_TEXT_V.set('')
    except Exception:
        pass


def _wt_disk_path(harness):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx.os.path.join(_gama_h_ctx._state_dir(), '_worktrees.json')
    except Exception:
        return _gama_h_ctx.os.path.join('/tmp', 'gamacode_worktrees_%d.json' % _gama_h_ctx.os.getuid())


def _b64u_enc(harness, b):
    _gama_h_ctx = harness
    import base64 as _b64
    return _b64.urlsafe_b64encode(b).decode('ascii').rstrip('=')


def _b64u_dec(harness, s):
    _gama_h_ctx = harness
    import base64 as _b64
    _t = str(s or '')
    return _b64.urlsafe_b64decode(_t + '=' * (-len(_t) % 4))


def _ui_key(harness, token):
    _gama_h_ctx = harness
    try:
        return __import__('hashlib').sha256(('uitabs|' + str(token or '')).encode('utf-8', 'replace')).hexdigest()[:16]
    except Exception:
        return 'anon'


def _queue_get(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx._QUEUE_LOCK:
        _d = _gama_h_ctx._queue_load_all()
        _items = _d.get(str(sid or ''))
        return list(_items) if isinstance(_items, list) else []


def _model_override_clear(harness):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._CUR_MODEL_V.set(None)
    except Exception:
        pass


def _model_fallback_clear(harness):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._MODEL_FALLBACK_V.set(None)
    except Exception:
        pass


def _model_fail_reason(harness, res):
    _gama_h_ctx = harness
    if not isinstance(res, dict):
        return ''
    return str(res.get('err') or res.get('error') or res.get('say') or '')[:200]


def _cur_user(harness) -> str:
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx._CUR_USER_V.get() or (_gama_h_ctx._CUR_USER[0] or '')
    except Exception:
        return _gama_h_ctx._CUR_USER[0] or ''


def _cur_multi(harness) -> bool:
    _gama_h_ctx = harness
    try:
        return bool(_gama_h_ctx._CUR_MULTI_V.get())
    except Exception:
        return bool(_gama_h_ctx._cur_multi())


def _deferred_k(harness):
    _gama_h_ctx = harness
    try:
        return max(0, int(_gama_h_ctx.os.environ.get('GAMA_DEFERRED_K', '40')))
    except Exception:
        return 40


def _deferred_topup(harness):
    _gama_h_ctx = harness
    try:
        return max(0, int(_gama_h_ctx.os.environ.get('GAMA_DEFERRED_TOPUP', '10')))
    except Exception:
        return 10


def _progressive_enabled(harness):
    _gama_h_ctx = harness
    _v = _gama_h_ctx.os.environ.get('GAMA_PROGRESSIVE_TOOLS')
    if _v is None:
        return _gama_h_ctx._deferred_enabled()
    return str(_v).strip().lower() not in ('0', 'false', 'off', 'no')


def _sc_saved_tokens_est(harness):
    _gama_h_ctx = harness
    try:
        return int(_gama_h_ctx._sc_schema_bytes_total() / 4)
    except Exception:
        return 0


def _sc_extract_path(harness, rest):
    _gama_h_ctx = harness
    _m = _gama_h_ctx._re.search('[\\"\'`]?((?:/|~|\\./|\\.\\./|[A-Za-z]:[\\\\/]|\\\\\\\\)[^\\s\\"\'`]+|[\\w./-]+\\.[A-Za-z0-9]{1,8})', rest)
    if not _m:
        return ''
    return _gama_h_ctx.os.path.expanduser(_m.group(1).strip().strip('.,;:'))


def _nt_iso(harness, t=None):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx.time.strftime('%Y-%m-%dT%H:%M:%S', _gama_h_ctx.time.localtime(t or _gama_h_ctx.time.time()))
    except Exception:
        return ''


def _nt3_sid(harness, args):
    _gama_h_ctx = harness
    try:
        return str(args.get('sid') or _gama_h_ctx._cur_sid_now() or '')[:120]
    except Exception:
        return str(args.get('sid') or '')[:120]


def _nt4_mcp_disabled(harness):
    _gama_h_ctx = harness
    _d = _gama_h_ctx._nt4_json_load(_gama_h_ctx._NT4_MCP_DIS, {'disabled': []})
    _l = _d.get('disabled') if isinstance(_d, dict) else []
    return [str(x) for x in _l or [] if str(x).strip()]


def _nt4_vault_load(harness):
    _gama_h_ctx = harness
    _d = _gama_h_ctx._nt4_json_load(_gama_h_ctx._NT4_VAULT, {})
    return _d if isinstance(_d, dict) else {}


def _lsp_should_fallback(harness, err):
    _gama_h_ctx = harness
    e = str(err or '').lower()
    return 'outside the project root' in e or 'outside project' in e or 'points outside' in e


def _dev_real(harness, p):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx.os.path.realpath(str(p or ''))
    except Exception:
        return ''


def _dev_missing(harness, out):
    _gama_h_ctx = harness
    _t = str(out or '').lower()
    return any((_m in _t for _m in _gama_h_ctx._DEV_MISSING_MARK))


def _plugin_log(harness, msg, level='info'):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx.log('PLUGIN: %s' % msg, level)
    except Exception:
        pass


def _plugin_hot_reload_on(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx.os.environ.get('GAMA_PLUGIN_HOT_RELOAD', '0')).strip().lower() in ('1', 'true', 'on', 'yes')
    except Exception:
        return False


def _plugin_refresh_sig(harness):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._PLUGIN_HOT_RELOAD_STATE['sig'] = _gama_h_ctx._plugin_signature()
    except Exception:
        pass


def _plugin_sandbox_on(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx.os.environ.get('GAMA_PLUGIN_SANDBOX', '1')).strip().lower() not in ('0', 'false', 'off', 'no', '')
    except Exception:
        return True


def _approval_has_args(harness, a):
    _gama_h_ctx = harness
    try:
        return bool(isinstance(a, dict) and a.get(_gama_h_ctx._APPROVAL_FIELD))
    except Exception:
        return False


def _tool_registry_pilot_enabled(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx.os.environ.get('GAMA_TOOL_REGISTRY_PILOT', '0')).strip().lower() in ('1', 'true', 'on', 'yes')
    except Exception:
        return False


def _review_intent(harness, text):
    _gama_h_ctx = harness
    t = str(text or '')
    if _gama_h_ctx._REVIEW_STRONG_RE.search(t):
        return True
    return bool(_gama_h_ctx._REVIEW_WORD_RE.search(t) and _gama_h_ctx._REVIEW_CODE_TOKEN_RE.search(t))


def _mem_drop_line(harness, s):
    _gama_h_ctx = harness
    try:
        return bool(_gama_h_ctx._MEM_INSTR_RE.search(str(s or '')))
    except Exception:
        return False


def _mem_snip(harness, s, n=_MEM_SNIP_MAX):
    _gama_h_ctx = harness
    t = str(s or '').replace('\r', ' ').replace('\n', ' ').strip()
    if len(t) > int(n):
        t = t[:int(n)].rstrip() + '…'
    return t


def _filter_scope_text(harness, txt, sid):
    """from the (aggregated) text keep only global + own lines."""
    _gama_h_ctx = harness
    keep = [ln for ln in str(txt).splitlines() if _gama_h_ctx._scope_visible(_gama_h_ctx._line_scope(ln), sid)]
    return '\n'.join(keep).strip()


def _intent_reset(harness):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._INTENT_TLS.plan = None
    except Exception:
        pass


def _dec_note_ok(harness):
    _gama_h_ctx = harness
    _gama_h_ctx._DEC_BREAK['fails'] = 0
    _gama_h_ctx._DEC_BREAK['until'] = 0.0


def _ck_path(harness, sid):
    _gama_h_ctx = harness
    _h = __import__('hashlib').sha256(('ck|' + str(sid or '')).encode('utf-8', 'replace')).hexdigest()[:24]
    return _gama_h_ctx.os.path.join(_gama_h_ctx._ck_dir(), _h + '.json')


def _tail_enabled(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx.os.environ.get('GAMA_TAIL_ASYNC', '1')).strip().lower() not in ('0', 'false', 'off', 'no')
    except Exception:
        return True


def _compact_after(harness):
    _gama_h_ctx = harness
    try:
        return max(6, int(_gama_h_ctx.os.environ.get('GAMA_COMPACT_AFTER', '30')))
    except Exception:
        return 60


def _sess_model_get(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx._SESS_MODEL_LOCK:
        return str(_gama_h_ctx._SESS_MODEL.get(str(sid or '')) or '')


def _rewind_path(harness, sid):
    _gama_h_ctx = harness
    _safe = _gama_h_ctx.hashlib.sha256(str(sid or 'default').encode('utf-8', 'replace')).hexdigest()[:32]
    return _gama_h_ctx.os.path.join(_gama_h_ctx._REWIND_DIR, _safe + '.jsonl')


def _session_name_get(harness, sid):
    _gama_h_ctx = harness
    _m = _gama_h_ctx.SESS_META.get(str(sid or '')) or {}
    return str(_m.get('name') or '')


def _todo_path(harness, sid):
    _gama_h_ctx = harness
    _ss = _gama_h_ctx._todo_sid_safe(sid)
    if not _ss:
        return ''
    return _gama_h_ctx.os.path.join(_gama_h_ctx._TODOS_DIR, _ss + '.json')


def _num_variants(harness, tok):
    _gama_h_ctx = harness
    _t = str(tok or '')
    _v = {_t, _t.replace('.', '').replace(',', ''), _t.replace(',', '.'), _t.replace('.', '').replace(',', '.')}
    return {x for x in _v if x}


def _model_health_ttl(harness):
    _gama_h_ctx = harness
    try:
        return max(0.0, float(_gama_h_ctx.os.environ.get('GAMA_MODEL_HEALTH_TTL', '300')))
    except Exception:
        return 300.0


def _plan_mode_active(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx._PLAN_MODE_V.get() or '') == 'plan'
    except Exception:
        return False


def _plan_mode_set(harness, mode):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._PLAN_MODE_V.set(str(mode or ''))
    except Exception:
        pass


def _plan_sid_mode(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx.PLAN_MODES_LOCK:
        return str(_gama_h_ctx.PLAN_MODES.get(str(sid or '')) or '')


def _stop_hash(harness, s):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx.hashlib.sha256(('gama-stop|' + str(s or '')).encode('utf-8', 'replace')).hexdigest()[:24]
    except Exception:
        return ''


def _stop_client_key(harness, token):
    _gama_h_ctx = harness
    if not str(token or '').strip():
        return ''
    return _gama_h_ctx.hashlib.sha256(('gama-stop-client|' + str(token)).encode('utf-8', 'replace')).hexdigest()[:24]


def _stop_client_file(harness, token):
    _gama_h_ctx = harness
    _k = _gama_h_ctx._stop_client_key(token)
    if not _k:
        return ''
    return _gama_h_ctx.os.path.join(_gama_h_ctx.WORKDIR, 'stop_client_%s.txt' % _k)


def _stop_ttl(harness):
    _gama_h_ctx = harness
    try:
        return float(_gama_h_ctx.os.environ.get('GAMA_STOP_TTL', '120') or 120)
    except Exception:
        return 120.0


def _stop_gen_get(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx._STOP_GEN_LOCK:
        return int(_gama_h_ctx._STOP_GEN.get(str(sid or '').strip()) or 0)


def _stop_age(harness, path):
    _gama_h_ctx = harness
    try:
        return max(0.0, _gama_h_ctx.time.time() - _gama_h_ctx.os.path.getmtime(path))
    except Exception:
        return None


def _last_cust_get(harness, sid):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx._LAST_CUST.get(str(sid or ''))
    except Exception:
        return None


def _ponuda_execute(harness, kupac_raw, stavke_raw, text='', _retried=False):
    """PONUDA_EXEC_V1: serijalizovano (jedan PDF u datom trenutku) + retry na prazan PDF."""
    _gama_h_ctx = harness
    with _gama_h_ctx._PONUDA_EXEC_LOCK:
        return _gama_h_ctx._ponuda_execute_inner(kupac_raw, stavke_raw, text, _retried=_retried)


def _delete_intent(harness, text):
    _gama_h_ctx = harness
    try:
        return bool(_gama_h_ctx._DELETE_VERB_RE.search(str(text or '')))
    except Exception:
        return False


def kalkul(harness, cijena, rabat=None, pdv=17, vpc=None, cijena_sa_pdv=None):
    """KALKUL_V1 (SPLIT faza 3): logika u gama_tools.math_tools.kalkul."""
    _gama_h_ctx = harness
    from gama_tools.math_tools import kalkul as _k
    return _k(cijena, rabat, pdv, vpc, cijena_sa_pdv, num=_gama_h_ctx._ponuda_num)


def _sftp(harness, node):
    _gama_h_ctx = harness
    if _gama_h_ctx.SSH is None:
        raise RuntimeError('SSH modul nedostupan')
    return _gama_h_ctx.SSH._client(node).open_sftp()


def _node_titles(harness, node):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx._titles_list(_gama_h_ctx.fleet_hc(node, 'windows', timeout=40).get('out'))
    except Exception:
        return []


def exec_dag(harness, goal, max_workers=16, timeout=150):
    _gama_h_ctx = harness
    subs, err = _gama_h_ctx.plan_dag(goal)
    if not subs:
        return {'ok': False, 'say': 'Plan failed: %s' % err, 'steps': 0, 'plan': [], 'results': {}}
    return _gama_h_ctx._exec_plan(goal, subs, max_workers=max_workers, timeout=timeout, label='DAG')


def _diag_phrase(harness, text):
    _gama_h_ctx = harness
    try:
        return bool(_gama_h_ctx._DIAG_RE.match(str(text or '')))
    except Exception:
        return False


def _request_tools_policy(harness, spec):
    _gama_h_ctx = harness
    names, _ = _gama_h_ctx._toolset_parse(spec)
    return ('unrestricted',) if names is None else ('restricted',) + tuple(sorted(names))


def _test_take_tamper(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx._TEST_LOCK_LOCK:
        return _gama_h_ctx._TEST_TAMPER.pop(str(sid or ''), '')


def _bg_get(harness, jid):
    _gama_h_ctx = harness
    with _gama_h_ctx._BG_LOCK:
        j = _gama_h_ctx._BG_JOBS.get(str(jid or ''))
        return dict(j) if isinstance(j, dict) else None


def _runs_path(harness):
    _gama_h_ctx = harness
    try:
        return _gama_h_ctx._RUNS_FILE or _gama_h_ctx.os.path.join(_gama_h_ctx.DATA_DIR, 'out', 'runs.jsonl')
    except Exception:
        return _gama_h_ctx._RUNS_FILE or _gama_h_ctx.os.path.join(_gama_h_ctx._data_root(), 'out', 'runs.jsonl')


def _harbor_bridge_file_stat(harness, path):
    _gama_h_ctx = harness
    _m = _gama_h_ctx._harbor_bridge_file_stats([path])
    return None if not isinstance(_m, dict) else _m.get(str(path or ''))


def _conv_mem_enabled(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx.os.environ.get('GAMA_CONV_MEMORY', '1') or '1').strip().lower() not in ('0', 'false', 'off', 'no')
    except Exception:
        return True


def _managed_path(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx.os.environ.get('GAMA_MANAGED_POLICY') or _gama_h_ctx.MANAGED_POLICY_FILE)
    except Exception:
        return _gama_h_ctx.MANAGED_POLICY_FILE


def _approvals_ttl(harness):
    _gama_h_ctx = harness
    try:
        return max(5, int(_gama_h_ctx.os.environ.get('GAMA_APPROVALS_TTL', '300')))
    except Exception:
        return 300


def _approvals_max(harness):
    _gama_h_ctx = harness
    try:
        return max(1, int(_gama_h_ctx.os.environ.get('GAMA_APPROVALS_MAX', '100')))
    except Exception:
        return 100


def _slash_model_get(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx._SLASH_MODELS_LOCK:
        return _gama_h_ctx._SLASH_MODELS.get(str(sid or '')) or ''


def _semcache_state(harness):
    """Return (SC module, db path, ttl, thr, max) from gama_semcache."""
    _gama_h_ctx = harness
    import gama_semcache as SC
    return (SC, str(getattr(SC, 'DB', '') or ''), int(getattr(SC, 'TTL', 0) or 0), float(getattr(SC, 'THR', 0.0) or 0.0), int(getattr(SC, 'MAX', 0) or 0))


def _hk_sid(harness):
    _gama_h_ctx = harness
    try:
        return str(_gama_h_ctx._CUR_SID_V.get() or '')
    except Exception:
        return ''


def _agents_done(harness, sid, ok=True, last_ms=None):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._agents_touch(sid, state='idle', tool='', last_ms=last_ms, path='')
    except Exception:
        pass


def _hook_stop_set(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx._HOOK_STOP_LOCK:
        _gama_h_ctx._HOOK_STOP[str(sid or '')] = True


def _hook_stop_get(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx._HOOK_STOP_LOCK:
        return bool(_gama_h_ctx._HOOK_STOP.get(str(sid or '')))


def _hook_stop_clear(harness, sid):
    _gama_h_ctx = harness
    with _gama_h_ctx._HOOK_STOP_LOCK:
        _gama_h_ctx._HOOK_STOP.pop(str(sid or ''), None)


def _mm_images_clear(harness):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._MM_IMG_TLS.items = None
    except Exception:
        pass


def _mm_images_set(harness, items):
    _gama_h_ctx = harness
    try:
        _gama_h_ctx._MM_IMG_TLS.items = [dict(x) for x in items or [] if isinstance(x, dict)] or None
    except Exception:
        pass


def _mm_images_get(harness):
    _gama_h_ctx = harness
    try:
        return list(getattr(_gama_h_ctx._MM_IMG_TLS, 'items', None) or [])
    except Exception:
        return []


def _health_cache_ttl(harness):
    _gama_h_ctx = harness
    try:
        return max(0.1, min(30.0, float(_gama_h_ctx.os.environ.get('GAMA_HEALTH_CACHE_TTL', '2') or 2.0)))
    except Exception:
        return 2.0
