"""Compatibility shim; implementation lives in gama_core.security.sql_guard.

Aliased in sys.modules so legacy `import gama_sql_guard` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import sql_guard as _impl
_sys.modules[__name__] = _impl
