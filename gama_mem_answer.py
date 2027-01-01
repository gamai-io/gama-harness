"""Compatibility shim; implementation lives in gama_core.memory.mem_answer.

Aliased in sys.modules so legacy `import gama_mem_answer` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.memory import mem_answer as _impl
_sys.modules[__name__] = _impl
