"""Compatibility shim; implementation lives in gama_core.utils.model_ids.

Aliased in sys.modules so legacy `import gama_model_ids` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.utils import model_ids as _impl
_sys.modules[__name__] = _impl
