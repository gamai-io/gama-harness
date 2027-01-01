"""Compatibility shim; implementation lives in gama_core.validation.output_validator.

Aliased in sys.modules so legacy `import gama_output_validator` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import output_validator as _impl
_sys.modules[__name__] = _impl
