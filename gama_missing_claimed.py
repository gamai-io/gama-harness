"""Compatibility shim; implementation lives in gama_core.tools.missing_claimed.

Aliased in sys.modules so legacy `import gama_missing_claimed` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import missing_claimed as _impl
_sys.modules[__name__] = _impl
