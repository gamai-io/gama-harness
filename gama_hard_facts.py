"""Compatibility shim; implementation lives in gama_core.business.hard_facts.

Aliased in sys.modules so legacy `import gama_hard_facts` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import hard_facts as _impl
_sys.modules[__name__] = _impl
