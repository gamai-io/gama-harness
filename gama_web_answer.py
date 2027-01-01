"""Compatibility shim; implementation lives in gama_core.web.web_answer.

Aliased in sys.modules so legacy `import gama_web_answer` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.web import web_answer as _impl
_sys.modules[__name__] = _impl
