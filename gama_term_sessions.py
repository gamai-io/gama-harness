"""Compatibility shim; implementation lives in gama_core.sessions.term_sessions.

Aliased in sys.modules so legacy `import gama_term_sessions` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import term_sessions as _impl
_sys.modules[__name__] = _impl
