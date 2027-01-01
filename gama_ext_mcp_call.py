"""Compatibility shim; implementation lives in gama_core.runtime.ext_mcp_call.

Aliased in sys.modules so legacy `import gama_ext_mcp_call` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import ext_mcp_call as _impl
_sys.modules[__name__] = _impl
