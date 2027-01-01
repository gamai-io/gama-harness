"""Compatibility shim; implementation lives in gama_core.validation.strip_unverified_sources.

Aliased in sys.modules so legacy `import gama_strip_unverified_sources` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import strip_unverified_sources as _impl
_sys.modules[__name__] = _impl
