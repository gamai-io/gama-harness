"""Compatibility shim; implementation lives in gama_core.runtime.job_api.

Aliased in sys.modules so legacy `import gama_job_api` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import job_api as _impl
_sys.modules[__name__] = _impl
