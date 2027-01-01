"""Compatibility shim; implementation lives in gama_core.runtime.load_config.

Aliased in sys.modules so legacy `import gama_load_config` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import load_config as _impl
_sys.modules[__name__] = _impl
