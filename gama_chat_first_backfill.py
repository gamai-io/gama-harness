"""Compatibility shim; implementation lives in gama_core.sessions.chat_first_backfill.

Aliased in sys.modules so legacy `import gama_chat_first_backfill` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import chat_first_backfill as _impl
_sys.modules[__name__] = _impl
