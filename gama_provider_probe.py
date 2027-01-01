"""Compatibility shim; implementation lives in gama_core.runtime.provider_probe.

Aliased in sys.modules so legacy `import gama_provider_probe` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import provider_probe as _impl
_sys.modules[__name__] = _impl
