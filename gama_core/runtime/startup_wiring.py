"""Startup/optional-import wiring extracted from gama_harness.py (2027-01-01)."""
import atexit
import os
import threading


def load_pubmem(harness):
    try:
        import gama_pubmem as _PUBMEM
        harness._PUBMEM = _PUBMEM
    except Exception:
        harness._PUBMEM = None


def load_hooks(harness):
    try:
        import gama_hooks as _HK
        _HK_HOOKS = _HK.load_hooks()
        harness._HK = _HK
        harness._HK_HOOKS = _HK_HOOKS
    except Exception:
        harness._HK = None
        harness._HK_HOOKS = {}


def load_skillmem(harness):
    try:
        import gama_skillmem as SM
        harness.SM = SM
    except Exception:
        harness.SM = None


def load_ssh(harness):
    try:
        import gama_ssh
        harness.gama_ssh = gama_ssh
        harness.SSH = gama_ssh.SSHPool()
    except Exception:
        if "gama_ssh" not in locals():
            harness.gama_ssh = None
        harness.SSH = None


def load_resources(harness):
    try:
        import gama_resources as RES
        harness.RES = RES
    except Exception:
        harness.RES = None


def load_hands(harness):
    try:
        import gama_hands as HANDS
        harness.HANDS = HANDS
    except Exception:
        harness.HANDS = None


def init_data_dir(harness):
    WORKDIR = getattr(harness, "WORKDIR", os.getcwd())
    try:
        _gdd_env = str(os.environ.get("GAMA_DATA_DIR") or "").strip()
        _gsd_env = str(os.environ.get("GAMA_STATE_DIR") or "").strip()
        harness._gdd_env = _gdd_env
        harness._state_dir_env = _gsd_env
        if _gdd_env:
            DATA_DIR = os.path.abspath(os.path.expanduser(_gdd_env))
        elif _gsd_env:
            DATA_DIR = os.path.abspath(os.path.expanduser(_gsd_env))
        else:
            DATA_DIR = WORKDIR
        if DATA_DIR != WORKDIR:
            os.makedirs(DATA_DIR, exist_ok=True)
    except Exception:
        DATA_DIR = WORKDIR
    harness.DATA_DIR = DATA_DIR


def ensure_agents_dir(harness):
    try:
        if (not os.path.isdir(os.path.join(harness._GAMA_AGENTS_DIR, "memory"))
                and os.path.isdir(os.path.expanduser("~/.agents/memory"))):
            harness._GAMA_AGENTS_DIR = os.path.expanduser("~/.agents")
    except Exception:
        pass


def load_costguard(harness):
    try:
        import gama_costguard as _COSTG
        harness._COSTG = _COSTG
    except Exception:
        harness._COSTG = None


def register_atexit(harness):
    try:
        atexit.register(harness._ct_index_flush)
        harness._atexit = atexit
    except Exception:
        pass


def init_plugin_paths(harness):
    if os.environ.get("GAMA_PLUGIN_DIR"):
        harness.PLUGIN_DIR = str(os.environ.get("GAMA_PLUGIN_DIR"))
        harness._PLUGINS_DISABLED_PATH = os.environ.get("GAMA_PLUGINS_DISABLED") or os.path.join(
            os.path.dirname(harness.PLUGIN_DIR.rstrip("/") or "/"), "_plugins_disabled.json")
    else:
        harness.PLUGIN_DIR = os.path.join(harness._HERE_DIR, "plugins")
        harness._PLUGINS_DISABLED_PATH = os.environ.get("GAMA_PLUGINS_DISABLED") or os.path.join(
            harness._HERE_DIR, "_plugins_disabled.json")


def start_lsp_warmup(harness):
    if str(os.environ.get("GAMA_LSP_WARMUP", "1")).strip().lower() not in ("0", "false", "off", "no"):
        try:
            threading.Thread(target=harness._lsp_warmup, daemon=True, name="lsp-warm").start()
        except Exception:
            pass


def load_telemetry(harness):
    try:
        import gama_telemetry as _TELE
        harness._TELE = _TELE
    except Exception:
        harness._TELE = None


def register_calc_tool(harness):
    try:
        from gama_tools.registry import register as _reg_calc
        harness._reg_calc = _reg_calc
        _reg_calc("calc", harness._calc_tool)
    except Exception:
        pass
