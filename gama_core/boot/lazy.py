# -*- coding: utf-8 -*-
"""Lazy module/callable helpers (stdlib only).

Goal: defer optional/heavy imports (paramiko, requests, psutil, ...) until first
attribute access or call, without changing the public object shape.

- LazyModule(types.ModuleType): loads its target on first attribute access.
- lazy_module(name, loader=None): wrapper factory (default importlib.import_module).
- lazy_callable(module_loader, attr_name): deferred function/method proxy.
- is_lazy_module(obj): isinstance check.
"""
import importlib
import os
import sys
import threading
import time
import types

__all__ = ["LazyModule", "lazy_module", "lazy_callable", "is_lazy_module"]

_UNLOADED = object()
_TRUTHY = ("1", "true", "yes", "on", "y", "t")


def _trace_enabled():
    val = os.environ.get("GAMA_IMPORT_TRACE")
    if not val:
        return False
    return str(val).strip().lower() not in ("0", "false", "no", "off", "n", "f", "")


def _trace_load(name, elapsed_ms, ok=True):
    if not _trace_enabled():
        return
    try:
        status = "ok" if ok else "fail"
        sys.stderr.write("[lazy] %s load %s %.1fms\n" % (name, status, elapsed_ms))
    except Exception:
        pass


class LazyModule(types.ModuleType):
    """Module proxy that imports its target lazily, on first attribute access.

    Constructor never imports anything. The loader runs at most once (cached);
    concurrent first accesses are serialized with a lock. Import errors
    propagate unchanged and are not cached, so a later access can retry.
    """

    def __init__(self, name, loader=None):
        types.ModuleType.__init__(self, name)
        self._lazy_name = name
        if loader is None:
            loader = lambda _n=name: importlib.import_module(_n)
        elif isinstance(loader, str):
            _target_name = loader
            loader = lambda: importlib.import_module(_target_name)
        if not callable(loader):
            raise TypeError("loader must be callable, str or None")
        self._lazy_loader = loader
        self._lazy_lock = threading.RLock()
        self._lazy_target = _UNLOADED

    def _load(self):
        target = self._lazy_target
        if target is not _UNLOADED:
            return target
        with self._lazy_lock:
            if self._lazy_target is not _UNLOADED:
                return self._lazy_target
            t0 = time.perf_counter()
            try:
                target = self._lazy_loader()
            except BaseException:
                _trace_load(self._lazy_name, (time.perf_counter() - t0) * 1000.0, ok=False)
                raise
            self._lazy_target = target
            _trace_load(self._lazy_name, (time.perf_counter() - t0) * 1000.0, ok=True)
            return target

    @property
    def __spec__(self):
        target = self._load()
        try:
            return target.__spec__
        except AttributeError:
            raise AttributeError("module %r has no attribute '__spec__'" % self._lazy_name) from None

    @property
    def __file__(self):
        target = self._load()
        try:
            return target.__file__
        except AttributeError:
            raise AttributeError("module %r has no attribute '__file__'" % self._lazy_name) from None

    @property
    def __loader__(self):
        target = self._load()
        try:
            return target.__loader__
        except AttributeError:
            return getattr(target, "__loader__", None)

    @property
    def __package__(self):
        target = self._load()
        try:
            return target.__package__
        except AttributeError:
            return None

    @property
    def __path__(self):
        target = self._load()
        try:
            return target.__path__
        except AttributeError:
            raise AttributeError("module %r has no attribute '__path__'" % self._lazy_name) from None

    def __getattr__(self, attr):
        if attr.startswith("_lazy_"):
            raise AttributeError("module %r has no attribute %r" % (self._lazy_name, attr))
        target = self._load()
        if target is None:
            raise AttributeError("module %r has no attribute %r" % (self._lazy_name, attr))
        try:
            return getattr(target, attr)
        except AttributeError:
            raise AttributeError("module %r has no attribute %r" % (self._lazy_name, attr)) from None

    def __dir__(self):
        try:
            target = self._load()
        except Exception:
            target = None
        names = set(self.__dict__.keys()) if not target else set(dir(target))
        names.discard("_lazy_name")
        names.discard("_lazy_loader")
        names.discard("_lazy_lock")
        names.discard("_lazy_target")
        return sorted(names)

    def __repr__(self):
        if self._lazy_target is _UNLOADED:
            return "<LazyModule %r (not loaded)>" % (self._lazy_name,)
        return "<LazyModule %r -> %r>" % (self._lazy_name, self._lazy_target)


def lazy_module(name, loader=None):
    """Return a LazyModule for `name`. Default loader: importlib.import_module."""
    return LazyModule(name, loader)


def lazy_callable(module_loader, attr_name):
    """Deferred callable proxy: resolves `attr_name` from the module on first call.

    `module_loader` may be a callable returning a module, or a module name string.
    `attr_name` may be a dotted path (e.g. "Class.method").
    """
    if isinstance(module_loader, str):
        _mod_name = module_loader
        loader = lambda: importlib.import_module(_mod_name)
    elif callable(module_loader):
        loader = module_loader
    else:
        raise TypeError("module_loader must be callable or str")
    if not isinstance(attr_name, str) or not attr_name:
        raise ValueError("attr_name must be a non-empty string")

    lock = threading.RLock()
    state = {"loaded": False, "fn": None}

    def _resolve():
        if state["loaded"]:
            return state["fn"]
        with lock:
            if not state["loaded"]:
                mod = loader()
                obj = mod
                for part in attr_name.split("."):
                    obj = getattr(obj, part)
                state["fn"] = obj
                state["loaded"] = True
        return state["fn"]

    def _call(*args, **kwargs):
        return _resolve()(*args, **kwargs)

    _call.__name__ = attr_name.split(".")[-1]
    _call.__qualname__ = _call.__name__
    _call.__module__ = getattr(module_loader, "__name__", None) if not isinstance(module_loader, str) else module_loader
    _call.__lazy_attr__ = attr_name
    return _call


def is_lazy_module(obj):
    """True if obj is a LazyModule instance."""
    return isinstance(obj, LazyModule)
