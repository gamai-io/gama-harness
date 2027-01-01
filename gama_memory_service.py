"""Compatibility shim; implementation lives in gama_core.storage.memory_service.

Aliased in sys.modules so legacy `import gama_memory_service` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import memory_service as _impl
_sys.modules[__name__] = _impl
