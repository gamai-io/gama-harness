"""Compatibility shim; implementation lives in gama_core.runtime.live_journal.

Aliased in sys.modules so legacy `import gama_live_journal` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import live_journal as _impl
_sys.modules[__name__] = _impl
