"""Compatibility shim; implementation lives in gama_core.security.brain_auth.

Aliased in sys.modules so legacy `import gama_brain_auth` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import brain_auth as _impl
_sys.modules[__name__] = _impl
