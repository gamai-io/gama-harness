"""Compatibility shim; implementation lives in gama_core.validation.contract.

Aliased in sys.modules so legacy `import gama_contract` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import contract as _impl
_sys.modules[__name__] = _impl
