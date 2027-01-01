"""Compatibility shim; implementation lives in gama_core.fastpath.try_fast_rabat_ctx.

Aliased in sys.modules so legacy `import gama_try_fast_rabat_ctx` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.fastpath import try_fast_rabat_ctx as _impl
_sys.modules[__name__] = _impl
