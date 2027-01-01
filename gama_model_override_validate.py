"""Compatibility shim; implementation lives in gama_core.llm.model_override_validate.

Aliased in sys.modules so legacy `import gama_model_override_validate` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import model_override_validate as _impl
_sys.modules[__name__] = _impl
