"""Compatibility shim; implementation lives in gama_core.llm.structured_shortcircuit.

Aliased in sys.modules so legacy `import gama_structured_shortcircuit` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import structured_shortcircuit as _impl
_sys.modules[__name__] = _impl
