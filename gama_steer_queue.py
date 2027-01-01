"""Compatibility shim; implementation lives in gama_core.sessions.steer_queue.

Aliased in sys.modules so legacy `import gama_steer_queue` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import steer_queue as _impl
_sys.modules[__name__] = _impl
