# Changelog

All notable changes to the dbGaP submission skill and the workflow notebooks it documents are recorded here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Version headings are documentation baselines, not software releases. Per-study config files and generated study outputs are intentionally excluded.

## [Unreleased]

### Added

- Added this changelog and the standing rule that skill references or notebooks 1-5 must add an entry here before a change is reported complete.
- Added a public-facing `README.md`, `.gitignore`, and git repository initialization for sharing the workflow on GitHub.
- Sanitized notebooks for public release by clearing all outputs and execution counts and replacing concrete example identifiers with placeholders.
- Added optional `dataset_ids` run-config field for explicit HuBMAP/SenNet dataset selection in notebook 2; IDs are authoritative, multi-assay parents are expanded to components, and cumulative lookups are skipped.
- Added `dataset-id-fetch-report.csv` to notebook 2 outputs for requested/found/missing IDs and parent-expanded components.
- Added sanitized skill and workflow documentation, licensing, a security policy, and a public-release check script.
- Added optional `checksum_studies_dir` and `dbgap_code_dir` run-config fields for environment-specific checksum and sequence-metadata helper locations.

### Changed

- Notebook 2 eligible fetch now branches into explicit dataset-ID mode when `dataset_ids` is non-empty; group/organs mode is unchanged when the list is empty.
- Preflight reports the active dataset-ID mode and count.
- Skill references now document explicit dataset-ID scope, parent expansion, and the validation exception for cumulative checks.
- Replaced internal cluster paths and real study/sample identifiers in tracked documentation with configurable fields and placeholders.
- Expanded the root README and added a skill README plus a workflow case study for public review.

### Fixed

- Notebook 2 now writes a deduplicated sample-UUID manifest with `_id` plus the consortium-specific dataset ID column, and includes both single-assay primaries and multi-assay components.
- Notebook 3 now scopes SenNet files to both parent and component dataset UUIDs, normalizes file dataset UUIDs back to the multi-assay parent, and matches libraries by analyte so split components no longer collide on a shared parent UUID.
- Notebook 3 now paginates SenNet file-search results until exhaustion so fastq files beyond the first two pages are not missed.
- Notebook 3 now reports libraries with no sequence files in `missing-files.csv` and excludes them from the filled `Sequence_Data` sheet so the workbook validates without placeholder filenames.
- Added the `Chromatin` to `GENOMIC` analyte-class/library-source controlled-term mapping for SenNet ATAC-seq components.

## [1.0.0] - 2026-11-20

Initial baseline of recent workflow changes.

### Added

- Optional `organs` run-config field, parsed by `notebooks/dbgap_config.py`, with human-readable organ names for HuBMAP and SenNet.
- Organ scoping in notebook 2: eligible-dataset query helpers apply consortium-specific organ filters only to new eligible datasets, not to previous-submission reconciliation.
- Organ scoping in notebook 3: `df_seq`, `df_seq_datasets`, and the UUID manifest are reduced together, and excluded datasets are written to `sequence-organ-out-of-scope.csv`.
- SenNet-aware protocol handling in notebook 3: the protocol ID column is selected by consortium, and protocol reports use `sennet_www_protocols.csv` for SenNet.
- SenNet file scoping in notebook 3: files are filtered to the in-scope dataset UUID set before library mapping.
- Notebook 2 zero-result handling: typed empty DataFrames are created when no eligible datasets match, allowing v1 or narrow-filter runs to produce valid header-only tables.
- Documentation updates covering organ scoping, v1/no-SRA behavior, token handling, and zero-result expectations.

### Changed

- `load_run_config()` now returns `organs` on `RunConfig`, and all per-study configs gained an explicit `organs` list.
- `SKILL.md`, `references/notebook-runbook.md`, and `references/validation-checklists.md` now describe optional organ scope and the required organ-filter validation checks.
- Notebook 2 skips prior-submission groupby summaries when `df_prev` is absent and treats a missing `sra_result.csv` as no prior SRA export.
- Notebook 2 uses the consortium-specific dataset ID column in the missing multi-assay component branch.
- Notebook 2 preserves a `SUBJECT_ID` column in empty 5a output when all optional phenotype columns are dropped.

### Fixed

- Notebook 3 no longer raises `KeyError` on the HuBMAP-only `hubmap_id` field when processing SenNet protocol URLs.
- Notebook 3 no longer writes HuBMAP-only protocol report names for SenNet runs.
- Notebook 3 no longer runs HuBMAP checksum or UUID-manifest reconciliation during SenNet runs.
- Notebook 3 no longer fails the file-to-library join because of SenNet files belonging to out-of-scope datasets.
- Notebook 2 no longer fails on v1 runs where `df_prev` is `None`.
- Notebook 2 no longer fails when `sra_result.csv` is absent.
- Notebook 2 no longer emits an empty 5a file with no header on zero-dataset runs.

### Validation notes

- Example SenNet Heart+Lung run: 170 datasets retained, 0 out-of-scope, 281 library rows, 734 files, 0 missing files or reads.
- Example HuBMAP Heart run: the eligible group datasets were annotated as Bone Marrow, so the Heart filter matched 0 datasets; header-only outputs were produced and validated.
- Strict preflight passed with no blocking findings for the validated runs.
