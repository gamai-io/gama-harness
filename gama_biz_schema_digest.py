"""Compatibility shim; implementation lives in gama_core.business.biz_schema_digest.

Aliased in sys.modules so legacy `import gama_biz_schema_digest` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import biz_schema_digest as _impl
_sys.modules[__name__] = _impl
