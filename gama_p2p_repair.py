"""Compatibility shim; implementation lives in gama_core.runtime.p2p_repair.

Aliased in sys.modules so legacy `import gama_p2p_repair` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import p2p_repair as _impl
_sys.modules[__name__] = _impl
