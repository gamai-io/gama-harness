"""Compatibility shim; implementation lives in gama_core.validation.review_det_answer.

Aliased in sys.modules so legacy `import gama_review_det_answer` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import review_det_answer as _impl
_sys.modules[__name__] = _impl
