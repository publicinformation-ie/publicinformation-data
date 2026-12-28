# HTML disclosure log fixtures

Saved copies of public web pages, used by the HTML log tests. Live copies were
fetched with a plain GET on 2026-12-28. Wayback copies are the raw (`id_`)
capture of the dated snapshot.

| File | Source URL | Date of copy | Form |
|---|---|---|---|
| `gni.html` | https://www.gasnetworks.ie/about/model-publication-scheme/disclosure-log | 2026-12-28 | full |
| `gni_20250715111046.html` | https://web.archive.org/web/20250715111046id_/https://www.gasnetworks.ie/about/model-publication-scheme/disclosure-log | 2025-07-15 | full |
| `gni_20260714225755.html` | https://web.archive.org/web/20260714225755id_/https://www.gasnetworks.ie/about/model-publication-scheme/disclosure-log | 2026-07-14 | full |
| `phecc.html` | https://phecc.ie/freedom-of-information-foi-publication-scheme/ | 2026-12-28 | full, two supplier names replaced |
| `dcu.html` | https://www.dcu.ie/foi/freedom-information-disclosure-logs | 2026-12-28 | trimmed |
| `ccpc_index.html` | https://www.ccpc.ie/about-us/corporate-information/governance/freedom-of-information | 2026-12-28 | trimmed |
| `ccpc_2025.html` | https://www.ccpc.ie/about-us/corporate-information/governance/freedom-of-information/foi-disclosure-log-2025 | 2026-12-28 | trimmed |
| `ccpc_2026-q1.html` | https://www.ccpc.ie/about-us/corporate-information/governance/freedom-of-information/foi-disclosure-log-2026-q1 | 2026-12-28 | trimmed |
| `dpc_index.html` | https://www.dataprotection.ie/en/about/corporate-governance/freedom-information/freedom-information-disclosure-log | 2026-12-28 | trimmed |
| `dpc_2022.html` | https://dataprotection.ie/en/freedom-information-disclosure-log-2022 | 2026-12-28 | trimmed |
| `dpc_2023.html` | https://www.dataprotection.ie/en/freedom-information-disclosure-log-2023 | 2026-12-28 | trimmed |
| `loetb.html` | https://loetb.ie/organisation-support-development/corporate-services/freedom-of-information/foi-publication-scheme/foi-disclosure-log/ | 2026-12-28 | trimmed |
| `crr.html` | https://crr.ie/corporate-governance | 2026-12-28 | trimmed |
| `fiosru.html` | https://www.fiosru.ie/compliance/publication-scheme/foi-disclosure-log-2024/ | 2026-12-28 | trimmed |

"Trimmed" keeps the page's tables and its links to log pages and sections, and
drops everything else.

Some people's names, and names that identify them, are replaced with invented
ones: in the log rows of `ccpc_2025.html`, `ccpc_2026-q1.html`, `crr.html` and
`dcu.html`, and in the supplier payment tables of `phecc.html` (`Supplier A`,
`Supplier B`). The hashes in `html_logs.json` `redactions` are of the live text,
so they do not match these copies.
