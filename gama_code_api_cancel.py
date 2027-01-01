"""Compatibility shim; implementation lives in gama_core.tools.code_api_cancel.

Aliased in sys.modules so legacy `import gama_code_api_cancel` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import code_api_cancel as _impl
_sys.modules[__name__] = _impl
