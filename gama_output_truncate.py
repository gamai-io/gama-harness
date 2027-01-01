"""Compatibility shim; implementation lives in gama_core.validation.output_truncate.

Aliased in sys.modules so legacy `import gama_output_truncate` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import output_truncate as _impl
_sys.modules[__name__] = _impl
