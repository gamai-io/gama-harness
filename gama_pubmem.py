"""Compatibility shim; implementation lives in gama_core.storage.pubmem.

Aliased in sys.modules so legacy `import gama_pubmem` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import pubmem as _impl
_sys.modules[__name__] = _impl
