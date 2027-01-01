"""Compatibility shim; implementation lives in gama_core.storage.ct_shell_targets.

Aliased in sys.modules so legacy `import gama_ct_shell_targets` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.storage import ct_shell_targets as _impl
_sys.modules[__name__] = _impl
