"""Compatibility shim; implementation lives in gama_core.integrations.opencode_tool.

Aliased in sys.modules so legacy `import gama_opencode_tool` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import opencode_tool as _impl
_sys.modules[__name__] = _impl
