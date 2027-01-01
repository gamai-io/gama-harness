"""Compatibility shim; implementation lives in gama_core.tools.nt4_hc_bg.

Aliased in sys.modules so legacy `import gama_nt4_hc_bg` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt4_hc_bg as _impl
_sys.modules[__name__] = _impl
