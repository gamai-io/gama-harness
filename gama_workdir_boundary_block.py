"""Compatibility shim; implementation lives in gama_core.tools.workdir_boundary_block.

Aliased in sys.modules so legacy `import gama_workdir_boundary_block` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import workdir_boundary_block as _impl
_sys.modules[__name__] = _impl
