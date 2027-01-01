"""Compatibility shim; implementation lives in gama_core.tools.file_put_blocked.

Aliased in sys.modules so legacy `import gama_file_put_blocked` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import file_put_blocked as _impl
_sys.modules[__name__] = _impl
