"""Compatibility shim; implementation lives in gama_core.validation.json_schema.

Aliased in sys.modules so legacy `import gama_json_schema` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.validation import json_schema as _impl
_sys.modules[__name__] = _impl
