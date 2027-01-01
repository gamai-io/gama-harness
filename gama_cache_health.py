"""Compatibility shim; implementation lives in gama_core.storage.cache_health.

Aliased in sys.modules so legacy `import gama_cache_health` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import cache_health as _impl
_sys.modules[__name__] = _impl
