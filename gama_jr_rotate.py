"""Compatibility shim; implementation lives in gama_core.storage.jr_rotate.

Aliased in sys.modules so legacy `import gama_jr_rotate` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import jr_rotate as _impl
_sys.modules[__name__] = _impl
