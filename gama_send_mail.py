"""Compatibility shim; implementation lives in gama_core.integrations.send_mail.

Aliased in sys.modules so legacy `import gama_send_mail` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import send_mail as _impl
_sys.modules[__name__] = _impl
