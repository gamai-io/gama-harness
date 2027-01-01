"""Compatibility shim; implementation lives in gama_core.runtime.update_write_script.

Aliased in sys.modules so legacy `import gama_update_write_script` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import update_write_script as _impl
_sys.modules[__name__] = _impl
