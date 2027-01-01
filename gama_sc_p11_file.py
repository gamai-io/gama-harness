"""Compatibility shim; implementation lives in gama_core.tools.sc_p11_file.

Aliased in sys.modules so legacy `import gama_sc_p11_file` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import sc_p11_file as _impl
_sys.modules[__name__] = _impl
