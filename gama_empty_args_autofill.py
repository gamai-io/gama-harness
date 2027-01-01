"""Compatibility shim; implementation lives in gama_core.tools.empty_args_autofill.

Aliased in sys.modules so legacy `import gama_empty_args_autofill` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import empty_args_autofill as _impl
_sys.modules[__name__] = _impl
