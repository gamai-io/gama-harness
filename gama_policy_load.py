"""Compatibility shim; implementation lives in gama_core.security.policy_load.

Aliased in sys.modules so legacy `import gama_policy_load` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.security import policy_load as _impl
_sys.modules[__name__] = _impl
