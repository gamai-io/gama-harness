"""Compatibility shim; implementation lives in gama_core.parsers.read_limited_bytes.

Aliased in sys.modules so legacy `import gama_read_limited_bytes` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import read_limited_bytes as _impl
_sys.modules[__name__] = _impl
