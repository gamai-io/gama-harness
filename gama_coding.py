"""Compatibility shim; implementation lives in gama_core.integrations.coding.

Aliased in sys.modules so legacy `import gama_coding` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import coding as _impl
_sys.modules[__name__] = _impl
