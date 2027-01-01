"""Compatibility shim; implementation lives in gama_core.validation.mcp_compat.

Aliased in sys.modules so legacy `import gama_mcp_compat` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import mcp_compat as _impl
_sys.modules[__name__] = _impl
