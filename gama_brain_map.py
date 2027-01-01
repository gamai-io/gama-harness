"""Compatibility shim; implementation lives in gama_core.memory.brain_map.

Aliased in sys.modules so legacy `import gama_brain_map` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.memory import brain_map as _impl
_sys.modules[__name__] = _impl
