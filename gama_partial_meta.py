"""Compatibility shim; implementation lives in gama_core.text.partial_meta.

Aliased in sys.modules so legacy `import gama_partial_meta` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import partial_meta as _impl
_sys.modules[__name__] = _impl
