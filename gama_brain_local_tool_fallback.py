"""Compatibility shim; implementation lives in gama_core.memory.brain_local_tool_fallback.

Aliased in sys.modules so legacy `import gama_brain_local_tool_fallback` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.memory import brain_local_tool_fallback as _impl
_sys.modules[__name__] = _impl
