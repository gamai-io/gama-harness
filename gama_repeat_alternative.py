"""Compatibility shim; implementation lives in gama_core.agent.repeat_alternative.

Aliased in sys.modules so legacy `import gama_repeat_alternative` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import repeat_alternative as _impl
_sys.modules[__name__] = _impl
