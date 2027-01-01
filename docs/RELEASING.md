# Releasing GAMACODE (gama-harness)

Current public release: **2.18.5** (PyPI: <https://pypi.org/project/gama-harness/>).
The trusted-publishing automation in this repository does **not** publish anything by itself; PyPI publication only happens when a release is published or the workflow is manually dispatched after the one-time setup below.

## One-time PyPI trusted publisher setup

Configure PyPI to trust this repository through GitHub Actions OIDC. **No PyPI API token or password is stored in the repository or in GitHub secrets.**

On PyPI, open the `gama-harness` project → **Publishing** → **Add a new publisher** (GitHub), or use **Pending publisher** if this is the first release:

| Field | Value |
| --- | --- |
| Owner | `gamai-io` |
| Repository | `gama-harness` |
| Workflow name | `publish-pypi.yml` (path `.github/workflows/publish-pypi.yml`) |
| Environment name | `pypi` |

In GitHub: **Settings → Environments → New environment** named `pypi` and **require protection rules**: restrict deployment branches and tags to `v*` tags and add required reviewers (do not leave the environment unprotected — a `workflow_dispatch` run uses the workflow file from the dispatched branch, and OIDC trusts the workflow name + environment, so the environment tag restriction is the guard against publishing from a branch).

The workflow uses `permissions: contents: read` and `id-token: write`, runs only on `refs/tags/v*`, checks out the release tag, builds wheel + sdist, verifies the ref is a real Git tag matching `HEAD` and that `VERSION` matches the tag with any leading `v` stripped, checks distributions with `twine check`, and publishes them with `pypa/gh-action-pypi-publish@release/v1` (`packages-dir: dist/`). Concurrency is grouped by release tag with `cancel-in-progress: false` to avoid overlapping publishes.

## Maintainer checklist

1. **Bump version and metadata.**
   - Set `VERSION` to `X.Y.Z`.
   - Update the top entry of `CHANGELOG.md`, `CITATION.cff`, `.zenodo.json`, and the current release mentions in `README.md` as needed.
   - Update counts in `docs/STATUS.md` (and related docs covered by the status check).
   - Run both metadata gates and fix every mismatch:
     ```bash
     python3 scripts/check_status_counts.py
     python3 scripts/check_version_sync.py
     ```
2. **Run the full verification suite.**
   ```bash
   python3 -m pytest -q
   ruff check .
   mypy
   bash scripts/security_scan.sh --dir .
   ```
   Also run packaging checks when packaging files changed:
   ```bash
   bash packaging/test_packaging.sh
   bash scripts/clean_install_smoke.sh
   ```
3. **Commit and push.**
   ```bash
   git status --short
   git add -A
   git commit -m "release: vX.Y.Z"
   git push origin main
   ```
   Ensure the CI workflow is green on the release commit.
4. **Tag and create the GitHub Release.**
   ```bash
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```
   Pushing `v*` triggers `.github/workflows/release.yml`, which builds the wheel/sdist, writes `SHA256SUMS`, and creates (or updates) the GitHub Release with `gh release create`.
5. **Publish to PyPI.**
   - On `release: types: [published]`, `.github/workflows/publish-pypi.yml` builds fresh distributions from the release tag and publishes to PyPI via OIDC trusted publishing into environment `pypi`.
   - **Important:** GitHub suppresses workflow runs triggered by events created with the repository `GITHUB_TOKEN`. Because `release.yml` currently creates the release with `GITHUB_TOKEN`, the `release` event may not trigger `publish-pypi.yml` automatically. In that case, manually start it after the GitHub Release exists:
     - Actions → **Publish PyPI** → **Run workflow**, choose the tag `vX.Y.Z` and set input `ref` to `vX.Y.Z`; or
     - CLI: `gh workflow run publish-pypi.yml --ref vX.Y.Z -f ref=vX.Y.Z`
   - The workflow refuses to publish without a real Git tag (a branch named `vX.Y.Z` is rejected; the checked-out `HEAD` must match the tag commit) and fails if `VERSION` (with any leading `v` stripped from the tag) does not match. Never store a PyPI token in the repo or secrets.
6. **Verify the published release.**
   ```bash
   python3 -m venv /tmp/gama-pypi-check
   /tmp/gama-pypi-check/bin/pip install --no-cache-dir gama-harness==X.Y.Z
   /tmp/gama-pypi-check/bin/gama-harness --version
   ```
   Check <https://pypi.org/project/gama-harness/> and the GitHub Release assets/checksums.

## Dry run / local build checks

Build and inspect distributions locally before tagging (no upload):

```bash
python3 -m pip install --upgrade build twine
python3 -m build --outdir dist
python3 -m twine check dist/*
sha256sum dist/*
ls -lh dist/
```

Optional sanity check of sdist contents: `tar -tzf dist/gama_harness-X.Y.Z.tar.gz | less`.

## Rollback and yanking

- **Never reuse or re-upload a published version.** PyPI rejects duplicate filenames/versions, and the same tag must not be re-published with different content.
- If a published release is broken, **yank** it on PyPI: project → **Manage** → **Releases** → select version → **Yank** with a clear reason. Yanked versions stay installable for existing pins but are skipped for new resolves.
- Publish a fixed patch release (`X.Y.(Z+1)`) with the fix, bumped `VERSION`/metadata, new tag and release; optionally update the GitHub Release notes/changelog to point users to the replacement.
- Deleting a GitHub Release/tag does **not** remove a PyPI artifact; handle PyPI via yank plus a new version. Do not run the publish workflow again for the same version — a rerun is expected to fail safely at the upload step.
