"""Compatibility shim; implementation lives in gama_core.sessions.session_ops.

Aliased in sys.modules so legacy `import gama_session_ops` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import session_ops as _impl
_sys.modules[__name__] = _impl
