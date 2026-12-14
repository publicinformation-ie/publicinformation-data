# map_domains

Validates `domains.json` strictly (missing required keys such as
`motion_keywords`, duplicate `domain_id`, bad slugs/types are
process-fatal). Assigns each normalised candidate `domain_refs` from its
`domain_hint` (a string or list of strings from source/seed inputs)
matched against `domain_id` or slugified domain title; unknown hints log
`UnknownDomainHint`. No text classifier or keyword inference is used for
candidate assignment in the pilot. One candidate record is kept with its
canonical `candidate_id` and may carry several domain refs (many-to-many
traversal).

Builds `domain_register` records (one per domain) with `cofog_codes`,
resolved `owner_public_body_ids` (via `domain_model.resolve_body`;
unresolved names log `UnresolvedDomainOwner` and are omitted),
`motion_keywords` copied from `domains.json`, and empty
`motion_cluster_ids` (filled by `link_motion_topics`).

- Reads: predecessor candidates (`--input`), `domains.json` (`--domains`),
  public-bodies candidates (`--candidates`).
- Writes `output.json` (`summary`, `results` candidates with
  `domain_refs`, `domain_register`), `errors.json`, `pipeline-status.json`.
