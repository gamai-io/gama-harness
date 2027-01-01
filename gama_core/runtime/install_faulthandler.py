"""Extracted from gama_harness (_install_faulthandler) into gama_core.runtime.install_faulthandler; live harness context resolved at call time."""


def _install_faulthandler(harness):
    h = harness
    threading = h.threading
    try:
        import faulthandler
        faulthandler.enable()
        try:
            import signal as _fh_sig
            if threading.current_thread() is threading.main_thread():
                faulthandler.register(_fh_sig.SIGUSR1, all_threads=True)
        except Exception:
            pass
        return True
    except Exception:
        return False

