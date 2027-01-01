"""Compatibility shim; implementation lives in gama_core.tools.exec_plan.

Aliased in sys.modules so legacy `import gama_exec_plan` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import exec_plan as _impl
_sys.modules[__name__] = _impl
