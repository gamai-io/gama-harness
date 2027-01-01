"""Compatibility shim; implementation lives in gama_core.runtime.system_knowledge_bridge.

Aliased in sys.modules so legacy `import gama_system_knowledge_bridge` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.runtime import system_knowledge_bridge as _impl
_sys.modules[__name__] = _impl
