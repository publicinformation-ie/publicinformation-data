# Spec Delta

## Purpose

Defines how `data.publicinformation.ie` is served and published, so that published URLs stay stable, deploys are safe to repeat, and the size of the corpus is not limited by the host.

## ADDED Requirements

### Requirement: Published URLs survive a host change
Every file URL served by `https://data.publicinformation.ie/` before a host change SHALL return status 200 with identical bytes after it, at the same URL and without a redirect to another host.

#### Scenario: Every published file is compared
- **WHEN** the parity check compares the current host with the candidate host for the same commit
- **THEN** every file in the built `public/` tree returns 200 with the same sha256 on both hosts

#### Scenario: A file is missing on the candidate
- **WHEN** a published file returns anything other than 200 on the candidate host
- **THEN** the parity check fails and names the URL

### Requirement: Directory URLs keep their behaviour
A directory URL that has an index page SHALL serve that page, and the same URL without its trailing slash SHALL redirect to the form with the slash. An unknown path SHALL return status 404.

#### Scenario: Directory without trailing slash
- **WHEN** a client requests `/ns/cofog`
- **THEN** it is redirected to `/ns/cofog/`, which returns the index page

#### Scenario: Unknown path
- **WHEN** a client requests a path that is not published
- **THEN** the response status is 404, not 200

### Requirement: Response headers suit open-data clients
Every published file SHALL be served with `Access-Control-Allow-Origin: *`, support for byte-range requests, and the media type that matches its format, including Markdown, JSON-LD, Turtle, CSV, NDJSON and gzip.

#### Scenario: Cross-origin read of JSON-LD
- **WHEN** a browser on another origin requests a `.jsonld` file
- **THEN** the response allows any origin and its type is `application/ld+json`

#### Scenario: Large file resumes
- **WHEN** a client requests a byte range of a document bundle
- **THEN** the response is 206 with exactly that range

### Requirement: Merging to main publishes
A push to `main` that changes `public/` SHALL publish that commit's `public/` tree without a manual step. The same publish SHALL be available on demand.

#### Scenario: Data change merged
- **WHEN** a PR that changes a file in `public/` is merged
- **THEN** the changed file is served at its public URL after the publish workflow succeeds

#### Scenario: Repeated publish
- **WHEN** the publish runs again for the same commit
- **THEN** no file is uploaded or deleted

### Requirement: Indexes are published after the files they describe
A publish SHALL upload data files before the index and manifest files that list them, and SHALL delete removed files only after the new indexes are in place.

#### Scenario: Upload fails part-way
- **WHEN** a document bundle fails to upload
- **THEN** the publish fails, the previous `documents/index.json` is still served, and nothing is deleted

#### Scenario: Document withdrawn
- **WHEN** a document is removed from `public/documents/`
- **THEN** the new index without it is live before its files are deleted

### Requirement: Published content is visible promptly
After a successful publish, a changed URL SHALL serve the new content within 10 minutes, without a manual cache purge.

#### Scenario: Index updated
- **WHEN** a publish changes `documents/index.json`
- **THEN** a request made 10 minutes after the publish returns the new bytes

### Requirement: Publishing refuses unsafe input
The publish SHALL stop before its first write when the tree contains a Git LFS pointer in place of content, or when it would delete more than 10% of the files in a zone without explicit approval.

#### Scenario: LFS content was not downloaded
- **WHEN** a file to publish is a Git LFS pointer
- **THEN** the publish fails, names the file, and writes nothing

#### Scenario: Unexpected mass deletion
- **WHEN** a publish would delete more than 10% of a zone's files and approval was not given
- **THEN** the publish fails, reports the count, and writes nothing

### Requirement: Documents are published independently
Files under `/documents/` SHALL be stored separately from the rest of the site, with a separate credential. Publishing one part SHALL NOT be able to change or delete files of the other.

#### Scenario: Documents publish
- **WHEN** the documents part is published
- **THEN** only URLs under `/documents/` can change

### Requirement: The site stays within its host's size limit
While the active host limits the size of a published site, CI SHALL fail when the built `public/` tree exceeds that limit, and SHALL report the current size.

#### Scenario: Limit would be exceeded
- **WHEN** a PR takes the built tree over 1,000,000,000 bytes while GitHub Pages is the active host
- **THEN** CI fails and reports the size and the limit

#### Scenario: No size-limited host
- **WHEN** GitHub Pages has been retired
- **THEN** the guard no longer applies

### Requirement: Publishing does not depend on the git host
The whole publish SHALL run as one documented command on any machine that has the repository content and the storage credentials. It SHALL NOT need a git host's API, runner or environment variables.

#### Scenario: Publish without GitHub
- **WHEN** the publish command runs on a machine with no GitHub access or GitHub environment variables
- **THEN** it publishes the same files as the automated workflow does for that commit

#### Scenario: Workflow stays thin
- **WHEN** the automated publish workflow is inspected
- **THEN** it only prepares the checkout and credentials and calls the documented command

### Requirement: A publish cannot silently go backwards
The publish SHALL stop before its first write when `public/` has uncommitted changes, or when the commit does not descend from the last published commit, unless the operator explicitly approves it.

#### Scenario: Uncommitted changes
- **WHEN** `public/` has uncommitted changes
- **THEN** the publish fails, names the files, and writes nothing

#### Scenario: Stale checkout
- **WHEN** the commit being published is older than the last published commit and approval was not given
- **THEN** the publish fails, names both commits, and writes nothing

#### Scenario: Deliberate rollback
- **WHEN** the operator approves publishing an older commit
- **THEN** the site serves that commit's files

### Requirement: The homepage is served by the data site
The root URL SHALL return a page that links to every published dataset, the documents index and the user guides. It SHALL NOT redirect to another host.

#### Scenario: Visitor opens the root URL
- **WHEN** a client requests `https://data.publicinformation.ie/`
- **THEN** it gets status 200 with the dataset list, and no redirect to github.com

#### Scenario: New dataset published
- **WHEN** a dataset is added to `public/latest/` but is missing from the homepage
- **THEN** CI fails and names the dataset
