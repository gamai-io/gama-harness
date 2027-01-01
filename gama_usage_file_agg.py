"""Compatibility shim; implementation lives in gama_core.storage.usage_file_agg.

Aliased in sys.modules so legacy `import gama_usage_file_agg` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import usage_file_agg as _impl
_sys.modules[__name__] = _impl
