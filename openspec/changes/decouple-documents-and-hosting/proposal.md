# Proposal

## Why

`public/` is about 937 MB and GitHub Pages caps a published site at 1 GB. Documents average 5.6 MB each, so the planned document expansion would stop deploys after roughly 11 to 24 more. Separately, the document and actions pipelines are tangled into the rest of the repo, so every PR runs every test suite, and a later move to their own repo would be risky.

The project also prefers EU providers and treats GitHub as a temporary host, so publishing and checks should not be tied to it.

This change removes the hosting limit, ends the use of GitHub Pages, and draws a clean line around the documents side. All three are useful even if the repo is never split.

## What Changes

**Hosting**
- Serve `data.publicinformation.ie` from Bunny storage and CDN instead of GitHub Pages. Every existing URL keeps working.
- Keep documents in their own storage zone, with their own credential, so a separate repo could publish them later.
- Publish with a sync tool that uploads only changed files and writes indexes last. Merging to `main` still publishes.
- Make publishing one command that runs on any machine. The GitHub workflow only calls it.
- Give `data.publicinformation.ie/` its own homepage. Today it redirects to a README on github.com.
- Add a size guard that fails CI before the Pages limit is reached. Remove it, with the Pages workflow, once the move is proven.

The whole host moves, not only `/documents`: DNS cannot send one path of a hostname to a different provider.

**Boundary**
- Record which files belong to the documents side, the data side, or both, in one committed file, and enforce it with a test.
- Place `document_pipeline`, `actions_pipeline`, `policy_library_pipeline`, their datasets and their scripts on the documents side.
- Replace direct reads across the boundary with published files.
- Add `public_body_id` to the `public-bodies` dataset (additive, 2.0.0 to 2.1.0). The documents side needs that id, and no published file covers every body.
- Publish the documents side's pipeline state as a file that `status.json` is built from.

**CI**
- Run only the suites a PR can affect, in parallel. Pushes to `main` still run everything. The required check stays `verify`.
- Make the checks one command that runs on any machine, so another CI provider needs only a short config file.

**Not in this change:** creating a new repo, moving git history, changing PDF conversion, or untracking `public/documents`.

**Still on GitHub afterwards:** the repo and its pull requests, the machines that run CI, Git LFS storage, and repo links in dataset READMEs and catalogue files. Those belong to a later move to another git host.

## Capabilities

### New Capabilities
- `data-site-hosting`: how the public data site is served and published, including URL and header compatibility, publish order, safety and independence from the git host.
- `repository-boundary`: which side owns each file, and how the sides may depend on each other.
- `ci-scoping`: which checks run for a given change, what the required check guarantees, and how to run them anywhere.
- `public-bodies-dataset`: the stable numeric body id in the published Public Bodies dataset.

### Modified Capabilities
- `dataset-status-report`: a dataset's pipeline state may come from a published state file instead of local pipeline outputs.

## Impact

- **Workflows:** `ci.yml` is restructured. `deploy-pages.yml` is replaced by a Bunny publish workflow.
- **Code:** a new storage sync tool that shares its client with `scripts/publish_artifacts.py`; `build_status.py`; `transform_public_body_actions.py`; `publish_public_bodies.py`; and the `policy_library_pipeline` steps that read CSO and minutes outputs.
- **Tests:** document and action tests in `tests/` move to `tests/documents/`.
- **Homepage:** `public/index.html` becomes a real page, and `tests/test_public_navigation.py` changes with it.
- **Public data:** one added column in `public-bodies`, one added file at `/documents/pipeline-state.json`. No URL is removed.
- **Web repo:** no code change expected. Its document seed and reference mirror are checked against the new host before cutover.
- **Owner actions:** create the Bunny zones and credentials, keep a copy of the credentials outside GitHub, switch DNS, and approve the retirement of Pages.
- **Cost:** Bunny storage and traffic for about 1 GB of files, on the account the main site already uses.
