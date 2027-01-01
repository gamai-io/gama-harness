"""Compatibility shim; implementation lives in gama_core.tools.required_tool_names.

Aliased in sys.modules so legacy `import gama_required_tool_names` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import required_tool_names as _impl
_sys.modules[__name__] = _impl
