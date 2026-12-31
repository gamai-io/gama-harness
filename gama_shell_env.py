"""Compatibility shim; implementation lives in gama_core.security.shell_env.

Aliased in sys.modules so legacy `import gama_shell_env` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import shell_env as _impl
_sys.modules[__name__] = _impl
