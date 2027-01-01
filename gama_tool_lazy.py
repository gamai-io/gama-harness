"""Compatibility shim; implementation lives in gama_core.runtime.tool_lazy.

Aliased in sys.modules so legacy `import gama_tool_lazy` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import tool_lazy as _impl
_sys.modules[__name__] = _impl
