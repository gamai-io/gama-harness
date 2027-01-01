"""Compatibility shim; implementation lives in gama_core.fastpath.try_fast_schedule_list.

Aliased in sys.modules so legacy `import gama_try_fast_schedule_list` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.fastpath import try_fast_schedule_list as _impl
_sys.modules[__name__] = _impl
