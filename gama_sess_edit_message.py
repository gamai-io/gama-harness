"""Compatibility shim; implementation lives in gama_core.sessions.sess_edit_message.

Aliased in sys.modules so legacy `import gama_sess_edit_message` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.sessions import sess_edit_message as _impl
_sys.modules[__name__] = _impl
