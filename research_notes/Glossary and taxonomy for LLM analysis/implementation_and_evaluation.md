# Glossaries, taxonomies and ontologies for rigorous LLM analysis at PublicInformation.ie

## 1. What artifacts should be published for different consumers, and how do they fit static GitHub Pages?

### Takeaway
Publish one authoritative source and generate several clearly-labelled derivatives: human HTML/Markdown glossary pages, SKOS Turtle as the semantic master, JSON-LD/JSON/CSVW for application use, small schema.org `DefinedTerm` views for discoverability, JSON Schema enums only for small closed value sets, and a lightweight agent index such as `llms.txt` plus Markdown. Treat query endpoints and MCP tools as separate hosted services, not GitHub Pages features. The repository already has most of this pattern in place.

### Cited Findings
- SKOS is a W3C data model for thesauri, classification schemes, subject headings and taxonomies. Concepts are identified by URIs and can carry labels, notations, documentation notes, hierarchical/associative relations and mappings to other schemes; SKOS is explicitly lightweight and can be used alone or alongside OWL. [SKOS Reference](https://www.w3.org/TR/skos-reference/)
- Schema.org's `DefinedTerm` supports `name`, `termCode`, `description`, `inDefinedTermSet`, `alternateName`, `sameAs` and related properties, but its published property list does not provide SKOS-style `broader`/`narrower`, mappings or change notes. It is best treated as a discovery/HTML-markup derivative, not the authoritative taxonomy. [Schema.org DefinedTerm](https://schema.org/DefinedTerm)
- CSV on the Web metadata can describe column names, datatypes, descriptions, primary keys and `aboutUrl`, and supports conversion of CSV to RDF or JSON. [W3C Metadata Vocabulary for Tabular Data](https://www.w3.org/TR/tabular-metadata/), [CSVW Primer](https://www.w3.org/TR/tabular-data-primer/)
- JSON Schema's `enum` keyword restricts a value to a fixed set of allowed values; it validates instance values but does not itself define concepts, scope notes, hierarchy or cross-scheme mappings. [JSON Schema: Enumerated values](https://json-schema.org/understanding-json-schema/reference/enum)
- A JSON-LD context maps terms/keys to IRIs and controls compaction and expansion; it supplies shared naming semantics but not a complete vocabulary model or validation rules. [JSON-LD 1.1](https://www.w3.org/TR/json-ld11/)
- DCAT-AP identifies controlled vocabularies to use for metadata fields and models datasets as catalogues, datasets and distributions. [DCAT-AP 3.0](https://semiceu.github.io/DCAT-AP/releases/3.0.0/); the EU Publications Office publishes controlled vocabularies and code lists as reusable assets. [EU Vocabularies](https://op.europa.eu/en/web/eu-vocabularies/controlled-vocabularies)
- The `llms.txt` proposal (v2.1) is a Markdown file at a site root or subpath that gives agents a short overview and links to detailed Markdown, deliberately keeping detail behind links. The author describes it as an open community proposal, not a ratified standards-track specification. [llms.txt](https://llmstxt.org/)
- GitHub Pages is static hosting: GitHub states that it does not support server-side languages such as PHP, Ruby or Python, and documents a soft bandwidth limit of 100 GB per month and a soft limit of 10 builds per hour. [GitHub Pages: creating a site](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site), [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)
- The Model Context Protocol defines resources (context/data for the model or user) and tools (functions the model can execute, with JSON-Schema input definitions); tools are model-controlled. [MCP specification](https://modelcontextprotocol.io/specification/2025-06-18)
- The repository already publishes SKOS Turtle, JSON, CSV, CSVW metadata and Markdown for several vocabularies, including `cofog-1999` and `transport-activity`. [Vocabulary directory](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/vocabularies), [cofog-1999.ttl](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/vocabularies/cofog-1999.ttl)
- The repository also has HTML resolver pages under `/ns/{scheme}/`, and its SKOS concepts use hash URIs such as `https://data.publicinformation.ie/ns/transport-activity#RT1`. [Repository `public/ns`](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/ns), [transport-activity.ttl](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/vocabularies/transport-activity.ttl)
- The existing DCAT catalogue record for COFOG lists separate JSON, CSV and Turtle distributions, links the CSV to CSVW and the Turtle to SKOS via `dct:conformsTo`, and records provenance with `prov:wasGeneratedBy`. [dataset-cofog-1999.ttl](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/catalog/dataset-cofog-1999.ttl)
- Some dataset JSON Schemas already carry fixed enums (for example, motion meeting type and active-travel funding stream). [motions.schema.json](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/schemas/motions.schema.json), [active-travel-allocations.schema.json](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/schemas/active-travel-allocations.schema.json)
- `public/topics.json` currently combines topic labels with keyword arrays and precomputed match counts (the Housing entry shows 4,443 matches); it is a lightweight keyword grouping, not a formally governed concept scheme. [topics.json](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/topics.json)

### Inferences
- Recommended artifact set, with explicit roles and no duplicate authority:
  - **Authoritative editorial source** (one file per vocabulary, preferably JSON or YAML in a reviewed source directory): term IDs/notations, labels, definitions, scope notes, hierarchy, mappings, provenance, status and version. Generate everything else from it.
  - **SKOS Turtle**: semantic master distribution for RDF consumers, validation and crosswalks. Publish alongside JSON-LD for web/JS consumers; do not maintain two hand-edited RDF serialisations.
  - **Human glossary pages**: static HTML/Markdown derived from the source, with stable term anchors, definitions, scope notes, examples, parent/child links and version/date. Existing `/ns/.../index.html` pages show this pattern; the glossary can also support client-side search over a small JSON index without a server.
  - **CSV + CSVW metadata**: flat term-list distribution for spreadsheets and analysts. Keep it derivative and lossy by design; do not use a flat CSV to represent rich hierarchy or multiple mappings.
  - **Compact JSON term list / JSON-LD**: convenient for applications and LLM retrieval; include stable IDs, labels, definitions, aliases, status and scheme version. JSON-LD can be generated from the same source and should not be the only authoritative form.
  - **schema.org `DefinedTerm`/`DefinedTermSet`**: optional JSON-LD embedded in human glossary pages for search/discovery and simple consumers. It cannot replace SKOS for hierarchy/mappings/change management.
  - **JSON Schema enums**: generate only for small, closed, stable code lists (e.g. a status list) and link each schema version to the vocabulary version. For open or evolving topics, prefer a reference/registry plus validation against the vocabulary; hard-coded enums become stale and create a second source of truth.
  - **Dataset-level JSON-LD context**: add or reuse a versioned context that maps columns to IRIs; also publish a human/machine data dictionary. Contexts should be immutable at versioned URLs, because changing a shared context changes the meaning of existing JSON-LD documents.
  - **Agent-facing index**: a short `llms.txt` (and optional Markdown page versions) pointing to dataset knowledge cards, vocabularies, schemas, caveats and example queries. Treat it as a cheap discovery/onboarding aid, not a correctness or access-control mechanism; there is no guarantee a given agent fetches or honours it.
  - **Query access/MCP**: do not attempt server-side SPARQL or live aggregation on GitHub Pages. Use precomputed aggregate files, small static indexes, or client-side WASM query as an optional convenience; if live tools are needed, host an MCP server or HTTP API separately, with authentication/prompt-injection/security review. A local stdio MCP server distributed as a package over the repository is an option, but adds installation and maintenance costs.
- A static content-negotiation limitation follows from GitHub Pages' lack of server-side code: an Accept-header resolver returning HTML or Turtle at the same URI is not a built-in Pages capability. Hash URIs plus explicit `.ttl`/`.jsonld` links are a practical compromise; if true 303/content negotiation is required, use an external resolver (e.g. a w3id redirect) with an explicit ownership and testing plan.
- The repo should extend its existing generated vocabulary/catalog pattern rather than create a parallel vocabulary system. A registry/manifest should list each scheme, version, owner, source, distributions, dataset bindings and status; the human glossary can be a view over several schemes rather than a new master document.
- Pros/cons summary for static hosting:
  - SKOS/JSON/CSV files: cheap, diffable, cacheable, works offline; no auth, no live query, requires consumer tooling for hierarchy.
  - HTML glossary: discoverable and citable; drift risk unless generated; accessibility/search need testing.
  - JSON Schema enums: strong generation-time constraint; poor for evolving/open vocabularies and carries no definitions.
  - `llms.txt`/Markdown: low cost; adoption and compliance unproven; can go stale.
  - MCP/API: enables deterministic tools and live queries; adds hosting, auth, versioning, security and observability burden.

### Gaps
- No independent, peer-reviewed evidence was found on how often production agents actually fetch and follow `llms.txt`, or on measurable accuracy gains from it; the official site reports adoption and Lighthouse checks, but that is not an efficacy study.
- No data on the current repository's external consumer mix or query volume; artifact priorities should be tested against real usage rather than assumed.

## 2. How should vocabularies be generated, validated and versioned from authoritative repo inputs?

### Takeaway
Use a fail-closed generator from one reviewed source per scheme, with stable concept URIs, explicit provenance/version metadata, machine checks in CI, and a human review path for semantic changes/mappings. SKOS integrity checking is necessary but insufficient; add SHACL or application-level checks for the quality problems SKOS deliberately leaves open.

### Cited Findings
- SKOS has fewer integrity conditions than a closed-world database model would have; a study of 15 existing SKOS vocabularies found quality issues in all of them and proposed computable checks beyond the specification's integrity constraints. [Finding Quality Issues in SKOS Vocabularies](https://arxiv.org/abs/1206.1339), [SKOS Reference §1.4](https://www.w3.org/TR/skos-reference/#L831)
- SHACL is a W3C language for validating RDF graphs against shapes and produces a validation report with focus nodes, paths, values, severities and messages. [SHACL](https://www.w3.org/TR/shacl/)
- SKOS provides documentation properties including `definition`, `scopeNote`, `changeNote`, `historyNote`, `editorialNote` and `example`, plus lexical labels and notations. [SKOS Reference §7](https://www.w3.org/TR/skos-reference/#notes)
- SKOS mapping properties include `exactMatch`, `closeMatch`, `broadMatch`, `narrowMatch` and `relatedMatch`; `exactMatch` is transitive and a sub-property of `closeMatch`, while `closeMatch` is not transitive; `exactMatch` is disjoint with `broadMatch` and `relatedMatch`. [SKOS Reference §10](https://www.w3.org/TR/skos-reference/#mapping), [SKOS Primer](https://www.w3.org/TR/skos-primer/)
- DCMI provides version/replacement properties such as `dcterms:isVersionOf` and `dcterms:isReplacedBy`; FAIR includes globally unique persistent identifiers and detailed provenance. [DCMI isVersionOf](https://www.dublincore.org/specifications/dublin-core/dcmi-terms/terms/isVersionOf/), [DCMI isReplacedBy](https://www.dublincore.org/specifications/dublin-core/dcmi-terms/terms/isReplacedBy/), [FAIR Guiding Principles](https://www.nature.com/articles/sdata201618)
- W3C's Cool URIs guidance discusses hash URIs and 303/content-negotiation patterns for persistent RDF identifiers. [Cool URIs for the Semantic Web](https://www.w3.org/TR/cooluris/)
- The existing COFOG vocabulary generator validates source URL, source SHA-256, duplicate codes, missing parents, counts, dates and control characters; tests assert that invalid input stops execution before published files are overwritten. [tests/test_cofog_vocabulary.py](https://github.com/publicinformation-ie/publicinformation-data/blob/main/tests/test_cofog_vocabulary.py)
- Existing vocabulary and catalog files already use `dct:source`, `dct:license`, `owl:versionInfo`, `dct:issued`, `dct:modified` and `prov:wasGeneratedBy`. [cofog-1999.ttl](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/vocabularies/cofog-1999.ttl), [dataset-cofog-1999.ttl](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/catalog/dataset-cofog-1999.ttl)
- The repository distinguishes an official external scheme (`cofog-1999`) from a project-defined extension (`cofog-1999-x-transport`), preserving the official vocabulary unchanged. [public/vocabularies](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/vocabularies)

### Inferences
- Minimum generator pipeline:
  1. Load reviewed source with a JSON Schema for the source format.
  2. Check identity/provenance: scheme ID, version, source URL/checksum, license, owner, retrieval date, change log.
  3. Check concept rules: unique URIs/notations, one preferred label per language, non-empty definitions/scope notes for terms used in analysis, valid parent references, no cycles, no deprecated term used by current mappings, symmetric inverse relations, mapping type constraints.
  4. Build SKOS, JSON/JSON-LD, CSV+CSVW, human Markdown/HTML and catalog records deterministically.
  5. Run SHACL shapes (or equivalent checks where RDF tooling is not available) and compare generated outputs to committed files. Fail the build on drift.
  6. Publish immutable versioned artifacts under a versioned path while keeping the scheme and concept URIs stable.
- Proposed versioning/deprecation policy:
  - Never reuse or reassign a concept URI/notation. Deprecate instead of delete; keep the concept resolvable with `owl:deprecated`/status, `skos:changeNote`, and `dct:isReplacedBy` where applicable.
  - Use a per-scheme semantic version plus `dct:modified` and a human changelog; treat concept removal, notation change, hierarchy break or mapping type change as breaking.
  - Keep old serializations available at versioned URLs; document which version a dataset binding or prompt was evaluated against. A stable scheme URI can point to the current version, while a version IRI/path identifies the exact artifact.
  - Record mapping evidence (source, reviewer, date, rationale) in the source or a companion crosswalk table; do not automate `exactMatch` from string similarity.
- Proposed CI drift/quality tests beyond the existing generator:
  - schema/source validation; deterministic byte-for-byte regeneration; validate SKOS with SHACL and run qSKOS-style checks (orphans, missing labels/definitions, disconnected concepts, cycles, duplicate notations, inconsistent mappings);
  - every value in a dataset column claimed to use a vocabulary must resolve to a term in the pinned version; inverse check that every term claimed as a binding is used or explicitly marked unused;
  - check schema enum lists against the vocabulary version; check catalog `dcat:Distribution` URLs, media types and `dct:conformsTo` links;
  - check deprecated terms are not introduced in new records; flag new terms without definitions/scope notes/reviewer;
  - link/checksum tests for external mappings; deterministic IRI tests; ensure no term URI contains a version or mutable label.
- Proposed human workflow: vocabulary PR with a short rationale, scope/inclusion-exclusion note, source citation, examples, affected datasets and mapping evidence; domain reviewer approval for semantic changes and mappings; automated checks required before merge; published changelog. Use `skos:editorialNote` for unresolved questions rather than guessing, consistent with the repository's fail-closed principle.
- Minimum viable fields:
  - **Scheme**: URI, title, description, license, source, owner/maintainer, version, issued/modified, status, changelog link.
  - **Concept**: URI, notation/code, preferred label, definition, scope note (when boundaries matter), status (active/deprecated), in-scheme, optional broader/related, optional mappings, source/change note, example(s).
  - **Binding**: dataset, column/field, source value or term, concept URI, match level, notes/denominator caveat, first-seen/last-verified version.

### Gaps
- No repository-wide vocabulary registry or single crosswalk/binding file was verified; the current artifacts appear to be per-scheme generators plus schema enums. The exact maintenance ownership and review cadence are not documented in the files inspected.
- No evidence yet on how external users consume `/ns` hash URIs or whether content negotiation is required by real consumers.

## 3. How should LLMs consume terminologies to reduce error, and why is context-stuffing a whole taxonomy often wrong?

### Takeaway
Use terminology as a retrieval and validation layer, not as a monolithic prompt: retrieve only relevant term definitions/scope notes, bind terms explicitly to data columns/values, constrain closed outputs with validated enums, force deterministic code/tool execution for aggregates, and surface denominators/caveats with the evidence. Full-taxonomy stuffing is justified only for small vocabularies; test it rather than assume it.

### Cited Findings
- Long-context models do not reliably use information throughout a long input: accuracy is often highest when relevant information is at the beginning or end and degrades for information in the middle, even for models explicitly built for long context. [Lost in the Middle](https://arxiv.org/abs/2307.03172)
- Adding irrelevant information to a prompt can dramatically decrease model performance on reasoning tasks. [Large Language Models Can Be Easily Distracted by Irrelevant Context](https://arxiv.org/abs/2302.00093)
- A comparison of retrieval-augmented generation and long-context LLMs found that, with sufficient resources, long-context LLMs consistently outperformed RAG on average, while RAG retained a significant cost advantage; the authors proposed routing between the two. This cautions against claiming retrieval always beats long context; the right choice is workload- and cost-dependent and should be evaluated. [RAG or Long-Context LLMs?](https://arxiv.org/abs/2407.16833)
- Structured Outputs can constrain model output to a supplied JSON Schema and guarantee schema adherence; that guarantee is about format/structure, not factual correctness or correct semantic mapping. [OpenAI Structured model outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- Program-aided language models use an LLM to generate a program that is executed by a standard interpreter/solver, separating language understanding from exact computation. [PAL: Program-aided Language Models](https://arxiv.org/abs/2211.10435)
- SKOS concepts and hierarchies are informal knowledge-organisation structures: the SKOS Reference states that SKOS is not a formal knowledge-representation language and that its structures do not have formal semantics and cannot reliably be interpreted as formal axioms or facts about the world. [SKOS Reference §1.3](https://www.w3.org/TR/skos-reference/)
- LLM judges exhibit position, verbosity and self-enhancement biases, and models can prefer outputs with lower perplexity/familiarity; LLM-as-judge is useful but not an unbiased gold standard. [Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685), [Self-Preference Bias](https://arxiv.org/abs/2410.21819)

### Inferences
- Recommended consumption architecture:
  - **Term lookup/retrieval tool**: given a query, return candidate concepts with URI, label, alt labels, definition, scope note, parent/children, status and scheme version. Use lexical search over labels/aliases plus optional embeddings; show exact IDs and do not let the model invent terms. Retrieve contents, not just a term list.
  - **Two-stage mapping**: first generate candidate terms with evidence; then validate each candidate against the pinned vocabulary and require the model to state the match type/uncertainty. Allow `unknown`/`needs_human_review` for open-world code sets; never silently force a term.
  - **Compact schema enums for closed choices**: for small code lists, put exact allowed IDs in JSON Schema and validate output after generation. Combine with the term definition/scope note in context so the model knows how to choose, not just what strings are allowed.
  - **Explicit data-to-concept bindings**: publish a machine-readable binding registry (`dataset`, `column`, `value`, `term URI`, match level, denominator/caveat, version). This is likely higher value than a standalone ontology because it tells the LLM which taxonomy concept actually corresponds to a data field and whether the correspondence is exact or approximate.
  - **Deterministic tools for aggregation**: do not ask an LLM to sum/count/compare rows mentally. Provide SQL/DuckDB/pandas-style tools or precomputed aggregate tables; let the LLM formulate a query and report the result with row count, filters, missing-data count, denominator and version. Tool output should include intermediate rows/provenance so the answer is reproducible.
  - **Caveat injection**: retrieve dataset knowledge-card fields (coverage, exclusions, units, known gaps, last updated, source quality) with each query/result. This reduces overclaiming and makes refusal correct when evidence is absent. Treat taxonomy definitions as definitions of categories, not as empirical evidence.
  - **Version pinning**: include vocabulary version and dataset build/version in prompts/tool responses; log them with outputs so analyses can be rerun.
  - **Post-hoc validation layer**: validate structured output against JSON Schema, vocabulary membership, hierarchy consistency, arithmetic recomputation and citation-to-source support. Use an LLM judge only for qualitative rubric dimensions, with human-calibrated rubrics and bias controls.
- Why not routinely stuff a whole taxonomy:
  - Long contexts degrade middle-position recall and can be hurt by irrelevant material; definitions of many near-synonyms or distractor terms can increase confusion and cost.
  - A large taxonomy usually contains terms not relevant to the specific question and may exceed practical/economic context budgets. Even when long-context models perform well, the comparison shows a cost trade-off, so full stuffing should be an explicit baseline, not the default.
  - Exceptions: a genuinely small vocabulary, or a question that requires global comparison across all concepts (e.g. classifying into any of 20 codes) may justify providing the whole small scheme. Evaluate full-scheme context against retrieval and structured output.
- Important semantic caution: `skos:broader` is not a logical subclass/part-whole guarantee, and `skos:related` is not causation. LLM prompts and validation should not infer "X is a kind of Y" or causal relationships from SKOS structure unless the scheme's editorial policy says so and a separate formal model justifies it.

### Gaps
- The evidence above is mostly generic QA/reasoning and tool-use work, not evaluations of LLM analysis over public-sector statistical datasets with SKOS. No direct study was found measuring the marginal accuracy gain from glossary vs SKOS hierarchy vs ontology on tasks like motions classification or funding aggregation.
- No data on which LLM/tooling PublicInformation users actually use, so the cheapest consumer format cannot be prioritised from evidence alone.

## 4. When should we use a single glossary, multiple taxonomies, or an ontology? What is the minimum viable schema and how much formalism is justified?

### Takeaway
Start with multiple small, separately governed SKOS concept schemes (one per dimension/dataset) plus a cross-cutting glossary view and explicit crosswalks. Do not build a single giant ontology. OWL-level formalism is justified only when formal inference/consistency checking is a real requirement; SKOS + SHACL + CI checks capture most practical value at much lower cost.

### Cited Findings
- SKOS is not a formal knowledge-representation language; making the knowledge in a thesaurus explicit as a formal ontology requires re-engineering and is described by the W3C as intellectually demanding and time-consuming. [SKOS Reference §1.3](https://www.w3.org/TR/skos-reference/)
- SKOS supports mappings between concept schemes (`exactMatch`, `closeMatch`, `broadMatch`, `narrowMatch`, `relatedMatch`), which allows separately maintained schemes to be related without merging them. [SKOS Reference §10](https://www.w3.org/TR/skos-reference/#mapping)
- DCAT-AP treats controlled vocabularies as shared external assets and expects metadata to use specified vocabularies where relevant. [DCAT-AP 3.0](https://semiceu.github.io/DCAT-AP/releases/3.0.0/)
- SKOS distinguishes concept schemes, concepts, collections and ordered collections; `skos:Collection` can group concepts without asserting a new concept hierarchy. [SKOS Reference](https://www.w3.org/TR/skos-reference/)
- The repository already separates the official COFOG scheme from the project-defined transport extension rather than mutating the official scheme. [public/vocabularies](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/vocabularies)

### Inferences
- Decision rule:
  - **Single glossary** when the need is shared vocabulary/definitions for people or prompts, with no structured values in data and little need for hierarchy. Cheapest to maintain; cannot validate classification or support roll-ups.
  - **Multiple SKOS schemes** when there are distinct dimensions with different owners, change rates or granularity (topic, status, organisation type, stage, outcome). This is the default recommendation. Each scheme has a clear scope, version and steward; crosswalks link them.
  - **Ontology (OWL/RDFS)** only when you need formal inference, disjointness/cardinality constraints, complex relations or cross-dataset reasoning that cannot be expressed as editorial notes and simple validation. Budget for ontology engineering, reasoner/tooling support and specialist review; most PublicInformation use cases do not yet justify it.
  - **Do not mix** statistical classifications, legal statuses, policy topics and organisational roles into one hierarchy merely because they are all "government terms". Keep dimensions separate and compose them via bindings/crosswalks.
- Composition pattern:
  - Publish a **registry/catalog record** per scheme (owner, scope, version, distributions, source, license, status, datasets using it).
  - Publish **crosswalks** as reviewed data (not inferred); state direction and match level. Use `skos:exactMatch` only when scope and granularity truly coincide; use close/broad/narrow/related for imperfect correspondences. Keep the source scheme unchanged.
  - Publish a **glossary view** that aggregates terms across schemes for human/LLM discovery, optionally via `skos:Collection` indexes or a generated page; it should not become the de facto master containing all semantics.
  - Link datasets to schemes with `dct:conformsTo`/catalog metadata, and fields to concepts with a binding registry or CSVW/JSON-LD annotations.
- Minimum viable schema (proposal):
  - Scheme: `@id`, title, description/scope, license, source, owner, version, issued/modified, status, changelog.
  - Concept: stable URI, notation/code, `prefLabel` (language-tagged), `definition`, `scopeNote`, optional `altLabel`, `example`, `broader`/`related`, `inScheme`, status/deprecation, provenance/change note.
  - Mapping: source concept, target concept, match type, evidence/rationale, reviewer/date.
  - Binding: dataset, column/value, concept URI, match level, caveat/denominator, vocabulary version.
- Formalism ladder: plain Markdown glossary → flat CSV/JSON with definitions → SKOS (labels/definitions/hierarchy/mappings) → SKOS + SHACL application profile + crosswalk/binding registry → OWL only if required. Each step should earn its maintenance cost by enabling a specific capability (validation, roll-up, cross-scheme mapping, inference).

### Gaps
- There is no settled universal rule for the "right" granularity or number of schemes; it depends on query/analysis use cases and governance capacity that have not yet been measured here.
- No assessment of existing staff/domain-expert capacity to maintain multiple schemes; maintenance burden is the main feasibility risk.

## 5. How should "rigorous accurate analyses" be evaluated?

### Takeaway
Evaluate terminology interventions with pre-registered, paired ablations on a versioned benchmark, using deterministic gold answers where possible, human-adjudicated gold for classification/extraction, claim-level support metrics for synthesis, and confidence intervals/paired comparisons. Include no-taxonomy, glossary-only, flat-list, full-taxonomy, retrieval and tool/code arms to separate structure from mere constrained output; audit LLM judges against humans.

### Cited Findings
- Pre-registration for predictive modelling responds to data-dependent decisions and test-set reuse; a lightweight template and qualitative study found it can force useful reflection, while the authors also acknowledge limitations. [Pre-registration for Predictive Modeling](https://arxiv.org/abs/2311.18807)
- Different analysts analysing the same dataset can reach different conclusions because of analytic choices, which motivates pre-specifying analysis choices and reporting deviations. [Many Analysts, One Data Set](https://journals.sagepub.com/doi/10.1177/2515245917747646)
- Language-model evaluations are experiments drawn from an unseen super-population; the literature proposes formulas for confidence intervals, differences between models and planning experiments to minimise statistical noise. [Adding Error Bars to Evals](https://arxiv.org/abs/2411.00640)
- LLM judges have position, verbosity and self-enhancement biases, and self-preference can reflect familiarity/perplexity; judge outputs need bias controls and validation against human judgments. [Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685), [Self-Preference Bias](https://arxiv.org/abs/2410.21819)
- ALCE evaluates generated answers with citations using correctness and citation quality (citation recall/precision, where cited passages must support the statement); shortcut cases show citation metrics can be gamed by citing too much or too little, so they should be paired with answer correctness and claim-support checks. [Enabling LLMs to Generate Text with Citations](https://arxiv.org/abs/2305.14627)
- Benchmark contamination (test data seen during training) can inflate scores; surveys distinguish static and dynamic evaluation and recommend contamination-aware designs. [Benchmark Data Contamination survey](https://arxiv.org/html/2406.04244v1)
- Datasheets for datasets document motivation, composition, collection and recommended uses to improve transparency for consumers. [Datasheets for Datasets](https://arxiv.org/abs/1803.09010)

### Inferences
- Task families and primary metrics:
  1. **Fact lookup/extraction**: exact answer/field accuracy, span precision/recall, citation precision, false-premise detection; gold from source records or dual annotation.
  2. **Aggregation/comparison**: exact numeric match, absolute/relative error, correct unit/denominator/filters, query execution correctness, reproducibility. Gold should be computed by code from a frozen dataset version.
  3. **Classification/coding**: top-1 accuracy, macro/micro F1, per-class recall (especially rare classes), hierarchical consistency (predicted child's ancestors), unknown/abstention rate, calibration; gold from independent human coding with adjudication.
  4. **Causal/qualitative synthesis**: claim-level entailment/support rate, citation recall/precision, unsupported-claim count, caveat/limitation coverage, overclaiming/causal-language rate, human rubric score. No single exact answer; predefine rubric and examples.
  5. **Refusal/uncertainty**: true-negative rate on unanswerable/missing-data questions, abstention calibration (coverage-risk), hallucination rate, confidence calibration (Brier/ECE where enough items).
  6. **Term alignment/tool use**: correct concept mapping rate, hierarchical distance of errors, correct tool/query selection, tool-call success and cost.
- Ablation ladder (paired on the same items, same model and token/tool budget where possible):
  - A: raw data/README only, no terminology.
  - B: flat term list/labels only.
  - C: glossary definitions/scope notes, no hierarchy.
  - D: full taxonomy stuffed into context (small schemes only; otherwise explicitly bounded).
  - E: retrieval/tool lookup of relevant terms/definitions.
  - F: taxonomy + explicit binding registry + deterministic query/code tool.
  - G: ontology/reasoner (only if one exists).
  - Controls: flat JSON Schema enum arm to separate "constraint of output space" from "semantic structure"; irrelevant/placebo glossary arm to test context effects; human expert baseline; multiple models and prompt variants.
- Gold-standard design:
  - Freeze dataset and vocabulary versions; compute deterministic aggregates/queries in code and archive the queries/results.
  - Use stratified sampling across bodies, years, dataset size, record format and class frequency; include negative/unanswerable items and ambiguous/out-of-scope items.
  - For qualitative/classification gold, use at least two independent annotators, adjudication and reported inter-annotator agreement; do not use model-generated labels as gold without human audit.
  - Hold out temporal records published after model training cutoffs where possible; avoid testing only on public examples likely in pretraining; consider paraphrase/perturbation and new-record tests to reduce contamination.
  - Pre-register: research questions, dataset/vocab versions, sampling, prompts, models/decoding, ablation arms, primary/secondary metrics, sample-size/power plan, exclusion rules, analysis and stopping rules; version the protocol in the repo or OSF and log deviations.
- Statistical analysis:
  - Report item-level uncertainty with 95% confidence intervals and paired differences because all arms see the same items; account for clustering (by body/document/annotator) and avoid treating correlated items as independent.
  - Pre-specify one or a small number of primary endpoints; report secondary metrics as exploratory with appropriate caution; power the study for the minimum effect of interest, not just "run 20 examples".
  - Report effect sizes and intervals, not only p-values; check robustness across models/prompts/seeds; report cost/latency per correct answer and tool-call counts.
- Benchmark ideas tailored to PublicInformation:
  - **Active-travel allocations**: ask totals/comparisons by year, county, funding stream, project category; gold computed from frozen NDJSON via SQL. Compare LLM-only vs LLM+glossary vs LLM+query tool. This directly tests denominators, filters, missing values and numeric exactness.
  - **Motions outcomes/topics**: classify motion text/outcome into the published status/outcome scheme or a small topic taxonomy; gold from audited records/dual coding. Measure accuracy, hierarchical consistency and abstention; compare flat enum vs SKOS scope notes vs retrieval.
  - **FOI disclosures statuses/bodies**: count/compare decision statuses and body types by year; filter by topic; gold computed from per-body NDJSON. Then test topic classification on a human-labelled sample, using the existing keyword topics as a baseline rather than gold.
  - **Policy library domains**: multi-label classification of policy documents against COFOG/transport activity schemes; expert-coded gold; metrics at exact and ancestor level, plus confidence calibration.
  - **Document library**: answer questions requiring citations from document sections, with/without glossary retrieval and term links; measure citation support/claim entailment and refusal when the document does not contain the answer.
- Common confounds to control:
  - Extra tokens/context length from taxonomy stuffing; irrelevant terms; retrieval quality/recall; prompt and term-order sensitivity; model/seed/version drift.
  - Constraint effect (enums narrow the output space) vs semantic content (definitions/hierarchy); always include a flat-enum control.
  - Contamination/pretraining familiarity with PublicInformation or source documents; contamination can inflate results.
  - Gold-label leakage or judge seeing the expected answer/taxonomy; evaluator bias, leniency and self-preference; use blind/randomised judging, multiple judges and human calibration.
  - Dataset and ontology version drift; denominators/coverage changes; missing data; selection bias in which bodies publish records; OCR/linkage errors.
  - Researcher degrees of freedom (many metrics/prompts/subgroups); pre-registration and reporting all pre-specified arms mitigate this.

### Gaps
- There is no existing validated gold benchmark or user-task sample for PublicInformation; all benchmark proposals above would need scoping and annotation budget.
- The literature gives limited direct evidence for LLM performance on tabular/statistical analysis with controlled vocabularies; most evidence is from QA, reasoning and citation benchmarks.
- Sample sizes for niche datasets may be too small for well-powered subgroup comparisons; pooling across datasets or treating items as a sample from a defined population will need care.

## 6. What bounded pilots and smaller native alternatives are most worthwhile?

### Takeaway
First invest in the "native" low-cost fixes that address common analysis errors: dataset knowledge cards, better READMEs/data dictionaries, explicit controlled values, denominator/caveat metadata and example queries. Then run one or two bounded pilots where ambiguity or cross-scheme mapping is the actual bottleneck—most likely active-travel aggregation and motions classification—with pre-registered success criteria before expanding to FOI, policy or document taxonomies.

### Cited Findings
- Datasheets for datasets propose documenting motivation, composition, collection and recommended uses to help consumers understand appropriate use. [Datasheets for Datasets](https://arxiv.org/abs/1803.09010)
- The repository already publishes machine-readable schemas, SKOS/CSVW vocabularies and per-dataset catalog records, so much of the publication plumbing exists. [public/schemas](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/schemas), [public/vocabularies](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/vocabularies), [public/catalog](https://github.com/publicinformation-ie/publicinformation-data/tree/main/public/catalog)
- The current `topics.json` is keyword-based and stores precomputed match counts, illustrating a low-cost but unvalidated classification shortcut that a taxonomy/evaluation could test. [topics.json](https://github.com/publicinformation-ie/publicinformation-data/blob/main/public/topics.json)
- GitHub Pages can host static generated pages/JSON/CSV/TTL and a curated `llms.txt`, but cannot run live query services. [GitHub Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site), [llms.txt](https://llmstxt.org/)

### Inferences
- Smaller native alternatives (do first; low effort, likely broad benefit):
  - **Dataset knowledge cards / expanded READMEs** for the 5–10 most-used datasets: purpose, unit of observation, coverage/period, exclusions, join keys, controlled values, denominators, known quality issues, update cadence, citation/license and 3–5 example questions. Effort estimate: 1–3 person-days per dataset (engineering + data-owner review), depending on existing documentation. Success: an analyst/LLM can answer "what does a row mean, what is excluded, what is the denominator" without guessing; audit sample shows fewer unsupported claims.
  - **Status/coverage metadata**: machine-readable coverage, missingness, last-updated, version, quality flags and link to changelog. Effort: 2–5 days for a shared schema plus per-dataset population. Success: no ambiguous "no data" vs "zero" answers in evaluation.
  - **Controlled-value clean-up and data dictionaries**: publish allowed values and definitions for fields currently free-text or weakly constrained; align JSON Schema enums with a registry. Effort: 2–5 days per dataset. Success: validation rejects unknown values; term drift decreases.
  - **Example query pack**: documented DuckDB/SQL/pandas recipes and precomputed aggregates for common questions. Effort: 2–4 days per dataset. Success: reproducible numeric answers with denominators; benchmark tool arm passes.
  - **Discovery files**: `llms.txt`, Markdown versions, catalog index and schema index. Effort: 1–2 days plus CI link checks. Success: agent can find the right dataset/vocabulary in a retrieval test; no claim of guaranteed adoption.
- Bounded pilot options (planning estimates, to be validated):
  1. **Active-travel allocations aggregation pilot** — lowest semantic risk because records are structured and gold aggregates are computable. Scope: 30–60 numeric/comparison questions across years/counties/funding streams, 3 arms (LLM-only, LLM+glossary, LLM+query tool/bindings). Effort: about 5–10 person-days (harness + gold queries + review). Success criteria: LLM+tool reaches high numeric exactness (e.g. ≥95% exact on deterministic items), materially beats LLM-only with paired CI excluding no difference, and every answer reports filters/denominator/version; if LLM+tool already solves it without taxonomy, stop taxonomy work for this dataset.
  2. **Motions status/outcome/topic pilot** — existing vocabularies/schemas and text records make this a natural classification test. Scope: 50–100 audited items, flat-enum vs glossary vs SKOS+scope notes vs retrieval. Effort: about 8–15 person-days including dual annotation. Success criteria: pre-registered improvement in macro-F1/hierarchical consistency or reduced unsupported mappings, with acceptable abstention; if flat enum matches SKOS, do not invest in hierarchy.
  3. **FOI statuses/bodies pilot** — high user value for cross-body comparisons, but larger annotation/data-quality burden. Scope: deterministic status/count questions plus 50–100 human-labelled topic/classification items; use existing keyword topics only as a baseline. Effort: about 12–20 person-days. Success criteria: exact aggregates and defensible topic coding with reported agreement; if body/status data quality dominates errors, prioritise data fixes over taxonomy.
  4. **Policy library domains pilot** — useful for multi-label and hierarchical evaluation, but needs domain expertise. Scope: expert-coded sample of policy documents against COFOG/transport activity; test exact vs ancestor accuracy and calibration. Effort: about 20–35 person-days. Success criteria: expert agreement adequate, taxonomy retrieval improves ancestor-level accuracy and calibration over flat labels; otherwise keep COFOG mapping as documentation only.
  5. **Document library pilot** — highest complexity because claim entailment and citation support require careful gold. Scope: 30–50 question-answer pairs over document sections with/without glossary/taxonomy retrieval; human-audited claim support. Effort: about 15–30 person-days. Success criteria: measurable reduction in unsupported claims and wrong-term usage without higher refusal on answerable items; otherwise restrict to better docs/metadata.
- Sequencing recommendation: run the native documentation/controlled-value work as the baseline for every pilot, then pilot active-travel aggregation (fast, deterministic) and motions classification (tests taxonomy structure). Treat FOI/policy/document schemes as follow-ons only if the first pilots show an effect and a named owner accepts ongoing maintenance. Recurring maintenance estimate: roughly 2–5 person-days per quarter per actively maintained scheme (reviewing additions, mappings, deprecations and CI failures), plus annotation/eval refresh; this is an assumption, not measured.
- Go/no-go rules: require a named domain owner, a pre-registered success threshold, a maintenance budget and evidence that errors are semantic/terminology errors rather than missing data or bad joins. If no effect beyond the flat-enum control or confidence interval is too wide, stop and keep the lighter documentation artifacts.

### Gaps
- Effort estimates are planning guesses, not measured from repository history; they need validation against actual task complexity and annotation availability.
- There is no user-demand or query-log evidence here to rank the pilot domains by expected value; the ordering above is based on data structure and evaluation feasibility.
- No evidence yet that a new taxonomy would outperform the existing keyword topics/schema enums on PublicInformation tasks; the pilots are designed to find out.
