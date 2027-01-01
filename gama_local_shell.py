"""Compatibility shim; implementation lives in gama_core.tools.local_shell.

Aliased in sys.modules so legacy `import gama_local_shell` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import local_shell as _impl
_sys.modules[__name__] = _impl
