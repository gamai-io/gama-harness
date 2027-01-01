"""Compatibility shim; implementation lives in gama_core.runtime.session_tree.

Aliased in sys.modules so legacy `import gama_session_tree` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import session_tree as _impl
_sys.modules[__name__] = _impl
