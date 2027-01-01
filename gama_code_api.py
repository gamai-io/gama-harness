"""Compatibility shim; implementation lives in gama_core.integrations.code_api.

Aliased in sys.modules so legacy `import gama_code_api` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import code_api as _impl
_sys.modules[__name__] = _impl
