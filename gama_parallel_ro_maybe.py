"""Compatibility shim; implementation lives in gama_core.tools.parallel_ro_maybe.

Aliased in sys.modules so legacy `import gama_parallel_ro_maybe` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import parallel_ro_maybe as _impl
_sys.modules[__name__] = _impl
