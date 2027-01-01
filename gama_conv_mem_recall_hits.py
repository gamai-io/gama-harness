"""Compatibility shim; implementation lives in gama_core.sessions.conv_mem_recall_hits.

Aliased in sys.modules so legacy `import gama_conv_mem_recall_hits` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import conv_mem_recall_hits as _impl
_sys.modules[__name__] = _impl
