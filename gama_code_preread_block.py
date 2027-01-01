"""Compatibility shim; implementation lives in gama_core.tools.code_preread_block.

Aliased in sys.modules so legacy `import gama_code_preread_block` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import code_preread_block as _impl
_sys.modules[__name__] = _impl
