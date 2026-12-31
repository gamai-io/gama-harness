"""Compatibility shim; implementation lives in gama_core.parsers.udiff_parse.

Aliased in sys.modules so legacy `import gama_udiff_parse` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import udiff_parse as _impl
_sys.modules[__name__] = _impl
