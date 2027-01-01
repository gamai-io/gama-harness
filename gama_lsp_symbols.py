"""Compatibility shim; implementation lives in gama_core.tools.lsp_symbols.

Aliased in sys.modules so legacy `import gama_lsp_symbols` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import lsp_symbols as _impl
_sys.modules[__name__] = _impl
