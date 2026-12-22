# Hosting `data.publicinformation.ie`

**Status (2026-12-22):** `https://data.publicinformation.ie` is served by Bunny (pull zone 7238019). There is no standby host: GitHub Pages was retired on 2026-12-22. The `b-cdn.net` address serves the same Bunny content.

## Bunny resources

| Resource | Name | ID | Notes |
|---|---|---|---|
| Storage zone | `data-publicinformation-ie` | 2148156 | Everything except `/documents/`. Region DE, no replicas |
| Storage zone | `documents-publicinformation-ie` | 2148157 | Only `/documents/`. Region DE, no replicas |
| Pull zone | `data-publicinformation-ie` | 7238019 | Origin is the `data` zone. EU edge servers only, like the main site |

There are no replicas on purpose. Straight after a purge, a replica that lags behind could hand the CDN an old file.

## Pull zone settings
- Cache: 600 s on the edge and 600 s in browsers. Query strings are ignored.
- TLS 1.2 or later. HTTP redirects to HTTPS. IP addresses in logs are anonymised.
- Hostnames: the `b-cdn.net` one and `data.publicinformation.ie`. The Let's Encrypt certificate for the second was issued through DNS before the switch. Bunny renews it once DNS points to Bunny.
- Bunny's own CORS option is off, because it covers only some file types. Rule 5 replaces it.

## Edge rules

| Order | What it does | Action | Trigger |
|---|---|---|---|
| 1 | Block `.deploy-manifest.json` in any letter case | Block request | URL pattern |
| 2 | Serve `/documents/*` from the documents zone | Origin storage: zone ID, then zone name | `pattern:^https?://[^/]+/documents/.*$` |
| 3 | `/documents` to `/documents/` | Redirect 301 | `pattern:^https?://[^/]+/documents$` |
| 4 | `/ns/<name>` to `/ns/<name>/` | Redirect 301 to `https://%{Url.Hostname}%{Url.Directory}%{Url.Filename}/` | `pattern:^https?://[^/]+/ns/[^/%.]+$` |
| 5 | `Access-Control-Allow-Origin: *` | Set response header | `*` |
| 10 to 20 | `Content-Type`, one rule per file extension | Set response header | `*.<ext>` (and `*/` for `.html`), status is not 404 |

**Content types come from these rules, not from the upload.** Bunny Storage ignores the type sent with a file and serves `.md`, `.csv`, `.ttl` and others as plain binary. The values match `CONTENT_TYPES` in `src/lib/site_files.py`. `.xlsx` and `LICENSE` need no rule.

- **New file extension:** add it to `CONTENT_TYPES` and add a rule.
- **New folder with an `index.html` outside `/ns/`:** add a redirect rule like rule 3.

After any change here, run `uv run python scripts/check_site_parity.py build https://data-publicinformation-ie.b-cdn.net`. It must report no differences.

## Credentials

| Name | What it is | Where it comes from |
|---|---|---|
| `BUNNY_DATA_STORAGE_ZONE`, `BUNNY_DATA_STORAGE_KEY` | `data` zone name and password | Storage zone, Access tab |
| `BUNNY_DOCUMENTS_STORAGE_ZONE`, `BUNNY_DOCUMENTS_STORAGE_KEY` | `documents` zone name and password | Storage zone, Access tab |
| `BUNNY_PURGE_KEY` | Scoped API key with only `PullZone.Purge`, limited to this pull zone | Account, Scoped API keys. Shown once |
| `SITE_BASE_URL` | Address to purge. Set to `https://data.publicinformation.ie` on 2026-12-21 | Not secret |

They are stored in the GitHub environment `data-site`, which only `main` can use. Keep a copy in a password manager, because GitHub does not show a secret again.

**To replace one:** reset the zone password, or create a new scoped key and delete the old one. Then update the GitHub environment and the password manager. Scoped keys expire, so note the date.

## Automated publish

`.github/workflows/deploy-bunny.yml` publishes `public/` to Bunny. It runs on every merge to `main`, and can be started by hand with `gh workflow run deploy-bunny.yml --ref main`. It checks out full history and the LFS files, installs the build requirements, then runs `python scripts/deploy_site.py all --target bunny` with the environment's secrets and `SITE_BASE_URL`, which builds the FOI combined files, document archives and combined motions files, uploads both parts, purges and deletes. It then compares a sample of the live site with the commit (`check_site_parity.py --sample 100`): the homepage and main indexes every time, plus 100 other files that vary by commit. If that step fails, the publish has already happened: read the listed differences, then run the workflow again or roll back. Runs queue and are never cancelled. A merge into `main` therefore publishes to the live site within a few minutes.

## Publish by hand
1. Check out the commit to publish, with full history and LFS files (`git lfs pull`). The document archive build needs the LFS files present and no network.
2. An automated publish runs on every merge to `main`, so pause overlapping manual runs.
3. Set the variables above in your shell.
4. Run `uv run python scripts/deploy_site.py all --target bunny --dry-run`, then the same command without `--dry-run`. It builds the FOI combined files (`scripts/build_foi_combined.py`), document archives (`scripts/build_document_bundles.py`) and combined motions files (`scripts/build_motions_combined.py`) before planning.

If a run stops part-way, run it again. Details are in `scripts/README.md`.

## DNS

`publicinformation.ie` is served by Bunny DNS (zone 774990). The `data` record is a CNAME to `data-publicinformation-ie.b-cdn.net` with TTL 60 s. The certificate is managed by Bunny and renews over HTTP.

The root domain and `www` still point to the main website's pull zone.

## Roll back
- **Bad content:** check out the last good commit and publish it with `--allow-older-commit`. A revert on `main` is better when there is time.
- **Bunny outage:** there is no standby host. Wait for Bunny, or restore GitHub Pages as below.

### Restoring GitHub Pages

This works only while the built `public/` tree is under the 1 GB limit of GitHub Pages. `uv run python scripts/check_site_files.py` prints the size. Nothing in CI enforces the limit, so check it first.

1. Recover `.github/workflows/deploy-pages.yml` from git history: `git log --diff-filter=D -- .github/workflows/deploy-pages.yml` names the commit that deleted it, and `git checkout <that commit>^ -- .github/workflows/deploy-pages.yml` restores the file. Its size check step runs `scripts/check_site_size.py`, which no longer exists, so change that step to `scripts/check_site_files.py`. Merge it to `main`.
2. In the repository settings, enable Pages with source "GitHub Actions" and custom domain `data.publicinformation.ie`. The repository must be public.
3. Run the workflow (`gh workflow run deploy-pages.yml --ref main`) and wait for it to succeed.
4. In Bunny DNS, delete the `data` CNAME and add the five GitHub Pages records: A `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` and AAAA `2606:50c0:8000::153`, TTL 300.
5. Set `SITE_BASE_URL` to `https://data-publicinformation-ie.b-cdn.net`.
