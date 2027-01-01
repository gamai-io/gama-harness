"""Extracted from gama_harness (file_copy) into gama_core.tools.file_copy; live harness context resolved at call time."""


def file_copy(harness, src_node, src_path, dst_node, dst_path):
    """Move a file from node to node (via the harness)."""
    h = harness
    file_get = h.file_get
    file_put = h.file_put
    g = file_get(src_node, src_path)
    if not g.get("ok"):
        return g
    p = file_put(dst_node, dst_path, b64=g.get("b64"))
    if p.get("ok"):
        p["src"] = "%s:%s" % (src_node, src_path)
    return p

