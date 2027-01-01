"""Compatibility shim; implementation lives in gama_core.validation.content_ok.

Aliased in sys.modules so legacy `import gama_content_ok` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import content_ok as _impl
_sys.modules[__name__] = _impl
