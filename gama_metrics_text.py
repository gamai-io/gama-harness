"""Compatibility shim; implementation lives in gama_core.runtime.metrics_text.

Aliased in sys.modules so legacy `import gama_metrics_text` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import metrics_text as _impl
_sys.modules[__name__] = _impl
