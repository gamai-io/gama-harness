"""Compatibility shim; implementation lives in gama_core.agent.supervisor_summary.

Aliased in sys.modules so legacy `import gama_supervisor_summary` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import supervisor_summary as _impl
_sys.modules[__name__] = _impl
