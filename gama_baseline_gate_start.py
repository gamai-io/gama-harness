"""Compatibility shim; implementation lives in gama_core.runtime.baseline_gate_start.

Aliased in sys.modules so legacy `import gama_baseline_gate_start` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import baseline_gate_start as _impl
_sys.modules[__name__] = _impl
