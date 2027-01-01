"""Compatibility shim; implementation lives in gama_core.memory.mem_hits.

Aliased in sys.modules so legacy `import gama_mem_hits` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.memory import mem_hits as _impl
_sys.modules[__name__] = _impl
