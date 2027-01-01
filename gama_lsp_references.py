"""Compatibility shim; implementation lives in gama_core.tools.lsp_references.

Aliased in sys.modules so legacy `import gama_lsp_references` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import lsp_references as _impl
_sys.modules[__name__] = _impl
