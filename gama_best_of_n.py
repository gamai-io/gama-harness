"""Compatibility shim; implementation lives in gama_core.agent.best_of_n.

Aliased in sys.modules so legacy `import gama_best_of_n` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import best_of_n as _impl
_sys.modules[__name__] = _impl
