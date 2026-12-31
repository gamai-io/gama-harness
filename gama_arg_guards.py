"""Compatibility shim; implementation lives in gama_core.utils.arg_guards.

Aliased in sys.modules so legacy `import gama_arg_guards` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import arg_guards as _impl
_sys.modules[__name__] = _impl
