"""Compatibility shim; implementation lives in gama_core.parsers.parse_multipart_form.

Aliased in sys.modules so legacy `import gama_parse_multipart_form` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.parsers import parse_multipart_form as _impl
_sys.modules[__name__] = _impl
