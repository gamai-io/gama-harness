"""Compatibility shim; implementation lives in gama_core.tools.nt_autofix.

Aliased in sys.modules so legacy `import gama_nt_autofix` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt_autofix as _impl
_sys.modules[__name__] = _impl
