# Test fixtures

- `gov_ie_transport_publications.html` — trimmed copy of the real gov.ie
  Department of Transport publications listing page captured on 2026-12-14
  from `https://www.gov.ie/en/department-of-transport/publications/`.
  The fixture keeps the real `main#main-content > div.gi-grid` listing
  markup with all ten cards (three `/publications/` cards and seven
  `/press-releases/` cards); page chrome/navigation/footer were removed.
  Expected listing candidates: the three `/publications/` cards (the
  press-release cards are not document-like listings):
  - Notice under section 39A Railway Order - Environmental Impact
    Assessment Report for proposed railway works, Dart+ Depot, Kilcock,
    County Kildare — 2026-12-01
  - Department of Transport Gender Pay Gap Report 2026 — 2026-11-19
  - Dublin Airport (Passenger Capacity) Act 2026 — 2026-11-17
- `gov_ie_transport_undated.html` — derivative of the first publication
  card from the same real page with only the date removed from the
  `gi-card-subheading` text (`Department of Transport; Publication`) to
  exercise the undated-listing-row path (`published_date: null`,
  `date_evidence: "not_stated"`). The card markup is otherwise unchanged.
- `seed_valid.json` — valid `research_seed.json` fixture with one dated
  seed row.
- `seed_malformed.json` — malformed seed fixture (missing required fields).
- `cofog_bodies.json` — small bodies slice with NACE fields for crosswalk tests.
- `motions_slice.json` — five real rows from the 2026-12-14
  `pipelines/minutes_pipeline/steps/export_motions/output.json` export:
  four glyphosate/herbicide keyword matches and one unrelated motion.
- `mini_documents.yml` + `input_plans_fixture.md` — mini existing
  inventories for `normalize_candidates` tests.
- `heritage_council_publications.html` — trimmed copy of the real Heritage
  Council publications listing page captured on 2026-12-14 from
  `https://www.heritagecouncil.ie/publications` (main region preserved).
  Used to pin non-gov.ie facet/year-link exclusion and surrounding-heading
  titles for image-only PDF links.
