"""Extracted from gama_harness (media_image) into gama_core.media.media_image; live harness context resolved at call time."""


def media_image(harness, prompt):
    h = harness
    _cur_multi = h._cur_multi
    _local_img = h._local_img
    _media_post = h._media_post
    if _cur_multi():
        return _local_img(prompt)
    r = _media_post("/textimg", {"text": str(prompt)}, "png")
    if isinstance(r, dict) and r.get("ok"):
        return r
    return _local_img(prompt)

