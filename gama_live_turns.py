"""Compatibility shim; implementation lives in gama_core.sessions.live_turns.

Aliased in sys.modules so legacy `import gama_live_turns` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import live_turns as _impl
_sys.modules[__name__] = _impl
