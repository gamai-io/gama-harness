"""Compatibility shim; implementation lives in gama_core.tools.tool_subagent_cancel.

Aliased in sys.modules so legacy `import gama_tool_subagent_cancel` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import tool_subagent_cancel as _impl
_sys.modules[__name__] = _impl
