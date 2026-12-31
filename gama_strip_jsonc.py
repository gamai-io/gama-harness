"""Compatibility shim; implementation lives in gama_core.parsers.strip_jsonc.

Aliased in sys.modules so legacy `import gama_strip_jsonc` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import strip_jsonc as _impl
_sys.modules[__name__] = _impl
