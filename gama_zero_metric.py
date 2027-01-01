"""Compatibility shim; implementation lives in gama_core.runtime.zero_metric.

Aliased in sys.modules so legacy `import gama_zero_metric` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import zero_metric as _impl
_sys.modules[__name__] = _impl
