"""Compatibility shim; implementation lives in gama_core.storage.rewind.

Aliased in sys.modules so legacy `import gama_rewind` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import rewind as _impl
_sys.modules[__name__] = _impl
