"""Compatibility shim; implementation lives in gama_core.runtime.sandbox_policy.

Aliased in sys.modules so legacy `import gama_sandbox_policy` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import sandbox_policy as _impl
_sys.modules[__name__] = _impl
