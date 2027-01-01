"""Compatibility shim; implementation lives in gama_core.text.clean_answer_meta.

Aliased in sys.modules so legacy `import gama_clean_answer_meta` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import clean_answer_meta as _impl
_sys.modules[__name__] = _impl
