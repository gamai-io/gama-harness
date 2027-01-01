"""Compatibility shim; implementation lives in gama_core.sessions.sess_persist_locked.

Aliased in sys.modules so legacy `import gama_sess_persist_locked` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import sess_persist_locked as _impl
_sys.modules[__name__] = _impl
