"""Compatibility shim; implementation lives in gama_core.runtime.providers.

Aliased in sys.modules so legacy `import gama_providers` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import providers as _impl
_sys.modules[__name__] = _impl
