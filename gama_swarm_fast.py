"""Compatibility shim; implementation lives in gama_core.fastpath.swarm_fast.

Aliased in sys.modules so legacy `import gama_swarm_fast` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.fastpath import swarm_fast as _impl
_sys.modules[__name__] = _impl
