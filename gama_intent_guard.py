"""Compatibility shim; implementation lives in gama_core.text.intent_guard.

Aliased in sys.modules so legacy `import gama_intent_guard` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import intent_guard as _impl
_sys.modules[__name__] = _impl
