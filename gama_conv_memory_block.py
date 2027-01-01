"""Compatibility shim; implementation lives in gama_core.sessions.conv_memory_block.

Aliased in sys.modules so legacy `import gama_conv_memory_block` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import conv_memory_block as _impl
_sys.modules[__name__] = _impl
