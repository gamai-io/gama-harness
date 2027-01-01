"""Compatibility shim; implementation lives in gama_core.tools.nt_office_edit.

Aliased in sys.modules so legacy `import gama_nt_office_edit` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import nt_office_edit as _impl
_sys.modules[__name__] = _impl
