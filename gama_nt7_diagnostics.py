"""Compatibility shim; implementation lives in gama_core.tools.nt7_diagnostics.

Aliased in sys.modules so legacy `import gama_nt7_diagnostics` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt7_diagnostics as _impl
_sys.modules[__name__] = _impl
