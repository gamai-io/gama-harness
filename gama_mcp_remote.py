"""Compatibility shim; implementation lives in gama_core.mcp.mcp_remote.

Aliased in sys.modules so legacy `import gama_mcp_remote` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.mcp import mcp_remote as _impl
_sys.modules[__name__] = _impl
