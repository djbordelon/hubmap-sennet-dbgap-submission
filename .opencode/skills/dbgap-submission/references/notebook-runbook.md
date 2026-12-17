# Notebook Runbook

Per-notebook operational detail. Use section headings and anchors rather than fixed cell indices; the notebooks are edited over time and cell numbers drift.

## Shared conventions

### Run configuration

Notebooks 2-5 load one JSON run config through `notebooks/dbgap_config.py`:

- default: `notebooks/dbgap_run_config.json`
- per-study templates: `notebooks/run_configs/<phs>_<version>.json`
- alternate selection: `DBGAP_RUN_CONFIG=notebooks/run_configs/phs000000_v3.json`

The config cell exposes `study_number`, `version`, `consortium`, `group_names`, `configured_organs`, `configured_dataset_ids`, `study_dir`, `work_dir`, `controlled_terms_dir`, `dd_masters_dir`, `checksum_studies_dir`, `dbgap_code_dir`, `sequence_workbook`, `non_ref_workbook`, `non_ref_sheet`, `checksum_files`, `transfer_method`, `gz_files_csv`, `transfer_list_path`, `allow_transfer_list_overwrite`, `metadata_urls_path`, `bioproject_id`, `phs_access_num`, `source_path_prefix`, and `sample_filter`.

`checksum_studies_dir` and `dbgap_code_dir` are optional paths to environment-specific helper scripts. Leave them empty when the helper scripts are not available; they are not used to validate notebook outputs.

Before running:

- Confirm the printed `Run config: <phs>/<version> (<consortium>)` matches the requested study-version.
- Keep study-specific values in JSON, not in notebook cells.
- Do not edit `notebooks/dbgap_run_config.json` while a run is in progress; switch configs explicitly.
- A bare filename for a study input is resolved against the study-version directory.

### Paths

The config resolves paths; do not rely on the process working directory. Defaults:

- study folder: `studies/<phs>/<version>/`
- controlled terms: `notebooks/controlled-terms/`
- DD masters: `notebooks/DD-masters/`
- checkpoints and DS outputs: `study_dir` unless `work_dir` overrides it

Set `study_root` to `"."` for a legacy flat layout where study folders sit directly under the project root. Do not create symlinks or copy study data into a new layout without asking.

### Tokens

Notebooks 1-3 read `HUBMAP_TOKEN` and `SENNET_TOKEN` from the environment and fail with a clear error when the required token is absent. Export them in the shell that launches Jupyter. Never print or quote token values; tokens previously stored in notebooks should be rotated.

### Checkpoints

The notebooks write intermediate CSVs for troubleshooting into the configured `work_dir`. Keep them, name them predictably, and check freshness before restoring from them:

- `df_seq_datasets.csv` — fetched and normalized dataset records
- `df_files.csv`, `df_files_lib.csv` — file records and library mapping
- `df_seq_out.csv` — sequence metadata working table
- `df_seq_out_lib.csv` — library-level sequence metadata

Checkpoints are not source-of-truth outputs and must not be submitted.

---

## 1. `1_eligible-datasets-report.ipynb`

### Purpose

Produce a report of consortium datasets eligible for dbGaP submission. This notebook is provider-wide, not study-specific.

### Eligibility criteria

- status is Published
- contains protected human genetic sequence data
- has not already been submitted to dbGaP (for HuBMAP, `_source.dbgap_study_url` is null; check the SenNet equivalent before relying on the current commented-out filter)
- belongs to one of the requested groups, if `group_names` is non-empty

### Inputs

- HuBMAP and/or SenNet bearer token
- `consortium` selection
- optional `group_names` filter
- consortium search API

Use `hubmap-data-search` or `sennet-data-search` when the ElasticSearch query itself is in question.

### Key steps

1. Export the required token and select the consortium.
2. Fetch eligible datasets with the generic search helper.
3. Normalize hits with `pandas.json_normalize`.
4. Remove datasets already submitted.
5. Drop Elasticsearch bookkeeping columns.
6. Summarize by group, dataset type, and analyte class.
7. Write one workbook with a summary sheet and one sheet per group.

### Outputs

- `hubmap_eligible.xlsx`
- `sennet_eligible.xlsx`

Sheet names are truncated to 30 characters. Files are written to the working directory, not a study folder.

### Checks

- Every returned dataset meets all eligibility criteria.
- Group filter is applied consistently for both consortia.
- Counts by group/dataset type/analyte reconcile with the normalized table.
- No `_source.dbgap_study_url` values remain for HuBMAP.
- For SenNet, confirm whether the dbGaP-already-submitted filter should be enabled. The current code has it commented out; do not silently change this without the user.

### Gate

After the report: the human assigns datasets to a study, confirms the Study Config, and registers/updates the study. Do not proceed to notebook 2 until the study number and version are known.

### Failure signatures

| Symptom | Check |
|---|---|
| Empty report | token, consortium, group names, status/protected filters |
| Duplicate rows | pagination or `json_normalize` record path |
| Wrong groups | exact vs partial group-name matching |
| `KeyError` | API field drift; inspect raw hit |

---

## 2. `2_make-subject-sample-tables.ipynb`

### Purpose

Build the cumulative subject and sample tables for a study-version, plus the dataset UUID manifest used to generate checksums.

Cumulative means: include subjects and samples from previous versions of the study, not only the newly eligible datasets. When `dataset_ids` is configured, this rule is superseded: the listed IDs plus expanded components are the full scope.

### Prerequisites

- study number and version confirmed
- Study Config exists
- previous versions’ datasets are discoverable through the consortium search API
- optional SRA export (`sra_result.csv`) for the cross-check

### Inputs

- `HUBMAP_TOKEN` and/or `SENNET_TOKEN` in the environment
- active run config for `group_names`, `study_number`, `version`, `consortium`, optional `organs`, and optional `dataset_ids`
- `<study_dir>/sra_result.csv` when performing the SRA comparison and `dataset_ids` is empty
- master DDs from `dd_masters_dir`
- controlled terms from `controlled_terms_dir` where applicable

### Key steps

1. Load the active run config and confirm the printed study/version and dataset-ID mode.
2. If `dataset_ids` is empty, fetch datasets already submitted in the study by querying the search API with the study number; optionally compare with the SRA CSV. If `dataset_ids` is non-empty, skip previous-submission and SRA reconciliation.
3. Fetch eligible datasets:
   - with `dataset_ids` empty, fetch group/organs-scoped single-assay primaries, multi-assay primaries, and multi-assay components; HuBMAP uses `origin_samples_unique_mapped_organs.keyword`; SenNet uses `origin_samples.organ_hierarchy.keyword`
   - with `dataset_ids` non-empty, fetch exact consortium IDs by `hubmap_id.keyword` or `sennet_id.keyword`, expand listed multi-assay parents to their component datasets, classify the result into the same three frames, and write `dataset-id-fetch-report.csv`
4. Extract nested donor/organ values.
5. Filter out datasets that already have a dbGaP URL.
6. Handle multi-assay parents that lack component datasets (currently a SenNet-specific workaround for Visium no-probes records).
7. Build:
   - `2a` subject consent
   - `3a` subject sample mapping
   - `5a` subject phenotypes
   - `6a` sample attributes
8. Build the new-dataset UUID manifest for checksum generation.

### Outputs

Written to the configured `study_dir`:

- `2a_SubjectConsent_DS.txt`
- `3a_SSM_DS.txt`
- `5a_SubjectPhenotype_DS.txt`
- `6a_SampleAttributes_DS.txt`
- `<phs><version>-sample-uuids.tsv`
- `dataset-id-fetch-report.csv` when `dataset_ids` is configured

### Table rules

#### 2a Subject Consent

Required columns:

- `SUBJECT_ID`
- `CONSENT`
- `SEX` (`1`=Male, `2`=Female, `UNK`=Unknown)

Optional:

- `SUBJECT_SOURCE`
- `SOURCE_SUBJECT_ID`

The current code sets `CONSENT = "1"`. Confirm the study’s consent group; do not assume GRU.

#### 3a Subject Sample Mapping

Required:

- `SUBJECT_ID`
- `SAMPLE_ID`

A subject may map to multiple samples. One consortium dataset becomes one dbGaP sample.

#### 5a Subject Phenotypes

- First column `SUBJECT_ID`
- Remaining columns are phenotype variables
- Do not resubmit `SEX`
- Drop all-empty optional columns and remove them from the DD
- Honor HIPAA-safe date handling

#### 6a Sample Attributes

- First column `SAMPLE_ID`
- Required BioSample variables: `BODY_SITE`, `ANALYTE_TYPE`, `IS_TUMOR`
- `MULTIASSAY_ID` is added for multi-assay data
- Drop cancer-specific or all-empty optional columns as appropriate
- Current code sets `IS_TUMOR = "N"`; confirm the study is non-cancer

### Multi-assay rules

- Report component dataset IDs as samples when component datasets exist.
- Attach the parent multi-assay identifier through `MULTIASSAY_ID`.
- If a multi-assay parent is missing components, follow the notebook’s documented workaround and report every affected parent.
- Files may be attached to the parent rather than the component. Do not assume the sample record owns the files.

### Scope check

Step 2 is cumulative. If the study has previous versions, the patient/sample tables should include prior-version subjects and samples. The new-dataset manifest at the end must contain only new datasets intended for this submission.

### Gate

After the tables: human review, optional-column cleanup, DD comparison, and portal submission. Do not start notebook 3 until the tables are approved and the curator issues the sequence metadata template.

### Failure signatures

| Symptom | Check |
|---|---|
| Missing prior subjects | previous-dataset query; study URL field; version |
| New datasets in 2a/3a | filter for already-submitted records |
| Duplicate `SAMPLE_ID` | component/parent double reporting |
| `MULTIASSAY_ID` empty | parent/component linkage; SenNet missing-component branch |
| Donor fields missing | nested donor metadata path differs by consortium |
| Sex encoded unexpectedly | mapping in `df_sex` and the DD |

---

## 3. `3_sequence-metadata.ipynb`

### Purpose

Fill the dbGaP-issued sequence metadata spreadsheet for **new** datasets in the study-version.

This notebook is not cumulative. Datasets already submitted in previous versions are out of scope.

### Prerequisites

- subject/sample tables approved
- curator-issued sequence metadata spreadsheet exists
- checksum manifest(s) exist for HuBMAP, or the files API is available for SenNet
- consent to query protected file metadata

### Inputs

- active run config
- `sequence_workbook` (curator-issued workbook or filled/corrected copy)
- optional `non_ref_workbook` and `non_ref_sheet` for libraries absent from the consortium APIs
- HuBMAP checksum TSV shard(s) from `checksum_files`
- SenNet protected files via the search/files API
- `controlled_terms_dir/*.csv`
- protocol DOI/title mapping

### Input selection

- `sequence_workbook` is explicit in the run config when more than one workbook exists.
- Auto-detection prefers corrected, then filled, then preview, then the versioned/unversioned template.
- Non-reference input is opt-in. Its bare filename resolves against the study-version directory; `non_ref_sheet` defaults to `sample_metadata`.
- The HuBMAP checksum loader handles zero, one, or many shards from `checksum_files`.
- The UUID manifest is read from notebook 2 and is never regenerated here.
- Optional `organs` from the run config filters datasets after organ names are normalized; `df_seq`, `df_seq_datasets`, and the UUID manifest are all reduced together.

### Key steps

1. Load the active run config and confirm the printed study/version.
2. Read the `Sequence_Data` sheet from `sequence_workbook`.
3. Fetch each `sample_ID` from the entity API; also fetch ancestor organs and parents.
4. Store a checkpoint before manipulation.
5. Normalize and select consortium-specific fields.
6. Resolve the UUID used to join files:
   - HuBMAP: dataset UUID
   - SenNet: parent UUID for `Multi-Assay Split` components
7. Validate protocol URLs; join protocol titles.
8. Join HuBMAP organ names.
9. Apply the optional organ-scope guard; write excluded datasets to `sequence-organ-out-of-scope.csv`.
10. Build title/description and design description.
11. Join controlled terms:
    - `dataset_type` → `library_strategy`
    - `analyte_class` → `library_source`
    - layout mapping
    - instrument vendor → platform
    - instrument model
12. Rearrange columns to the spreadsheet contract.
13. Load and normalize files:
    - HuBMAP: checksum TSV(s)
    - SenNet: files API with `search_after` pagination
14. Extract filename, filetype, library name, read (`R1`/`R2`/`I1`/`I2`).
15. Exchange library names between dataset and file tables; construct unique `library_ID`.
16. Append optional non-reference libraries:
    - validate metadata and membership in `3a`
    - build one file record per source slot and group records by `run_key` (filename minus the `_R[123]...` suffix)
    - expand each source row with multiple runs into one library per run, copy all metadata fields to every derived row, and append the `S<number>_L<number>` run suffix to `library_ID`; keep the original ID for single-run and placeholder-only rows
    - preserve source row order and first-seen run order
    - require at most one `R1`, `R2`, `R3`, `I1`, and `I2` per derived library; fail on duplicate reads or a missing run suffix
    - sort each library's file slots by read (`R1`, `R2`, `R3`, `I1`, `I2`), using source slot as the tiebreaker
    - keep filetype-only placeholders in the wide output but not in `df_files_lib.csv`
    - prefix wide-output filenames with `SAMPLE_ID_`; `df_files_lib.csv` keeps source filenames
    - write duplicate MD5 groups to `duplicate-checksums.csv` with source and output filenames; keep both records unless the data owner removes one
17. Pivot the per-library file slots into read columns and join them onto the sequence metadata table.
18. Build destination filenames and deduplicate double-reported files.
19. Write outputs.

### Outputs

Configured `work_dir` (defaults to `study_dir`):

- filled sequence spreadsheet (often copied into the template workbook)
- `df_seq_out.csv`
- `df_seq_datasets.csv`
- `df_files.csv`
- `df_files_lib.csv`
- `missing-files.csv`
- `duplicate-checksums.csv` — duplicate MD5 groups with source and output filenames
- `sequence-organ-out-of-scope.csv` — datasets excluded by the optional `organs` config
- protocol/problem reports such as `hubmap_www_protocols.csv`

The final spreadsheet is often assembled by copying the CSV into the curator workbook; verify the exact destination filename with the user.

### Sequence metadata contract

Required per row:

- `phs_accession`
- `sample_ID`
- `library_ID` — unique per library
- `title/short description`
- `library_strategy`
- `library_source`
- `library_selection`
- `library_layout`
- `platform`
- `instrument_model`
- `design_description`
- `filetype`

File columns exist in two equivalent naming conventions:

- spreadsheet/template: `filename`, `filename.1`, `filename.2`, ...; `MD5_checksum`, `MD5_checksum.1`, ...; `filetype`, `filetype.1`, ...
- notebook CSV output: `filename_1`, `filename_2`, ...; `MD5_checksum_1`, ...; `filetype_1`, ...

The validator normalizes both. Treat `filename` as slot 1 and `filename.N` as slot N+1. The row-level `filetype` column also serves as the slot-1 filetype when a separate `filetype_1` is absent.

Rules:

- One `sample_ID` may have many libraries; `sample_ID` need not be unique.
- `library_ID` must be unique.
- Checksums must be unique per file record.
- Review `duplicate-checksums.csv`; duplicates involving API files are fatal, while non-reference-only duplicates require a documented exception.
- No gaps in the `_N` columns. If `filename_3` is empty but `filename_4` is populated, shift values left.
- Paired-end libraries normally have R1 and R2. Include I1/I2 only when present in the source data.
- `library_ID` is derived from the dataset ID plus the filename stem, and must disambiguate RNA/ATAC libraries in multi-assay datasets.
- `design_description` uses `metadata.sequencing_reagent_kit` for the sequencing kit and falls back to `metadata.library_preparation_kit` when the sequencing kit is blank. Treat instrument-family-only values such as `NovaSeq` as non-specific and use the preparation kit when available. Append `Kit` only when the value does not already contain a kit name; reject empty or doubled kit text.
- Files for multi-assay components may be associated with the parent; use the resolved UUID and report any parent/component ambiguity.

### Checks

- Every new dataset from step 2 that has sequencing files appears in the output.
- Every output row’s `sample_ID` belongs to the study-version’s new dataset set.
- No required column is null or `NaN`.
- Controlled values are valid dbGaP terms.
- `library_ID` unique; checksums unique within their file records.
- File column sets have no gaps.
- File counts reconcile: input manifest/files API → `df_files` → `df_files_lib` → R1/R2/I1/I2 joins → final rows.
- Every missing-file case is reported, not silently dropped.
- Multi-assay files are separated by assay and linked to the component dataset IDs.
- `design_description` matches the template guidance, uses the correct protocol title, and contains a non-empty reagent-kit phrase without duplicated `Kit` text.

### Gate

After the sequence metadata: provider approval, upload to the portal, and curator clearance. Do not produce the transfer list until clearance is confirmed.

### Failure signatures

| Symptom | Check |
|---|---|
| Template file not found | `sequence_workbook` in the active run config |
| Checksum shards not found | `checksum_files`/`checksum_glob` in the active run config |
| Fewer rows than expected | missing files, parent/component UUID mismatch, deduplication too aggressive |
| More rows than expected | join fan-out on non-unique `library_name` |
| Duplicate `library_ID` | multi-assay RNA/ATAC collision |
| NaN controlled field | missing controlled-term mapping |
| Protocol title missing | DOI normalization, CSV coverage |
| SenNet files missing | token, protected-file permissions, pagination |

---

## 4. `4_make-file-transfer-list.ipynb`

### Purpose

Create a two-column file transfer list: source path and destination filename for every sequence file described in the sequence metadata.

### Inputs

- `transfer_method` from the active run config
- `sequence_workbook` for the workbook branch, or `gz_files_csv` for the SenNet gz-file branch
- `source_path_prefix` and optional `sample_filter` for the workbook branch
- entity API records when file paths must be resolved from the consortium side

### Branch selection

The notebook has two mutually exclusive branches selected by `transfer_method`:

- `sequence_workbook`: read the approved workbook, resolve UUIDs from the entity API, melt all `filename`/`filename.N` slots in numeric order, add the source path prefix, and optionally filter sample IDs.
- `sennet_gz_csv`: read the SenNet gz-files CSV, derive full paths from `parent_group_name`/`parent_uuid`/`rel_path`, and ignore the workbook branch.

Every branch cell is guarded. Do not edit the branch flags by hand; set `transfer_method` in the run config.

### Key steps

1. Read the sequence metadata table or the gz-file CSV produced for the study.
2. Remove duplicates.
3. Resolve each file’s full source path.
4. Derive the destination name, normally `sample_ID` + filename.
5. Write the transfer list.

### Outputs

- `transfer_list_path` from the active run config (headerless, tab-separated)
- default: `<phs><version>_seq-file-paths.tsv`

Both columns are required: source path and destination filename. Notebook 4 refuses to overwrite an existing target unless `allow_transfer_list_overwrite` is set to `true`; enable it only after confirming the existing file is not approved. Preflight warns when the target already exists.

### Checks

- One row per unique sequence file in the approved sequence metadata.
- Destination names unique.
- Every destination name begins with the expected `sample_ID`.
- No placeholder, directory-only, or `~$` paths.
- Row count matches the sequence metadata file count, excluding intentionally omitted files with a reported reason.
- No files from previous versions or other studies.

### Gate

After the transfer list: the human performs the cluster/SRA transfer. Do not attempt the transfer.

---

## 5. `5_update-dbgap-fields.ipynb`

### Purpose

Generate the table that records dbGaP ingestion in the consortium database so the datasets are no longer reported as eligible.

### Prerequisites

- dbGaP confirms the files were loaded and valid
- BioProject accession known
- phs accession known
- SRA query export known
- BigQuery credentials configured outside the notebook

### Inputs

- `bioproject_id` in the active run config
- `phs_access_num` in the active run config, e.g. `phs000000.v3.p1`
- `GOOGLE_APPLICATION_CREDENTIALS` in the environment
- optional `GOOGLE_CLOUD_PROJECT` (defaults to the team BigQuery project)

### Key steps

1. Confirm `bioproject_id` and `phs_access_num` from the active run config.
2. Confirm `GOOGLE_APPLICATION_CREDENTIALS` is set outside the notebook.
3. Create the BigQuery client and query the SRA metadata table.
4. Parse HuBMAP/SenNet IDs from `library_name`.
5. Build the dbGaP study URL.
6. Inspect and resolve duplicate consortium IDs.
7. Drop non-output columns and rename to the consortium ID field.
8. Write the metadata URL table.

### Outputs

- `metadata_urls_path` from the active run config
- default: `<phs>_<version>_metadata_urls.tsv`, or `<phs_accession>_metadata_urls.tsv` when `phs_access_num` is set

### Checks

- Only files confirmed loaded by dbGaP are included.
- Consortium IDs are unique; duplicate handling is explicit and reported.
- The dbGaP study URL uses the correct accession.
- The output is handed to the database owner; this notebook does not update the database directly.

### Gate

Handoff to the database owner. Do not claim the database was updated.

---

## Cross-notebook consistency

| Question | Notebook 2 | Notebook 3 | Notebook 4 | Notebook 5 |
|---|---|---|---|---|
| Scope | cumulative all versions | new datasets only | files from approved new metadata | files confirmed loaded |
| Unit | subject/sample | sample/library | file | file |
| Key uniqueness | `SUBJECT_ID`, `SAMPLE_ID` | `library_ID`, checksum | destination filename | consortium ID |
| Source of files | none | checksum manifest / files API | sequence metadata | SRA export |
| Gate after | portal table submission | provider + curator approval | transfer | database handoff |

When counts disagree, first confirm scope. A cumulative-vs-new mismatch is a common false alarm.
