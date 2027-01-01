"""Compatibility shim; implementation lives in gama_core.validation.review_run.

Aliased in sys.modules so legacy `import gama_review_run` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import review_run as _impl
_sys.modules[__name__] = _impl
