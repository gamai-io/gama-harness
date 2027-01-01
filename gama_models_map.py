"""Compatibility shim; implementation lives in gama_core.llm.models_map.

Aliased in sys.modules so legacy `import gama_models_map` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import models_map as _impl
_sys.modules[__name__] = _impl
