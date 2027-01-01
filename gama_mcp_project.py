"""Compatibility shim; implementation lives in gama_core.mcp.mcp_project.

Aliased in sys.modules so legacy `import gama_mcp_project` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.mcp import mcp_project as _impl
_sys.modules[__name__] = _impl
