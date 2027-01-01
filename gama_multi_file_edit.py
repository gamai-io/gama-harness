"""Compatibility shim; implementation lives in gama_core.tools.multi_file_edit.

Aliased in sys.modules so legacy `import gama_multi_file_edit` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import multi_file_edit as _impl
_sys.modules[__name__] = _impl
