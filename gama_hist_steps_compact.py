"""Compatibility shim; implementation lives in gama_core.parsers.hist_steps_compact.

Aliased in sys.modules so legacy `import gama_hist_steps_compact` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import hist_steps_compact as _impl
_sys.modules[__name__] = _impl
