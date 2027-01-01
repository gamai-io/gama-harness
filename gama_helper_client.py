"""Compatibility shim; implementation lives in gama_core.runtime.helper_client.

Aliased in sys.modules so legacy `import gama_helper_client` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import helper_client as _impl
_sys.modules[__name__] = _impl
