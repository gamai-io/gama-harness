"""Compatibility shim; implementation lives in gama_core.memory.recall_synthesize.

Aliased in sys.modules so legacy `import gama_recall_synthesize` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.memory import recall_synthesize as _impl
_sys.modules[__name__] = _impl
