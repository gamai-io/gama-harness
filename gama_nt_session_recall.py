"""Compatibility shim; implementation lives in gama_core.tools.nt_session_recall.

Aliased in sys.modules so legacy `import gama_nt_session_recall` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt_session_recall as _impl
_sys.modules[__name__] = _impl
