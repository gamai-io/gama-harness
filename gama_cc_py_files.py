"""Compatibility shim; implementation lives in gama_core.runtime.cc_py_files.

Aliased in sys.modules so legacy `import gama_cc_py_files` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import cc_py_files as _impl
_sys.modules[__name__] = _impl
