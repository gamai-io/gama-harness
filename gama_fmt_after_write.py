"""Compatibility shim; implementation lives in gama_core.tools.fmt_after_write.

Aliased in sys.modules so legacy `import gama_fmt_after_write` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import fmt_after_write as _impl
_sys.modules[__name__] = _impl
