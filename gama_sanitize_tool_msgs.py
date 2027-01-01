"""Compatibility shim; implementation lives in gama_core.validation.sanitize_tool_msgs.

Aliased in sys.modules so legacy `import gama_sanitize_tool_msgs` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import sanitize_tool_msgs as _impl
_sys.modules[__name__] = _impl
