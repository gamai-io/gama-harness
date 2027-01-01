"""Extracted from gama_harness (_smb_cfg) into gama_core.integrations.smb_cfg; live harness context resolved at call time."""


def _smb_cfg(harness):
    """SMB_DESKTOP_V1: per-node SMB kredencijali (/etc/gama-smb.json, 600)."""
    h = harness
    json = h.json
    try:
        if h._SMB_CFG is None:
            try:
                with open('/etc/gama-smb.json', 'r', encoding='utf-8') as _f:
                    h._SMB_CFG = json.load(_f) or {}
            except Exception:
                h._SMB_CFG = {}
        return h._SMB_CFG
    except Exception:
        return {}
