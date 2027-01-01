"""Extracted from gama_harness (_localize_mcp_result) into gama_core.mcp.localize_mcp_result; live harness context resolved at call time."""


def _localize_mcp_result(harness, r):
    """LOCALIZE_V1: if MCP returns a remote path (remote1/Vast), pull it locally so /download works."""
    h = harness
    _pull_remote = h._pull_remote
    os = h.os
    if not isinstance(r, dict):
        return r
    for k in ("file", "path", "file_marker", "download"):
        v = r.get(k)
        if isinstance(v, str) and v.startswith("/") and (".mp3" in v or ".ogg" in v or ".wav" in v or ".png" in v or ".jpg" in v or ".mp4" in v or ".docx" in v or ".xlsx" in v or ".pdf" in v):
            if not os.path.exists(v):
                for node in ("remote1", "vast", "localnode"):
                    loc = _pull_remote(node, v)
                    if loc:
                        r["file"] = loc
                        r["file_marker"] = "[FILE: %s]" % loc
                        r["download"] = "/download?path=" + loc
                        break
    return r

