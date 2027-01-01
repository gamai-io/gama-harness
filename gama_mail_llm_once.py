"""Compatibility shim; implementation lives in gama_core.integrations.mail_llm_once.

Aliased in sys.modules so legacy `import gama_mail_llm_once` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.integrations import mail_llm_once as _impl
_sys.modules[__name__] = _impl
