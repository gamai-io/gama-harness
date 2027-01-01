"""Compatibility shim; implementation lives in gama_core.storage.ct_tool_changes.

Aliased in sys.modules so legacy `import gama_ct_tool_changes` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import ct_tool_changes as _impl
_sys.modules[__name__] = _impl
