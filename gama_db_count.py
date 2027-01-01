"""Compatibility shim; implementation lives in gama_core.tools.db_count.

Aliased in sys.modules so legacy `import gama_db_count` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import db_count as _impl
_sys.modules[__name__] = _impl
