# Proposal

## Why

The hosting work is done: `data.publicinformation.ie` has been served by Bunny since 2026-12-21. Two things remain from the original plan (`decouple-documents-and-hosting`, archived):

- GitHub Pages is a manual rollback only (automatic deploys stopped on 2026-12-21), its 1 GB limit still guards CI, and the root URL still redirects to a README on github.com.
- The document and actions pipelines are still tangled into the rest of the repo. Every PR runs every test suite, and a later move of the documents side to its own repo would be risky.

## What Changes

**Retire Pages**
- With the owner's approval (given on 2026-12-22, waiving a planned seven-day wait), remove the Pages workflow and the size guard, and disable Pages in the repository settings.
- Give `data.publicinformation.ie/` its own homepage, generated from `public/README.md`, in place of the redirect to github.com.
- Verify that publishing by hand from any machine works as documented.

**Boundary**
- Record which files belong to the documents side, the data side, or both, in one committed file, and enforce it with a test.
- Place `document_pipeline`, `actions_pipeline`, `policy_library_pipeline`, their datasets and their scripts on the documents side.
- Replace direct reads across the boundary with published files.
- Add `public_body_id` to the `public-bodies` dataset (additive, 2.0.0 to 2.1.0).
- Publish the documents side's pipeline state as a file that `status.json` is built from.

**CI**
- Run only the suites a PR can affect, in parallel. Pushes to `main` still run everything. The required check stays `verify`.
- Make the checks one command that runs on any machine, so another CI provider needs only a short config file.

**Not in this change:** creating a new repo, moving git history, changing PDF conversion, or untracking `public/documents`.

**Still on GitHub afterwards:** the repo and its pull requests, the machines that run CI, Git LFS storage, and repo links in dataset READMEs and catalogue files. Those belong to a later move to another git host.

## Capabilities

### New Capabilities
- `repository-boundary`: which side owns each file, and how the sides may depend on each other.
- `ci-scoping`: which checks run for a given change, what the required check guarantees, and how to run them anywhere.
- `public-bodies-dataset`: the stable numeric body id in the published Public Bodies dataset.

### Modified Capabilities
- `data-site-hosting`: the root URL serves a homepage instead of redirecting to another host; the host size limit is removed, and CI still refuses an incomplete site tree.
- `dataset-status-report`: a dataset's pipeline state may come from a published state file instead of local pipeline outputs.

## Impact

- **Workflows:** `deploy-pages.yml` is removed; `ci.yml` is restructured.
- **Code:** `build_status.py`; `transform_public_body_actions.py`; `publish_public_bodies.py`; and the `policy_library_pipeline` steps that read CSO and minutes outputs.
- **Tests:** document and action tests in `tests/` move to `tests/documents/`.
- **Homepage:** `public/index.html` becomes a real page, and `tests/test_public_navigation.py` changes with it.
- **Public data:** one added column in `public-bodies`, one added file at `/documents/pipeline-state.json`. No URL is removed.
- **Owner actions:** approve the retirement of Pages (done on 2026-12-22), and keep a copy of the Bunny credentials in a password manager.
