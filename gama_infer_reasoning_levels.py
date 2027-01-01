"""Compatibility shim; implementation lives in gama_core.llm.infer_reasoning_levels.

Aliased in sys.modules so legacy `import gama_infer_reasoning_levels` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import infer_reasoning_levels as _impl
_sys.modules[__name__] = _impl
