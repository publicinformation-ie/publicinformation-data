# pdf-conversion-bakeoff Specification

## Purpose

Defines the read-only PDF-to-HTML converter comparison experiment: how a converter row is added, evidenced and judged against a frozen decision rule, so that every adoption or rollback decision rests on comparable evidence with recorded provenance.

## Requirements

### Requirement: Verdicts use the frozen decision rule

A converter row's verdict SHALL be judged only against the decision rule frozen before any tool output was seen. A deviation SHALL be recorded in the experiment Log and in the Conclusion as a deviation. The frozen rule text SHALL NOT be edited.

#### Scenario: Row judged against the frozen rule

- **WHEN** a row's outputs are reviewed
- **THEN** its verdict names the rule items it meets and fails, or records `not judged` with a reason

#### Scenario: Deviation is recorded, not absorbed

- **WHEN** a decision departs from the frozen rule
- **THEN** the departure is written in the Log and listed in the Conclusion, and the frozen section is unchanged

### Requirement: Rows are labelled and never change each other

Each converter configuration SHALL be its own labelled row. A new converter, a version bump or a configuration change SHALL create a new row. Adding or running a row SHALL NOT overwrite, rename or re-score another row's outputs or verdicts. The reviewer MAY re-judge an item of an existing row. The new verdict is stored with its date, the latest verdict wins, and the change is written in the Log. A superseded configuration SHALL stay in the record, labelled `abandoned` with its failure reason.

#### Scenario: New library version gets a new row

- **WHEN** a converter is evaluated at a version different from an existing row's
- **THEN** a new row is added and the existing row's results and verdicts are unchanged

#### Scenario: Re-judging is logged

- **WHEN** the reviewer changes a verdict on an existing row
- **THEN** `rubric.json` keeps the new verdict with its date and the Log records the change

#### Scenario: Superseded configuration stays visible

- **WHEN** a configuration is replaced or abandoned
- **THEN** its outputs and error record stay in `results/` and the reason is recorded

### Requirement: Provenance is recorded before a row is judged

Before a row is judged, the experiment SHALL record for it: exact package and model versions, the effective configuration parameters, the inference engine, the compute device, the model download size, the code and weights licences, and the converter's own per-page errors. A row whose provenance is incomplete SHALL NOT be judged.

#### Scenario: Provenance complete

- **WHEN** a row's conversion completes
- **THEN** `results/versions.md` records its versions, configuration, engine, device, download size and licences, and its `run.json` records per-page errors

#### Scenario: Engine chosen at run time

- **WHEN** a converter can pick its inference engine at run time
- **THEN** the row sets the engine explicitly and records it, and never relies on automatic selection

#### Scenario: Truncated model output

- **WHEN** a model reply for a page ends before its closing tag
- **THEN** the page is recorded as truncated in `run.json`, and a rerun with a different output limit is a new row

#### Scenario: Provenance missing

- **WHEN** a row lacks any required provenance field
- **THEN** its verdict is withheld and the gap is recorded in the Log

### Requirement: Model weight licences are recorded as decision evidence

Every row whose converter is a candidate for adoption or fallback SHALL record its model weight licence by name, read from the installed package metadata, the model repository metadata or the model's primary licence text. The experiment's stated licence gap for that converter SHALL be updated when a licence becomes known, and only for the configuration that the licence covers.

#### Scenario: Weights licence established

- **WHEN** a converter's weights are under a named open licence
- **THEN** the licence is recorded against the row and the conclusion's licence item for that converter reflects it

#### Scenario: Licence covers one configuration only

- **WHEN** a licence is established for one configuration of a converter
- **THEN** the conclusion names that configuration and keeps the gap open for the others

#### Scenario: Licence unresolved

- **WHEN** a converter's governing weight licence text cannot be established
- **THEN** the row records the licence as unresolved and no adoption is proposed on that basis

### Requirement: Harness interventions are labelled

Output that the harness produces, and not the converter, SHALL be recorded in the row's `run.json` and named in its verdict. A converter option that produces the same output SHALL be tried before a harness intervention.

#### Scenario: Figures cropped by the harness

- **WHEN** the harness crops figure images from the source PDF because the converter emitted none
- **THEN** `run.json` records the intervention and the verdict for rubric item 3 names it

### Requirement: Subset-scoped evidence is declared

A row MAY be judged on a declared subset of pages or documents instead of the full corpus. The subset and the reason for it SHALL be recorded. The row's verdict SHALL be reported as subset-scoped, never as corpus-level evidence.

#### Scenario: Page-subset row

- **WHEN** a row converts a bounded page subset
- **THEN** the row records the pages, the documents and the reason, and every claim about it is labelled subset-scoped

#### Scenario: Partial rule 1 evidence

- **WHEN** a row has a structure verdict for fewer held documents than rule 1 needs
- **THEN** the per-document verdicts are recorded and rule 1 is recorded as `not judged — subset scope`

#### Scenario: Corpus claims need corpus runs

- **WHEN** a statement would claim a converter's behaviour on the whole corpus or on a document it never converted
- **THEN** that statement is not made in this experiment

### Requirement: Page-scoped rows render in the review page

The review page SHALL show a page outside a row's declared scope as `not converted`. It SHALL NOT show a blank cell or fail with a server error.

#### Scenario: Partially populated row

- **WHEN** a row has fragments for some review pages only
- **THEN** the other pages show `not converted` for that row, and rubric POSTs still write only to `results/rubric.json`

### Requirement: Heading trees keep every level the converter emits

A row's `headings.json` SHALL include every heading item the converter emits, at every level, including title-level items. A structure verdict SHALL be judged on that full list against the printed contents page.

#### Scenario: Level-1 heading emitted as a title

- **WHEN** a converter represents a chapter heading as a title item and lower headings as section headers
- **THEN** `headings.json` lists the chapter at level 1 and the lower headings below it

### Requirement: Every row is judged with the same rubric

Rows SHALL be judged on the same hand-review rubric items and through the same review path as earlier rows, so verdicts are comparable. A rubric item that does not apply SHALL be recorded as `n/a` with a reason, never as a pass. Machine signals, such as a list of output words absent from the PDF text layer, SHALL be evidence for the reviewer and SHALL NOT replace a rubric verdict.

#### Scenario: Comparable verdicts

- **WHEN** a new row is hand-reviewed
- **THEN** its items are scored with the existing rubric and stored with the other rows' verdicts

#### Scenario: Not-applicable item

- **WHEN** an item cannot be judged for a page
- **THEN** it is recorded as `n/a` with the reason

### Requirement: The experiment is read-only and reproducible

The experiment SHALL NOT modify any pipeline step output, golden file, `documents.yml` entry, converter configuration or published artifact, and SHALL verify that at the end of a run. The commands, pins and configuration needed to reproduce a row SHALL be recorded with the experiment.

#### Scenario: Inputs verified unchanged

- **WHEN** a run finishes
- **THEN** the input manifest is re-hashed and any mismatch fails the run loudly

#### Scenario: Row can be reproduced

- **WHEN** someone reproduces a row on a clean checkout
- **THEN** the recorded commands, pins and configuration are sufficient to do so
