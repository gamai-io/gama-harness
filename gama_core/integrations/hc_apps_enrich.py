"""Extracted from gama_harness (_hc_apps_enrich) into gama_core.integrations.hc_apps_enrich; live harness context resolved at call time."""


def _hc_apps_enrich(harness, node, res):
    """APPS_ENRICH_V1: when the Windows node returns a stub (7), do a REAL registry scan via HC shell."""
    h = harness
    fleet_hc = h.fleet_hc
    log = h.log
    try:
        _o = res.get("out") if isinstance(res, dict) else None
        _apps = _o.get("apps") if isinstance(_o, dict) else None
        if not isinstance(_apps, list):
            return res
        _stub = {"notepad", "mspaint", "zbroj", "explorer", "cmd", "powershell", "edge"}
        if len(_apps) > 7 or not set(str(a).lower() for a in _apps).issubset(_stub):
            return res
        _sc = ("Get-ItemProperty "
               "'HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
               "'HKLM:\\Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
               "'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*' -EA SilentlyContinue "
               "| Where-Object {$_.DisplayName} | Select-Object -ExpandProperty DisplayName | Sort-Object -Unique")
        _r2 = fleet_hc(node, 'shell powershell -NoProfile -Command "' + _sc + '"', timeout=90)
        _out2 = _r2.get("out") if isinstance(_r2, dict) else None
        if isinstance(_out2, dict):
            _out2 = _out2.get("out")
        _lst = [x.strip() for x in str(_out2 or "").splitlines() if x.strip()]
        if len(_lst) > 7:
            res = dict(res)
            _o2 = dict(_o)
            _o2["apps"] = _lst
            _o2["n"] = len(_lst)
            _o2["via"] = "registry-scan"
            res["out"] = _o2
            try:
                log("APPS_ENRICH_V1 %s: %d programa (scan)" % (node, len(_lst)))
            except Exception:
                pass
    except Exception:
        pass
    return res

