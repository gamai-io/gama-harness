"""Compatibility shim; implementation lives in gama_core.business.zbroj.

Aliased in sys.modules so legacy `import gama_zbroj` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import zbroj as _impl
_sys.modules[__name__] = _impl
