"""Compatibility shim; implementation lives in gama_core.validation.skeleton_make.

Aliased in sys.modules so legacy `import gama_skeleton_make` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import skeleton_make as _impl
_sys.modules[__name__] = _impl
