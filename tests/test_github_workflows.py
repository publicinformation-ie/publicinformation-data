"""Guard the GitHub Actions workflows: CI runs the full check suite, workflows
pull LFS objects through a cache and Bunny publishes ``public/``."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CI_YML = REPO_ROOT / ".github" / "workflows" / "ci.yml"
BUNNY_YML = REPO_ROOT / ".github" / "workflows" / "deploy-bunny.yml"
RELEASE_YML = REPO_ROOT / ".github" / "workflows" / "release.yml"


def test_ci_workflow_has_lfs_checkout_and_check_sequence():
    text = CI_YML.read_text(encoding="utf-8")
    # LFS objects come from a cache keyed on the LFS file list, then
    # ``git lfs pull`` fetches only what the cache lacks.
    assert "actions/cache@" in text and ".git/lfs/objects" in text
    assert "git lfs ls-files --long" in text
    assert "git lfs pull" in text
    assert "uv run pytest pipelines/foi_pipeline/tests -q" in text
    assert "uv run pytest pipelines/document_pipeline/tests -q" in text
    assert "uv run pytest tests -q" in text
    assert "uv run pyright" in text
    assert "generate_pipeline_docs.py --check" in text
    assert "build_homepage.py --check" in text


def test_ci_workflow_runs_once_per_change_and_cancels_superseded_runs():
    text = CI_YML.read_text(encoding="utf-8")
    # Branch pushes run through pull_request only: a push trigger on every
    # branch ran the suite twice for each push to an open PR.
    assert "push:\n    branches: [main]" in text
    assert "pull_request:" in text and "workflow_dispatch:" in text
    assert "cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}" in text
    assert "\n  verify:\n" in text  # branch protection requires this check name


def test_workflows_check_site_files_after_the_builds():
    ci = CI_YML.read_text(encoding="utf-8")
    check = ci.index("run: uv run python scripts/check_site_files.py")
    assert ci.index("scripts/build_foi_combined.py") < ci.index(
        "scripts/build_document_bundles.py") < check
    assert ci.index("scripts/build_motions_combined.py") < check
    assert ci.index("scripts/build_document_bundles.py") < ci.index(
        "Built forms must be ignored by git")
    assert ci.index("scripts/build_motions_combined.py") < ci.index(
        "Built forms must be ignored by git")
    assert ci.index("scripts/build_motions_combined.py") < ci.index(
        "uv run pytest tests -q")


def test_deploy_bunny_workflow_triggers_permissions_and_environment():
    text = BUNNY_YML.read_text(encoding="utf-8")
    # No paths filter: GitHub only matches it against the first 300 changed
    # files, so a large merge would silently skip the publish.
    assert "push:\n    branches: [main]\n  workflow_dispatch:" in text
    # Off by default, so only a manual run can skip the check on the live commit.
    assert "allow_older_commit:" in text and "default: false" in text
    # Only the environment data-site can use the publish secrets, and it is
    # limited to main.
    assert "permissions:\n  contents: read\n" in text
    # Publishes must queue, never cancel an in-progress upload.
    assert "concurrency:" in text and "cancel-in-progress: false" in text
    assert "environment: data-site" in text
    assert "runs-on: ubuntu-latest" in text


def test_deploy_bunny_workflow_checks_out_history_lfs_and_python():
    text = BUNNY_YML.read_text(encoding="utf-8")
    # Full history lets deploy_site.py refuse a commit missing from the clone.
    assert "fetch-depth: 0" in text
    # The LFS cache avoids downloading ~800 MB of unchanged objects again.
    assert "git lfs ls-files --long" in text
    assert "actions/cache@" in text and "path: .git/lfs/objects" in text
    assert "git lfs pull" in text
    assert 'python-version: "3.14"' in text
    assert "pip install -r scripts/requirements-build.txt" in text


def test_deploy_bunny_workflow_runs_deploy_site_with_environment_values():
    text = BUNNY_YML.read_text(encoding="utf-8")
    for name in (
        "BUNNY_DATA_STORAGE_ZONE",
        "BUNNY_DATA_STORAGE_KEY",
        "BUNNY_DOCUMENTS_STORAGE_ZONE",
        "BUNNY_DOCUMENTS_STORAGE_KEY",
        "BUNNY_PURGE_KEY",
    ):
        assert f"{name}: ${{{{ secrets.{name} }}}}" in text
    assert "SITE_BASE_URL: ${{ vars.SITE_BASE_URL }}" in text
    run_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip().startswith("run:")
    ]
    allowed = (
        "git lfs ls-files",
        "git lfs pull",
        "pip install -r scripts/requirements-build.txt",
        "python scripts/deploy_site.py all --target bunny",
        'python scripts/check_site_parity.py build "$SITE_BASE_URL" --sample',
    )
    assert len(run_lines) == len(allowed)
    for line, fragment in zip(run_lines, allowed):
        assert line.startswith("run: ") and fragment in line


def test_release_workflow_pulls_lfs_from_cache():
    text = RELEASE_YML.read_text(encoding="utf-8")
    # publish_artifacts.py builds from public/pipeline-data.json, an LFS file,
    # so the release uses the cached pull instead of lfs: true.
    assert "lfs: true" not in text
    assert "git lfs ls-files --long" in text
    assert "actions/cache@" in text and "path: .git/lfs/objects" in text
    assert "git lfs pull" in text
    assert text.index("git lfs pull") < text.index("run: python scripts/publish_artifacts.py")
    assert 'python scripts/publish_artifacts.py "$GITHUB_REF_NAME" --target bunny' in text
