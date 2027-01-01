"""Compatibility shim; implementation lives in gama_core.sessions.session_cost_24h.

Aliased in sys.modules so legacy `import gama_session_cost_24h` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import session_cost_24h as _impl
_sys.modules[__name__] = _impl
