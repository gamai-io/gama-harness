"""Compatibility shim; implementation lives in gama_core.media.ifc_tool.

Aliased in sys.modules so legacy `import gama_ifc_tool` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import ifc_tool as _impl
_sys.modules[__name__] = _impl
