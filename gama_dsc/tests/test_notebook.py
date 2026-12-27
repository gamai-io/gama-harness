# -*- coding: utf-8 -*-
import json
import os
import stat

import gama_notebook as gn

NB = {
    "nbformat": 4, "nbformat_minor": 5,
    "metadata": {"kernelspec": {"name": "py"}, "custom": 1},
    "cells": [
        {"cell_type": "markdown", "metadata": {"tags": ["x"]}, "id": "a", "source": ["# Title\n", "text"]},
        {"cell_type": "code", "metadata": {}, "id": "b", "execution_count": 3,
         "source": ["print(1)"],
         "outputs": [{"output_type": "stream", "name": "stdout", "text": ["1\n"]},
                     {"output_type": "execute_result", "data": {"text/plain": ["x" * 500]},
                      "metadata": {}, "execution_count": 3}]},
    ],
}


def _w(tmp_path, nb=None):
    p = tmp_path / "n.ipynb"
    p.write_text(json.dumps(NB if nb is None else nb), encoding="utf-8")
    return str(p)


def test_read(tmp_path):
    r = gn.read_notebook(_w(tmp_path))
    assert r["ok"] and r["cell_count"] == 2 and r["nbformat"] == 4
    assert r["metadata_keys"] == ["custom", "kernelspec"]
    assert r["cells"][0]["source"] == "# Title\ntext"
    c = r["cells"][1]
    assert c["execution_count"] == 3 and c["outputs_count"] == 2
    assert c["output_preview"][0] == "1\n" and len(c["output_preview"][1]) == 200


def test_read_raw_and_invalid(tmp_path):
    assert gn.read_notebook(json.dumps(NB))["ok"]
    assert not gn.read_notebook("{bad")["ok"]
    assert not gn.read_notebook(str(tmp_path / "missing.ipynb"))["ok"]
    assert not gn.read_notebook('{"cells": 1}')["ok"]


def test_summarize(tmp_path):
    r = gn.summarize_notebook(_w(tmp_path), max_chars=300)
    assert r["ok"] and "## [1] code" in r["summary"] and r["chars"] <= 300
    assert not gn.summarize_notebook("{bad")["ok"]


def test_edit_ops_and_preservation(tmp_path):
    p = _w(tmp_path)
    os.chmod(p, 0o640)
    ops = [{"op": "replace", "index": 1, "source": "a\nb"},
           {"op": "append", "cell_type": "markdown", "source": "new", "metadata": {"k": 1}},
           {"op": "set_metadata", "key": "custom", "value": [1, 2]},
           {"op": "delete", "index": 0}]
    r = gn.edit_notebook(p, ops)
    assert r["ok"] and r["changed"] and r["cell_count"] == 2
    with open(p) as f:
        nb = json.load(f)
    assert nb["metadata"]["custom"] == [1, 2] and "kernelspec" in nb["metadata"]
    c = nb["cells"][0]
    assert c["source"] == ["a\n", "b"] and c["id"] == "b" and c["execution_count"] == 3
    assert len(c["outputs"]) == 2
    assert nb["cells"][1]["metadata"] == {"k": 1}
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o640
    assert os.listdir(tmp_path) == ["n.ipynb"]


def test_append_code_cell(tmp_path):
    p = _w(tmp_path)
    gn.edit_notebook(p, [{"op": "append", "cell_type": "code", "source": "x=1"}])
    with open(p) as f:
        c = json.load(f)["cells"][-1]
    assert c["outputs"] == [] and c["execution_count"] is None and c["source"] == ["x=1"]


def test_dry_run(tmp_path):
    p = _w(tmp_path)
    with open(p) as f:
        before = f.read()
    r = gn.edit_notebook(p, [{"op": "delete", "index": 0}], dry_run=True)
    assert r["ok"] and r["dry_run"] and r["changed"] and r["cell_count"] == 1
    with open(p) as f:
        assert f.read() == before


def test_rejections(tmp_path):
    p = _w(tmp_path)
    with open(p) as f:
        before = f.read()
    bad = [[{"op": "delete", "index": 2}], [{"op": "delete", "index": -1}],
           [{"op": "replace", "index": "0", "source": "x"}],
           [{"op": "append", "cell_type": "raw", "source": "x"}],
           [{"op": "exec", "index": 0}], [], "nope",
           [{"op": "set_metadata", "key": "", "value": 1}]]
    for ops in bad:
        assert not gn.edit_notebook(p, ops)["ok"], ops
    with open(p) as f:
        assert f.read() == before
    inv = tmp_path / "bad.ipynb"
    inv.write_text("{nope")
    assert not gn.edit_notebook(str(inv), [{"op": "delete", "index": 0}])["ok"]
    assert not gn.edit_notebook(str(tmp_path / "none.ipynb"), [{"op": "delete", "index": 0}])["ok"]


def test_symlink_refused(tmp_path):
    p = _w(tmp_path)
    ln = tmp_path / "ln.ipynb"
    os.symlink(p, ln)
    r = gn.edit_notebook(str(ln), [{"op": "delete", "index": 0}])
    assert not r["ok"] and "symlink" in r["error"]
    assert os.path.islink(ln)


def test_cli(tmp_path, capsys):
    p = _w(tmp_path)
    assert gn.main(["read", p, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["cell_count"] == 2
    assert gn.main(["summary", p]) == 0
    assert gn.main(["edit", p, '[{"op":"delete","index":0}]', "--dry-run"]) == 0
    assert gn.main(["edit", p, "notjson"]) == 1
    assert gn.main(["selftest"]) == 0
