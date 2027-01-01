"""Compatibility shim; implementation lives in gama_core.media.native_chart.

Aliased in sys.modules so legacy `import gama_native_chart` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.media import native_chart as _impl
_sys.modules[__name__] = _impl
