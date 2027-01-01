"""Compatibility shim; implementation lives in gama_core.validation.patch_mode.

Aliased in sys.modules so legacy `import gama_patch_mode` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import patch_mode as _impl
_sys.modules[__name__] = _impl
