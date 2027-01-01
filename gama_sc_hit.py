"""Compatibility shim; implementation lives in gama_core.tools.sc_hit.

Aliased in sys.modules so legacy `import gama_sc_hit` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import sc_hit as _impl
_sys.modules[__name__] = _impl
