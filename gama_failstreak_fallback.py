"""Compatibility shim; implementation lives in gama_core.agent.failstreak_fallback.

Aliased in sys.modules so legacy `import gama_failstreak_fallback` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.agent import failstreak_fallback as _impl
_sys.modules[__name__] = _impl
