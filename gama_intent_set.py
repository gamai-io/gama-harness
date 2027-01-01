"""Compatibility shim; implementation lives in gama_core.text.intent_set.

Aliased in sys.modules so legacy `import gama_intent_set` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.text import intent_set as _impl
_sys.modules[__name__] = _impl
