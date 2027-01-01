"""Extracted from gama_harness (main) into gama_core.runtime.main; live harness context resolved at call time."""


def main(harness, argv=None):
    h = harness
    HarnessHandler = h.HarnessHandler
    SM = h.SM
    STOP_PATH = h.STOP_PATH
    ThreadingHTTPServer = h.ThreadingHTTPServer
    _REGISTRY = h._REGISTRY
    _SUBAGENT_TIMEOUT = h._SUBAGENT_TIMEOUT
    _bind_host = h._bind_host
    _external_defs = h._external_defs
    _external_profile = h._external_profile
    _fleet_warm = h._fleet_warm
    _install_faulthandler = h._install_faulthandler
    _local_sql = h._local_sql
    _lsp_warm = h._lsp_warm
    _mcp_mgr = h._mcp_mgr
    _nt3_sched_ensure = h._nt3_sched_ensure
    _plan_modes_load = h._plan_modes_load
    _plugin_scan = h._plugin_scan
    _plugin_sync_tools = h._plugin_sync_tools
    _re = h._re
    _sandbox_level = h._sandbox_level
    _sess_load = h._sess_load
    _sess_meta_load = h._sess_meta_load
    _sess_owners_backfill = h._sess_owners_backfill
    _sess_owners_load = h._sess_owners_load
    _sigterm_exit = h._sigterm_exit
    _start_hang_watchdog = h._start_hang_watchdog
    _tail_drain = h._tail_drain
    _threading = h._threading
    _version = h._version
    all_tools = h.all_tools
    eyes_loop = h.eyes_loop
    hc = h.hc
    heartbeat_loop = h.heartbeat_loop
    load_config = h.load_config
    load_mcp_tools = h.load_mcp_tools
    log = h.log
    os = h.os
    start_stream_pump = h.start_stream_pump
    sys = h.sys
    threading = h.threading
    time = h.time
    try:
        import sys as _sys
        _args = list(_sys.argv[1:] if argv is None else argv)
        if _args and _args[0] == 'safe-mode':
            _args = ['--safe-mode'] + _args[1:]
        _sf_flag = False
        while _args and _args[0] == '--safe-mode':
            _sf_flag = True
            _args = _args[1:]
        if _sf_flag:
            try:
                import gama_safemode as _sfm
                _sfm.apply_safe_mode()
                _plugin_scan(verbose=False)
                try:
                    _plugin_sync_tools()
                except Exception:
                    pass
            except Exception as _sfe:
                print('greska: --safe-mode nije primijenjen: %s' % str(_sfe)[:160], file=_sys.stderr)
                return 2
        if _args and _args[0] in ('version', '--version', '-V'):
            print('gama-harness %s' % _version())
            return 0
        if _args and _args[0] in ('run', 'ask'):
            from gama_cli_run import cli_run as _cli_run
            return _cli_run(_args[1:])
        if _args and _args[0] in ('onboard', 'wizard'):
            from gama_onboard import onboard as _onboard
            return _onboard(_args[1:])
        if _args and _args[0] == 'doctor':
            from gama_doctor import main as _gdmain
            return _gdmain(_args[1:])
        if _args and _args[0] in ('init', 'show'):
            from gama_config import main as _gcmain
            return _gcmain(_args)
        if _args and _args[0] == 'plugin':
            import gama_plugin_cli as _pcli
            try:
                return int(_pcli.main(_args[1:]))
            except SystemExit as _se:
                return int(_se.code or 0)
        if _args and _args[0] in ('serve', 'start'):
            _args = _args[1:]
        elif _args and (not _args[0].startswith('-')):
            print('gama-harness: unknown command %r (use: serve|run|onboard|plugin|version|doctor|init|show)' % _args[0], file=_sys.stderr)
            return 2
    except SystemExit:
        raise
    except Exception as _e:
        try:
            print('gama-harness cli: %s' % str(_e)[:160], file=sys.stderr)
        except Exception:
            pass
    try:
        import signal as _sig
        _sig.signal(_sig.SIGTERM, _sigterm_exit)
        _sig.signal(_sig.SIGINT, _sigterm_exit)
    except Exception:
        pass
    try:
        _install_faulthandler()
    except Exception:
        pass
    try:
        _sess_load()
        _sess_meta_load()
    except Exception:
        pass
    h.CONFIG = load_config()
    try:
        _sess_owners_load()
        _sess_owners_backfill()
        _plan_modes_load()
    except Exception:
        pass
    port = int(h.CONFIG.get('port', 7125))
    if _external_profile():
        os.environ.setdefault('GAMA_REQUIRE_TOKEN_LOOPBACK', '1')
    try:
        if os.path.exists(STOP_PATH):
            os.remove(STOP_PATH)
    except Exception:
        pass
    log('=' * 60)
    try:
        from gama_runtime_limits import snapshot_json as _lsj
        log('LIMITS_SNAPSHOT_V1: %s' % _lsj(subagent_timeout=_SUBAGENT_TIMEOUT, sandbox_level=_sandbox_level()))
    except Exception:
        pass
    if _external_profile():
        log('GAMACODE start port=%s model=%s base=%s' % (port, h.CONFIG.get('model'), h.CONFIG.get('llm_base')))
    else:
        log('GAMA Harness start port=%s model=%s base=%s hc=%s:%s' % (port, h.CONFIG.get('model'), h.CONFIG.get('llm_base'), h.CONFIG.get('hc_host'), h.CONFIG.get('hc_port')))

    def _warm():
        try:
            load_mcp_tools()
            try:
                _sw = str(os.environ.get('GAMA_LSP_SERENA_WARM', '0')).strip().lower()
                if _sw in ('1', 'true', 'on', 'yes'):
                    _threading.Thread(target=_lsp_warm, daemon=True).start()
            except Exception:
                pass
            try:
                threading.Thread(target=_external_defs, daemon=True).start()
            except Exception:
                pass
            _n = len(all_tools())
            if _external_profile():
                log('GAMACODE ready: %d tools' % _n)
            else:
                log('WARMUP_V1: MCP spremno (nasih=%d, eksternih=%d, ukupno alata=%d)' % (len(h.MCP_TOOLS or []), len(_external_defs() or []), _n))
                log('REGISTRY_CHK_V1: loaded=%s' % (_REGISTRY is not None))
            if _REGISTRY is not None:
                try:
                    _items = []
                    for t in all_tools():
                        fn = t.get('function') or {}
                        if fn.get('name'):
                            _items.append({'kind': 'tool', 'name': fn.get('name'), 'desc': (fn.get('description') or '')[:300], 'id': fn.get('name')})
                    try:
                        if SM is not None:
                            for s in SM._scan_skills():
                                if s.get('name'):
                                    _items.append({'kind': 'skill', 'name': s.get('name'), 'desc': (s.get('desc') or '')[:300], 'id': s.get('path')})
                    except Exception:
                        pass
                    _REGISTRY.get().build(_items)
                    if str(os.environ.get('GAMA_REG_VEC', '0')).lower() not in ('0', 'false', 'off', 'no'):
                        _REGISTRY.get().build_vectors()
                    log('REGISTRY_V1: %d stavki (tools+skills), vec=%s' % (len(_items), _REGISTRY.get().vready))
                except Exception as _exc:
                    log('REGISTRY_V1 greska: %s' % str(_re)[:150], 'error')
        except Exception as e:
            log('WARMUP_V1 greska: %s' % str(e)[:150], 'error')
    try:
        threading.Thread(target=_warm, daemon=True).start()
    except Exception:
        pass
    try:
        ThreadingHTTPServer.request_queue_size = 128
        server = ThreadingHTTPServer((_bind_host(), port), HarnessHandler)
    except Exception as e:
        log('Ne mogu bindati port %s: %s' % (port, e), 'error')
        return
    server.daemon_threads = True
    try:
        if getattr(sys, 'frozen', False) and str(os.environ.get('GAMACODE_OPEN_BROWSER', '1')).strip().lower() not in ('0', 'false', 'off', 'no'):

            def _open_ui_once():
                try:
                    time.sleep(1.2)
                    import webbrowser
                    webbrowser.open('http://127.0.0.1:%d/ui' % port)
                except Exception:
                    pass
            threading.Thread(target=_open_ui_once, daemon=True).start()
    except Exception:
        pass
    try:
        if not _external_profile() or str(os.environ.get('GAMA_FLEET_WARM', '0')).lower() in ('1', 'true', 'on', 'yes'):
            threading.Thread(target=_fleet_warm, daemon=True).start()
    except Exception:
        pass
    try:
        threading.Thread(target=_mcp_mgr, daemon=True).start()
    except Exception:
        pass

    def _warm_probe():
        try:
            _sql_start = time.time()
            _r = _local_sql('SELECT 1', 'appdb')
            log('WARMUP_SQL_V1: %.2fs ok=%s %s' % (time.time() - _sql_start, bool((_r or {}).get('ok')), str((_r or {}).get('err') or '')[:80]))
        except Exception as _e:
            log('WARMUP_SQL_V1 greska: %s' % str(_e)[:120], 'error')
        try:
            _hc_start = time.time()
            _h = hc('who', timeout=10)
            log('WARMUP_HC_V1: %.2fs ok=%s' % (time.time() - _hc_start, bool((_h or {}).get('ok')) if isinstance(_h, dict) else bool(_h)))
        except Exception as _e:
            log('WARMUP_HC_V1 greska: %s' % str(_e)[:120], 'error')
    try:
        if not _external_profile() or str(os.environ.get('GAMA_WARM_PROBE', '0')).lower() in ('1', 'true', 'on', 'yes'):
            threading.Thread(target=_warm_probe, daemon=True).start()
    except Exception:
        pass
    try:
        _start_hang_watchdog()
    except Exception:
        pass
    try:
        start_stream_pump()
    except Exception:
        pass
    try:
        threading.Thread(target=heartbeat_loop, daemon=True).start()
    except Exception:
        pass
    try:
        if not _external_profile() and h.CONFIG.get('eyes', True):
            threading.Thread(target=eyes_loop, daemon=True).start()
    except Exception:
        pass
    try:
        _nt3_sched_ensure()
    except Exception as _se:
        log('schedule startup: %s' % str(_se)[:120], 'warning')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            _tail_drain(5.0)
        except Exception:
            pass
        try:
            server.server_close()
        except Exception:
            pass
