"""Extracted from gama_harness (_file_sha16) into gama_core.storage.file_sha16; live harness context resolved at call time."""


def _file_sha16(harness, path):
    h = harness
    hashlib = h.hashlib
    try:
        with open(path, "rb") as _fh:
            return hashlib.sha256(_fh.read()).hexdigest()[:16]
    except Exception:
        return ""

