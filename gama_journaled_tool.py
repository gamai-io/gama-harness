"""Compatibility shim; implementation lives in gama_core.storage.journaled_tool.

Aliased in sys.modules so legacy `import gama_journaled_tool` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import journaled_tool as _impl
_sys.modules[__name__] = _impl
