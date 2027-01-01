"""Compatibility shim; implementation lives in gama_core.memory.memory_context.

Aliased in sys.modules so legacy `import gama_memory_context` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.memory import memory_context as _impl
_sys.modules[__name__] = _impl
