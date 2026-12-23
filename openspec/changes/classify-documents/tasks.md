# Tasks

## 1. Vocabulary

- [x] 1.1 Extend the vocabulary generator with COFOG mappings and more than one successor; verify tests cover a valid code, an unknown code, a missing code and a split area
- [x] 1.2 Add the `policy-area` scheme with the seven areas, definitions and scope notes; verify a maintainer has checked each COFOG code and the review block records it
- [x] 1.3 Register and catalogue the scheme and build its distributions; verify the generator's check mode and the vocabulary tests pass

## 2. Classification

- [x] 2.1 Add `policy_areas.yml` and its loader; verify tests cover a missing, unknown and deprecated area, and that `transport-policies` rebuilds unchanged
- [x] 2.2 Add `doc_type`, `period` and `reported_parts` to the `documents.yml` loader with the rules in the spec; verify a test for each rejection names the document
- [x] 2.3 Enter the values in `classification-agreed.csv`, and classify held documents and any curated since; verify the loader passes, every curated document has a type, and the values match the file
- [x] 2.4 Describe the new fields in the pipeline README "Adding a document"; verify the example entry loads

## 3. Publication

- [x] 3.1 Publish the four fields and the `policy_areas` list in `index.json`; verify tests cover the spec scenarios
- [x] 3.2 Update the bundle contract to the next minor version with field notes and consumer migration notes, and the changelog; verify the contract tests pass

## 4. Integration

- [x] 4.1 Rebuild the index and compare it with the published one; verify every `bundle_sha256` and existing field is identical and all documents are classified
- [x] 4.2 Run the current website's documents seed against the new index; verify it succeeds with no website change
