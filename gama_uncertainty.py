"""Compatibility shim; implementation lives in gama_core.text.uncertainty.

Aliased in sys.modules so legacy `import gama_uncertainty` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import uncertainty as _impl
_sys.modules[__name__] = _impl
