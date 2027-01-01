"""Compatibility shim; implementation lives in gama_core.tools.bench_f2p_files.

Aliased in sys.modules so legacy `import gama_bench_f2p_files` and module-global monkeypatches
operate on the implementation module directly.
"""
import sys as _sys
from gama_core.tools import bench_f2p_files as _impl
_sys.modules[__name__] = _impl
