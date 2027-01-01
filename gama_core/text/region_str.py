"""Extracted from gama_harness (_region_str) into gama_core.text.region_str; live harness context resolved at call time."""


def _region_str(harness, region):
    h = harness
    try:
        if region and len(region) == 4:
            return " %d %d %d %d" % tuple(int(x) for x in region)
    except Exception:
        pass
    return ""

