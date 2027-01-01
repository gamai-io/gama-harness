"""Compatibility shim; implementation lives in gama_core.sessions.sess_import.

Aliased in sys.modules so legacy `import gama_sess_import` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import sess_import as _impl
_sys.modules[__name__] = _impl
