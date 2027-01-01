"""Compatibility shim; implementation lives in gama_core.tools.sc_p3_status.

Aliased in sys.modules so legacy `import gama_sc_p3_status` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import sc_p3_status as _impl
_sys.modules[__name__] = _impl
