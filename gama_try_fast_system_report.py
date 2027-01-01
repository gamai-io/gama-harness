"""Compatibility shim; implementation lives in gama_core.fastpath.try_fast_system_report.

Aliased in sys.modules so legacy `import gama_try_fast_system_report` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.fastpath import try_fast_system_report as _impl
_sys.modules[__name__] = _impl
