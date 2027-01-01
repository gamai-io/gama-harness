"""Compatibility shim; implementation lives in gama_core.agent.stop_apply.

Aliased in sys.modules so legacy `import gama_stop_apply` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import stop_apply as _impl
_sys.modules[__name__] = _impl
