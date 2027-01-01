"""Compatibility shim; implementation lives in gama_core.tools.tool_research.

Aliased in sys.modules so legacy `import gama_tool_research` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import tool_research as _impl
_sys.modules[__name__] = _impl
