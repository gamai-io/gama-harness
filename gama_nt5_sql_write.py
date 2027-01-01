"""Compatibility shim; implementation lives in gama_core.tools.nt5_sql_write.

Aliased in sys.modules so legacy `import gama_nt5_sql_write` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt5_sql_write as _impl
_sys.modules[__name__] = _impl
