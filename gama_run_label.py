"""Compatibility shim; implementation lives in gama_core.parsers.run_label.

Aliased in sys.modules so legacy `import gama_run_label` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import run_label as _impl
_sys.modules[__name__] = _impl
