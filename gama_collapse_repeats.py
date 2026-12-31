"""Compatibility shim; implementation lives in gama_core.parsers.collapse_repeats.

Aliased in sys.modules so legacy `import gama_collapse_repeats` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import collapse_repeats as _impl
_sys.modules[__name__] = _impl
