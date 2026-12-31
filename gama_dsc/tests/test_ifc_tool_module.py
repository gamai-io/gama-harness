"""Offline characterization tests for gama_ifc_tool.ifc_tool and its wrapper."""

import builtins
import os
import types

import pytest

import gama_harness as g
import gama_ifc_tool as m

pytestmark = pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning")


def _harness():
    """The extracted module reads exactly one harness attribute: ``os``."""
    return types.SimpleNamespace(os=os)


def test_missing_path_args_variants_return_the_same_error():
    for args in (None, {}, ""):
        assert m.ifc_tool(_harness(), args) == {"ok": False, "err": "missing path"}

    for args in ({"path": None}, {"path": ""}, {"path": "  "}):
        assert m.ifc_tool(_harness(), args) == {"ok": False, "err": "missing path"}


def test_non_mapping_args_are_caught_by_the_outer_ifc_error():
    assert m.ifc_tool(_harness(), "not-a-dict") == {
        "ok": False,
        "err": "ifc: 'str' object has no attribute 'get'",
    }
    assert m.ifc_tool(_harness(), []) == {"ok": False, "err": "missing path"}


def test_create_writes_nested_ifc4_file_and_returns_write_shape(tmp_path):
    path = tmp_path / "nested" / "created.ifc"
    result = m.ifc_tool(
        _harness(),
        {
            "path": f"  {path}  ",
            "action": " CREATE ",
            "name": "Project Ω",
            "entity": "IfcWall",
            "property": "LongName",
        },
    )

    assert result == {
        "ok": True,
        "path": str(path),
        "size": path.stat().st_size,
        "schema": "IFC4",
    }
    assert path.is_file()
    assert path.read_bytes().startswith(b"ISO-10303-21;")


@pytest.mark.parametrize("action", [None, "", "check", " CHECK ", "list", "query"])
def test_check_list_and_query_action_variants_parse_and_count_roots(tmp_path, action):
    path = tmp_path / "model.ifc"
    created = m.ifc_tool(_harness(), {"path": str(path), "action": "create"})
    assert created["ok"] is True

    args = {"path": str(path), "action": action, "entity": "IfcWall", "property": "Name"}
    result = m.ifc_tool(_harness(), args)

    assert result["ok"] is True
    assert result["path"] == str(path)
    assert result["schema"] == "IFC4"
    assert result["counts"] == {
        "IfcProject": 1,
        "IfcBuilding": 1,
        "IfcBuildingStorey": 1,
        "IfcSite": 1,
        "IfcRelAggregates": 3,
    }
    assert result["validate_err"] == "validate() missing 1 required positional argument: 'logger'"


def test_missing_and_corrupt_files_are_outer_errors(tmp_path):
    missing = tmp_path / "missing.ifc"
    assert m.ifc_tool(_harness(), {"path": str(missing), "action": "check"}) == {
        "ok": False,
        "err": f"ifc: Path does not exist: '{missing}'.",
    }

    corrupt = tmp_path / "corrupt.ifc"
    corrupt.write_text("not an IFC file", encoding="utf-8")
    assert m.ifc_tool(_harness(), {"path": str(corrupt)}) == {
        "ok": False,
        "err": "ifc: Unable to parse IFC SPF header",
    }


def test_missing_ifcopenshell_dependency_returns_clear_error(tmp_path, monkeypatch):
    path = tmp_path / "model.ifc"
    real_import = builtins.__import__

    def no_ifcopenshell(name, *args, **kwargs):
        if name == "ifcopenshell" or name.startswith("ifcopenshell."):
            raise ModuleNotFoundError("simulated missing ifcopenshell")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_ifcopenshell)
    result = m.ifc_tool(_harness(), {"path": str(path), "action": "check"})

    assert result == {
        "ok": False,
        "err": "ifcopenshell is not installed on harness (simulated missing ifcopenshell)."
        "Instaliraj: pip install ifcopenshell",
        "path": str(path),
    }


def test_wrapper_forwards_live_harness_and_preserves_dict_and_none_shapes(monkeypatch):
    seen = []

    def fake(core_harness, args):
        seen.append((core_harness, args))
        return {"shape": "dict"} if args == {"path": "one"} else None

    monkeypatch.setattr(g, "_ifc_tool_core", fake)
    first = {"path": "one"}
    assert g._ifc_tool(first) == {"shape": "dict"}
    assert g._ifc_tool(None) is None
    assert seen == [(g, first), (g, None)]
