"""Compatibility shim; implementation lives in gama_core.tools.nt3_schedule.

Aliased in sys.modules so legacy `import gama_nt3_schedule` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt3_schedule as _impl
_sys.modules[__name__] = _impl
