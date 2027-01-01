"""Compatibility shim; implementation lives in gama_core.sessions.hist_record.

Aliased in sys.modules so legacy `import gama_hist_record` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import hist_record as _impl
_sys.modules[__name__] = _impl
