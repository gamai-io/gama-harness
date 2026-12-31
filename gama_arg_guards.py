"""Compatibility shim; implementation lives in gama_core.utils.arg_guards."""
from gama_core.utils import arg_guards as _impl
for _k, _v in vars(_impl).items():
    if _k not in ("__name__", "__loader__", "__package__", "__spec__", "__file__", "__cached__", "__builtins__"):
        globals()[_k] = _v
del _impl, _k, _v
