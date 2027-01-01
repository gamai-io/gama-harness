"""Compatibility shim; implementation lives in gama_core.tools.testgen.

Aliased in sys.modules so legacy `import gama_testgen` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import testgen as _impl
_sys.modules[__name__] = _impl
