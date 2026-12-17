# Case Study: Making a Multi-Stage Submission Workflow Auditable

## Problem

dbGaP submission is not a single export. It is a chain of handoffs: eligibility search, study assignment, cumulative subject/sample tables, sequence metadata from a curator workbook, checksum manifests, file transfer lists, and post-ingestion updates. Each handoff has different identity rules. A dataset is not a sample, a multi-assay parent is not always the file owner, and a checksum can expose duplicate records that look valid in a spreadsheet.

The original workflow lived in notebooks and operator knowledge. That was fast for experts and fragile for everyone else: study values were edited in cells, paths drifted, and failures were diagnosed from row counts after the fact.

## Approach

The workflow was rebuilt around four invariants.

1. **One run is one study-version.** Notebooks 2-5 load a JSON config through `dbgap_config.py`. Study IDs, versions, groups, organs, dataset IDs, workbooks, and output targets come from the config, not from edited cells.
2. **Every identity change is checked.** Dataset/sample/library joins, parent/component expansion, non-reference rows, and file deduplication all have count, uniqueness, or coverage checks.
3. **Manual gates stay manual.** Portal uploads, provider approvals, curator waits, checksum jobs, SRA transfer, and database updates are explicit stop points.
4. **Outputs are validated, not assumed.** A read-only validator checks table shape, key uniqueness, DD coverage, sequence metadata completeness, checksum uniqueness, file-slot gaps, and transfer-list overlap. Manual checklists cover the judgment calls.

## Design decisions

- **Config over templates.** A single JSON contract replaced study-specific parameter cells and made stale-run mistakes visible in preflight.
- **Explicit dataset-ID mode.** When a submission scope is a known list, the IDs are authoritative. Multi-assay parents expand to components and cumulative lookups are skipped deliberately.
- **Evidence-producing failures.** Duplicate checksums, missing files, missing reads, and out-of-scope datasets are written to reports rather than silently dropped.
- **Environment-specific helpers stay out of code.** Checksum and sequence-metadata helper locations are optional config fields, not hardcoded cluster paths in notebook prose.
- **Public source, private data.** The repository includes notebooks, references, and examples only. Study outputs, curator workbooks, local configs, credentials, and identifier lists are excluded.

## Validation highlights

The workflow has been exercised on HuBMAP and SenNet runs covering cumulative tables, explicit ID lists, organ-scoped runs, multi-assay components, non-reference libraries, and header-only zero-match cases. Validation reports use `PASS`, `WARN`, and `FAIL` with file, check, count, and action. Accepted exceptions are documented in the risk register with the reason and the evidence file that records them.

## What this demonstrates

- Turning an SOP into an executable system without hiding its human gates.
- Designing around identity and cardinality instead of assuming joins are safe.
- Building review artifacts that a curator, engineer, or auditor can inspect.
- Separating portable workflow logic from sensitive operational data.
