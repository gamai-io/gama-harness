"""Extracted from gama_harness (_update_expected_sha) into gama_core.runtime.update_expected_sha; live harness context resolved at call time."""


def _update_expected_sha(harness, sums_text, asset_name):
    h = harness
    try:
        for _ln in str(sums_text or "").splitlines():
            _parts = _ln.strip().split()
            if len(_parts) >= 2 and str(_parts[-1]).lstrip("*") == str(asset_name):
                return str(_parts[0]).strip().lower()
    except Exception:
        pass
    return ""

