"""Extracted from gama_harness (_provider_write_file) into gama_core.llm.provider_write_file; live harness context resolved at call time."""


def _provider_write_file(harness, provs):
    h = harness
    _provider_file_path = h._provider_file_path
    json = h.json
    os = h.os
    path = _provider_file_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as _f:
        json.dump(provs, _f, indent=2, ensure_ascii=False)
    try:
        os.chmod(tmp, 0o600)
    except Exception:
        pass
    os.replace(tmp, path)

