"""Compatibility shim; implementation lives in gama_core.business.ponuda_execute.

Aliased in sys.modules so legacy `import gama_ponuda_execute` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import ponuda_execute as _impl
_sys.modules[__name__] = _impl
