"""Compatibility shim; implementation lives in gama_core.text.lang.

Aliased in sys.modules so legacy `import gama_lang` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import lang as _impl
_sys.modules[__name__] = _impl
