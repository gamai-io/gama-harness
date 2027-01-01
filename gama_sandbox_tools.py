"""Compatibility shim; implementation lives in gama_core.security.sandbox_tools.

Aliased in sys.modules so legacy `import gama_sandbox_tools` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import sandbox_tools as _impl
_sys.modules[__name__] = _impl
