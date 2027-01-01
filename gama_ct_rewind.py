"""Compatibility shim; implementation lives in gama_core.storage.ct_rewind.

Aliased in sys.modules so legacy `import gama_ct_rewind` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import ct_rewind as _impl
_sys.modules[__name__] = _impl
