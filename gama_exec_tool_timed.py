"""Compatibility shim; implementation lives in gama_core.tools.exec_tool_timed.

Aliased in sys.modules so legacy `import gama_exec_tool_timed` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import exec_tool_timed as _impl
_sys.modules[__name__] = _impl
