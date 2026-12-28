# Follow-ups (maintainer's decisions, 2026-12-28)

## 1. `html` in `foi-request-files`: done

Version 1.2.0 accepts `html`, and `scripts/transform_foi_request_files.py` stops on any file type outside the schema. It was run after the export, so the 26 web pages are listed.

Problems still open are in the maintainer's local note `docs/open-issues-2026-12-28.md`.

## 2. Decision text withheld from web page rows: clear wordings done

`decisions` in `html_logs.json` maps wordings per body. Text that does not state a decision stays withheld.

- **Do not forget:** these rows have no decision in the dataset: DCU 42 (mostly dates typed in the decision column), CCPC 25 (ongoing or pending), GNI 1 ("Varied"). Counts are from the saved pages.
- Read the step's errors after each run, and add any clear new wording.
