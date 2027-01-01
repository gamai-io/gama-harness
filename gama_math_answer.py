"""Compatibility shim; implementation lives in gama_core.business.math_answer.

Aliased in sys.modules so legacy `import gama_math_answer` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.business import math_answer as _impl
_sys.modules[__name__] = _impl
