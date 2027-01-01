"""Compatibility shim; implementation lives in gama_core.security.sandbox_cmd_list.

Aliased in sys.modules so legacy `import gama_sandbox_cmd_list` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import sandbox_cmd_list as _impl
_sys.modules[__name__] = _impl
