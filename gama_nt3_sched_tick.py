"""Compatibility shim; implementation lives in gama_core.tools.nt3_sched_tick.

Aliased in sys.modules so legacy `import gama_nt3_sched_tick` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt3_sched_tick as _impl
_sys.modules[__name__] = _impl
