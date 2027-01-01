"""Compatibility shim; implementation lives in gama_core.memory.mem_fuzzy.

Aliased in sys.modules so legacy `import gama_mem_fuzzy` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.memory import mem_fuzzy as _impl
_sys.modules[__name__] = _impl
