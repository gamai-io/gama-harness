"""Compatibility shim; implementation lives in gama_core.tools.schema_check.

Aliased in sys.modules so legacy `import gama_schema_check` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import schema_check as _impl
_sys.modules[__name__] = _impl
