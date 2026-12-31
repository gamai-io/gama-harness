"""Compatibility shim; implementation lives in gama_core.utils.try_fast_math_check.

Aliased in sys.modules so legacy `import gama_try_fast_math_check` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import try_fast_math_check as _impl
_sys.modules[__name__] = _impl
