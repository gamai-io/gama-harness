"""Compatibility shim; implementation lives in gama_core.media.nt5_office.

Aliased in sys.modules so legacy `import gama_nt5_office` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import nt5_office as _impl
_sys.modules[__name__] = _impl
