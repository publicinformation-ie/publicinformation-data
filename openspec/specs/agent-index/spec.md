# agent-index Specification

## Purpose
Gives LLM agents and other automated readers one short, generated entry point at the root of the data site that links to every dataset and to the metadata needed to analyse it correctly.

## Requirements

### Requirement: Root llms.txt
The system SHALL publish `public/llms.txt`, served at `https://data.publicinformation.ie/llms.txt`, in the llms.txt Markdown format: a title, a one-paragraph summary, and sections of links.

#### Scenario: File present
- **WHEN** the site is deployed
- **THEN** `https://data.publicinformation.ie/llms.txt` returns the generated file

### Requirement: Index links every dataset and its metadata
The index SHALL list every dataset in `public/status.json`. For each dataset it SHALL link to the dataset's README, JSON Schema (where one exists), catalogue record, bindings and metrics (where they exist). It SHALL also link to the vocabulary registry, the glossary and `status.json`.

#### Scenario: Dataset added to status
- **WHEN** a new dataset entry appears in `public/status.json` and the index is regenerated
- **THEN** the index lists it with its available links

### Requirement: Index is generated and link-checked
The index SHALL be generated, never hand-edited. Every relative link and every link under `https://data.publicinformation.ie/` SHALL correspond to a file in `public/`.

#### Scenario: Broken link
- **WHEN** a linked file is removed from `public/`
- **THEN** the index check fails and names the link

### Requirement: Analysis rules stated up front
The index summary SHALL state, in plain words:
- coverage is partial (see `status.json`);
- absence must not be counted as zero (see the missingness vocabulary);
- same-named fields differ across datasets (see the glossary);
- figures should be computed with the published metric definitions.

#### Scenario: Rules present
- **WHEN** the index is generated
- **THEN** its summary contains the four rules, each linking to its source file
