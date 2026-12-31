"""Compatibility shim; implementation lives in gama_core.utils.rg2_patch_from_changes.

Aliased in sys.modules so legacy `import gama_rg2_patch_from_changes` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import rg2_patch_from_changes as _impl
_sys.modules[__name__] = _impl
