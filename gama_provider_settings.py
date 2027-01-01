"""Compatibility shim; implementation lives in gama_core.llm.provider_settings.

Aliased in sys.modules so legacy `import gama_provider_settings` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.llm import provider_settings as _impl
_sys.modules[__name__] = _impl
