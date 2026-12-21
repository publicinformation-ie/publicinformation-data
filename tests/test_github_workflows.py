"""Guard the GitHub Actions workflows: CI runs the full check suite and the
Pages deploy publishes ``public/`` with LFS-materialized bytes."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CI_YML = REPO_ROOT / ".github" / "workflows" / "ci.yml"
DEPLOY_YML = REPO_ROOT / ".github" / "workflows" / "deploy-pages.yml"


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


def test_ci_workflow_runs_once_per_change_and_cancels_superseded_runs():
    text = CI_YML.read_text(encoding="utf-8")
    # Branch pushes run through pull_request only: a push trigger on every
    # branch ran the suite twice for each push to an open PR.
    assert "push:\n    branches: [main]" in text
    assert "pull_request:" in text and "workflow_dispatch:" in text
    assert "cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}" in text
    assert "\n  verify:\n" in text  # branch protection requires this check name


def test_deploy_workflow_triggers_and_lfs():
    text = DEPLOY_YML.read_text(encoding="utf-8")
    assert "public/**" in text and "workflow_dispatch" in text
    assert "lfs: true" in text
    assert "upload-pages-artifact" in text and "deploy-pages" in text
    assert "environment: github-pages" in text


def test_workflows_guard_site_size_after_foi_build():
    ci = CI_YML.read_text(encoding="utf-8")
    deploy = DEPLOY_YML.read_text(encoding="utf-8")
    for text in (ci, deploy):
        assert "scripts/check_site_size.py" in text
        assert text.index("scripts/build_foi_combined.py") < text.index("scripts/check_site_size.py")
    assert deploy.index("scripts/check_site_size.py") < deploy.index("upload-pages-artifact")
