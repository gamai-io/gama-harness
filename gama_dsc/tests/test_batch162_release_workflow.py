"""Batch 162: PyPI trusted-publishing workflow and RELEASING.md (offline, stdlib only)."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "publish-pypi.yml"
DOC = ROOT / "docs" / "RELEASING.md"


@pytest.fixture(scope="module")
def wf():
    assert WORKFLOW.is_file(), f"missing {WORKFLOW}"
    return WORKFLOW.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def doc():
    assert DOC.is_file(), f"missing {DOC}"
    return DOC.read_text(encoding="utf-8")


def _code_lines(text):
    return [l for l in text.splitlines() if not l.strip().startswith("#")]


def test_triggers_release_published_and_dispatch(wf):
    assert re.search(r"^\s*release\s*:", wf, re.M)
    assert re.search(r"types\s*:\s*\[?\s*published", wf)
    assert re.search(r"^\s*workflow_dispatch\s*:", wf, re.M)


def test_no_push_to_main_trigger(wf):
    code = "\n".join(_code_lines(wf))
    assert not re.search(r"^\s*push\s*:", code, re.M)
    assert not re.search(r"branches\s*:\s*\[?\s*['\"]?main", code)


def test_permissions(wf):
    assert re.search(r"contents\s*:\s*read", wf)
    assert re.search(r"id-token\s*:\s*write", wf)


def test_environment_pypi(wf):
    assert re.search(r"environment\s*:\s*(pypi\b|\s*\n\s+name\s*:\s*pypi\b)", wf)


def test_pypi_publish_action(wf):
    assert "pypa/gh-action-pypi-publish@" in wf


def test_builds_wheel_and_sdist(wf):
    assert re.search(r"python\s+-m\s+build|\bbuild\b", wf)
    assert "dist" in wf


def test_version_tag_check(wf):
    assert "VERSION" in wf
    assert re.search(r"tag|GITHUB_REF|release\.tag_name", wf, re.I)
    assert re.search(r"mismatch|!=|\bexit 1\b", wf)


@pytest.mark.parametrize("pat", [
    r"^\s*password\s*:",
    r"TWINE_PASSWORD",
    r"PYPI_API_TOKEN",
    r"secrets\.PYPI",
    r"pypi-[A-Za-z0-9_\-]{20,}",
    r"(?i)\b(api_)?token\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}",
])
def test_no_secrets(wf, pat):
    assert not re.search(pat, "\n".join(_code_lines(wf)), re.M)


def test_doc_content(doc):
    low = doc.lower()
    assert "trusted publish" in low
    assert re.search(r"environment[^\n]*pypi|pypi[^\n]*environment", low)
    assert "publish-pypi.yml" in doc
    assert "VERSION" in doc
    assert "scripts/check_status_counts.py" in doc
    assert re.search(r"full\s+pytest|pytest", doc, re.I)
    assert "2.18.5" in doc
    assert re.search(r"not\s+(auto|automatically)[\s\-]*publish|current (public )?release", low)
    assert re.search(r"yank|rollback|roll back", low)
    assert re.search(r"no secrets|never (commit|store)|do not (commit|store)", low)


def test_workflow_verifies_ref_is_real_git_tag_and_head_matches(wf):
    text = wf
    assert "refs/tags/" in text
    assert "git" in text and "rev-parse" in text
    assert "is not a Git tag" in text
    assert "does not match tag" in text


def test_workflow_restricts_job_to_v_tags_and_docs_require_protection(wf, doc):
    assert "if: startsWith(github.ref, 'refs/tags/v')" in wf
    low = doc.lower()
    assert "require protection rules" in low
    assert "required reviewers" in low
    assert "v*" in doc
