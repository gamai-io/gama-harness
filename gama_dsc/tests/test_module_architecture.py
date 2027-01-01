"""Architecture contract for the extracted top-level gama_*.py modules.

These modules are internal extraction slices of the monolith (functions receive the
live harness namespace), not a plugin registry. The contracts below keep that
extraction honest and prevent packaging/cycle drift while the core is refactored.
"""
import ast
import pathlib
import tomllib

ROOT = pathlib.Path(__file__).resolve().parents[2]
HARNESS = ROOT / "gama_harness.py"


def _modules():
    return sorted(ROOT.glob("gama_*.py"))


def _top_level_gama_imports(tree):
    """Return {module_file_stem: set(imported gama_* module stems)} for top-level imports."""
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("gama_"):
                    out.setdefault(alias.name.split(".")[0], set())
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module.startswith("gama_"):
                out.setdefault(node.module.split(".")[0], set())
    return out


def _defined_names(tree):
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
                elif isinstance(target, (ast.Tuple, ast.List)):
                    names.update(e.id for e in target.elts if isinstance(e, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.Import):
            names.update((a.asname or a.name).split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.update(a.asname or a.name for a in node.names)
    return names


def test_every_gama_module_is_registered_once_in_pyproject():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared = data["tool"]["setuptools"]["py-modules"]
    assert len(declared) == len(set(declared)), "duplicate py-modules entries"
    files = {p.stem for p in _modules()}
    assert files, "expected extracted gama_*.py modules"
    assert files - set(declared) == set(), "unregistered top-level gama_*.py modules"
    missing = {m for m in declared if m.startswith("gama_") and m not in files}
    assert missing == set(), f"py-modules entries without files: {sorted(missing)}"


def test_no_top_level_import_cycles_between_gama_modules():
    files = {p.stem: p for p in _modules()}
    edges = {}
    for mod, path in files.items():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        edges[mod] = {
            name for name in _top_level_gama_imports(tree)
            if name in files and name != mod
        }
    state = {}
    cycles = []

    def dfs(node, stack):
        state[node] = 1
        for nxt in sorted(edges.get(node, ())):
            if state.get(nxt, 0) == 0:
                dfs(nxt, stack + [nxt])
            elif state.get(nxt) == 1:
                start = stack.index(nxt) if nxt in stack else 0
                cycles.append(stack[start:] + [nxt])
        state[node] = 2

    for mod in sorted(files):
        if state.get(mod, 0) == 0:
            dfs(mod, [mod])
    assert cycles == [], f"top-level gama module import cycles: {cycles[:5]}"


def test_no_gama_module_imports_harness_at_top_level():
    offenders = []
    for path in _modules():
        if path.stem == "gama_harness":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if "gama_harness" in _top_level_gama_imports(tree):
            offenders.append(path.name)
    assert offenders == [], f"extracted modules must not import the monolith at top level: {offenders}"


def test_harness_top_level_gama_imports_resolve_statically():
    files = {p.stem: p for p in _modules()}
    tree = ast.parse(HARNESS.read_text(encoding="utf-8"))
    unresolved = []
    checked = 0
    for node in tree.body:
        if not (isinstance(node, ast.ImportFrom) and node.level == 0 and node.module):
            continue
        if not node.module.startswith("gama_"):
            continue
        if node.module.startswith(("gama_dsc.", "gama_agent.", "gama_tools.", "gama_core.")):
            continue
        stem = node.module.split(".")[0]
        if stem not in files:
            unresolved.append((node.module, "*", node.lineno))
            continue
        tree = ast.parse(files[stem].read_text(encoding="utf-8"))
        exports = _defined_names(tree)
        # compatibility shims re-export from a gama_core package implementation
        for imp in tree.body:
            if (isinstance(imp, ast.ImportFrom) and imp.level == 0 and imp.module
                    and imp.module.startswith("gama_core.")):
                candidates = [ROOT.joinpath(*imp.module.split(".")).with_suffix(".py")]
                candidates += [ROOT.joinpath(*imp.module.split("."), a.name).with_suffix(".py") for a in imp.names]
                for pkg_file in candidates:
                    if pkg_file.exists():
                        exports |= _defined_names(ast.parse(pkg_file.read_text(encoding="utf-8")))
        for alias in node.names:
            checked += 1
            if alias.name not in exports:
                unresolved.append((node.module, alias.name, node.lineno))
    assert checked > 0
    assert unresolved == [], f"unresolved harness imports: {unresolved[:10]}"


def test_gama_core_package_is_registered_and_syntactically_valid():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    packages = data["tool"]["setuptools"].get("packages", [])
    subdirs = [p.name for p in (ROOT / "gama_core").iterdir() if p.is_dir() and (p / "__init__.py").exists()]
    assert "gama_core" in packages
    for sub in subdirs:
        assert "gama_core." + sub in packages, "unregistered gama_core subpackage: " + sub
    files = sorted((ROOT / "gama_core").rglob("*.py"))
    assert files, "gama_core package must contain modules"
    for path in files:
        ast.parse(path.read_text(encoding="utf-8"))
