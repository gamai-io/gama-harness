"""Compatibility shim; implementation lives in gama_core.parsers.cache_prefix_reorder.

Aliased in sys.modules so legacy `import gama_cache_prefix_reorder` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import cache_prefix_reorder as _impl
_sys.modules[__name__] = _impl
