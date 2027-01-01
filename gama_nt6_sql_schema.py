"""Compatibility shim; implementation lives in gama_core.tools.nt6_sql_schema.

Aliased in sys.modules so legacy `import gama_nt6_sql_schema` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt6_sql_schema as _impl
_sys.modules[__name__] = _impl
