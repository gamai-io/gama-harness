"""Compatibility shim; implementation lives in gama_core.tools.local_sql_inner.

Aliased in sys.modules so legacy `import gama_local_sql_inner` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import local_sql_inner as _impl
_sys.modules[__name__] = _impl
