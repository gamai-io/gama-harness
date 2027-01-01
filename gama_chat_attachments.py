"""Compatibility shim; implementation lives in gama_core.sessions.chat_attachments.

Aliased in sys.modules so legacy `import gama_chat_attachments` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import chat_attachments as _impl
_sys.modules[__name__] = _impl
