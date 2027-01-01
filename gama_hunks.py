"""Compatibility shim; implementation lives in gama_core.validation.hunks.

Aliased in sys.modules so legacy `import gama_hunks` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import hunks as _impl
_sys.modules[__name__] = _impl
