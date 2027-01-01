"""Compatibility shim; implementation lives in gama_core.sessions.session_recap_build.

Aliased in sys.modules so legacy `import gama_session_recap_build` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import session_recap_build as _impl
_sys.modules[__name__] = _impl
