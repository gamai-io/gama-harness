"""Compatibility shim; implementation lives in gama_core.tools.sc_file_from_result.

Aliased in sys.modules so legacy `import gama_sc_file_from_result` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import sc_file_from_result as _impl
_sys.modules[__name__] = _impl
