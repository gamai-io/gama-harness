"""Compatibility shim; implementation lives in gama_core.runtime.health_payload.

Aliased in sys.modules so legacy `import gama_health_payload` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import health_payload as _impl
_sys.modules[__name__] = _impl
