# Known Issues and Triage

This file records the issues called out in the specification and defects observed while formalizing the workflow. Treat it as a risk register, not a license to change behavior silently.

## Severity definitions

| Level | Meaning | Action |
|---|---|---|
| Blocker | Produces wrong files or blocks a run | Stop; fix code or obtain data before continuing |
| High | Can silently corrupt counts or identity | Investigate before accepting outputs |
| Medium | Manual step, ambiguity, or maintenance burden | Report; automate only with user approval |
| Low | Cosmetic, legacy, or documentation drift | Note; fix when touching the area |

## Credentials

### Plaintext API tokens in notebooks — Resolved in source; rotation pending

Notebooks 1, 2, and 3 now read `HUBMAP_TOKEN` and `SENNET_TOKEN` from the environment. No token literals remain in the notebooks.

Risks that still apply to old notebook copies, exports, screenshots, and git history:

- tokens leak through diffs, exports, shared `.ipynb` files, and history
- an agent can accidentally echo a value while debugging

Required handling:

- rotate any token that was ever stored in a notebook
- never print, quote, log, or copy token values
- redact them in any diagnostic output
- export tokens in the shell that launches Jupyter
- do not add new credentials to any file
- run preflight with `--strict`; plaintext assignment is a failure

## Scope and identity

### Dataset vs sample vs consortium sample — High

The consortium “dataset” is the dbGaP sample. The consortium also has a “sample” entity that is not the dbGaP sample. Confusing them changes `SAMPLE_ID`, SSM, and file linkage.

Check: every dbGaP `SAMPLE_ID` is a consortium dataset ID (`HBM...` or `SNT...`), not a tissue/sample identifier.

### Cumulative step 2 vs new-only step 3 — High

Step 2 is cumulative across study versions. Step 3 covers only datasets new to the version.

Symptoms:

- previously submitted datasets appear in sequence metadata
- new datasets are missing from subject/sample tables
- counts disagree between notebooks

Check: compare the current version’s dataset set with the previous version’s outputs and with the “already submitted” API filter.

### New-dataset manifest construction — Resolved

The end-of-notebook-2 manifest now:

- concatenates single-assay primaries and multi-assay components
- uses the consortium-specific dataset ID column
- removes duplicate rows
- writes `_id` plus `sennet_id` or `hubmap_id`

Still verify uniqueness and reconcile the manifest against the new-dataset set used by step 3 before relying on it. Notebook 3 also contains a leftover manifest cell that copies `df_components` and writes `_id`; that fails for single-assay-only studies. Do not assume the last manifest written is correct.

### Multi-assay parents without components — High

Some SenNet Visium (no probes) datasets have no component datasets. The notebook contains a workaround that reports them like single-assay datasets. Other multi-assay parents should be reported through their components with `MULTIASSAY_ID`.

Check: list every multi-assay parent, its components, and which branch handled it. Report parents that fell back to the single-assay path.

## Files and libraries

### Library IDs collide in multi-assay data — High

RNAseq and ATACseq of the same tissue can produce the same filename stem in separate `RNA/` and `ATAC/` directories. `library_ID` must still be unique.

Check: duplicate `library_ID`, then inspect assay, parent/component, and source directory.

### Files attached to the parent, samples reported as components — High

For multi-assay datasets, files often belong to the parent dataset while the reported samples are the component dataset IDs.

Check: resolved UUID join, per-assay file separation, and component-to-file linkage. A file table joined on the wrong UUID can look complete while assigning files to the wrong sample.

### Duplicate file records — High

Older multi-assay datasets can report the same file more than once. Checksums are the reliable identity.

Check: duplicate checksum values, duplicate filename values, and the row count before/after deduplication. Report the number removed.

### Manifest regeneration and missing R1 — Accepted exception

The supplied sample-UUID export was a 342-row export with `_source.hubmap_id` and `_source.uuid` columns instead of the one-column `_id` manifest. It contained 171 unique samples, including one identifier absent from `3a_SSM_DS.txt`.

Resolution:

- regenerated the manifest from the HuBMAP API for the 170 datasets in `3a_SSM_DS.txt`
- wrote 170 unique `_id` rows; backup: `phs000000vN-sample-uuids.tsv.bak-YYYYMMDD-HHMMSS`
- filtered the extra identifier through `sequence_sample_filter`
- accepted one missing R1 for a paired library with observed `I1,R2`; it is the only row in `missing-reads.csv`
- resulting scope: 170 samples, 176 libraries, 426 files (175 R1, 176 R2, 63 R3, 12 I1)

`source_path_prefix` remains empty for this config, so preflight warns for notebook 4. Set it before running the transfer-list notebook.

### File-column gaps — Medium

A row may have `filename_1` and `filename_3` but no `filename_2`. The SOP requires shifting values left. The notebook does not yet automate this.

Check: per-row gaps across `filename_N`, `MD5_checksum_N`, and `filetype_N`. Report the row and slot.

### Workbook file-column loss — Resolved

Notebook 4 previously selected only `filename` and `filename.1`, silently dropping `filename.2` and later slots. It now discovers and melts every `filename`, `filename.N` column in numeric order, drops empty slots, and reports the resulting file count.

Check: compare the transfer-list row count with the number of non-empty filename slots in the approved workbook; every slot must map to one row.

### Variable checksum shard counts — Resolved

HuBMAP checksum output can be zero, one, or many files. The run config enumerates `checksum_files` from `checksum_glob`, and notebook 3 concatenates zero, one, or many shards without a fixed range or study path.

Check: confirm the shard list in preflight and verify the total row count. Do not assume nine shards.

## Hardcoded study values

### Hardcoded study IDs — Resolved by run config

Previously observed:

- notebook 3 hardcoded a study/version path in the multi-shard checksum loader
- notebook 4 hardcoded study paths and a corrected workbook name
- notebook 3 read `{study_number}v3.xlsx` regardless of version

Current state: notebooks 2-5 load `notebooks/dbgap_run_config.json` through `notebooks/dbgap_config.py`; study IDs, versions, workbooks, and paths come from the config.

Required handling:

- select or create a per-study config under `notebooks/run_configs/`
- state which config, inputs, and outputs were used
- run preflight with `--strict`; hardcoded IDs, `v3.xlsx`, and legacy path expressions are failures
- never “fix” a path by renaming a local file to match a hardcode

### Stale parameter cells — Resolved

The alternative study blocks in notebooks 2 and 3 were replaced by one run-config cell. Study templates now live in `notebooks/run_configs/`.

Check: confirm the printed `Run config:` line. If a literal `study_number = "phs..."` cell is still present, preflight reports it as a legacy parameter cell.

## Working directory and layout

### Spec tree vs notebook paths — Resolved

The run config defaults to the specification tree:

```text
studies/<phs>/<version>/
notebooks/controlled-terms/
notebooks/DD-masters/
```

Set `study_root` to `"."` for a legacy flat layout where study folders sit directly under the project root. `study_dir`, `work_dir`, and the controlled-terms/DD roots are resolved once and printed by the notebook config cell.

Required handling:

- confirm the config paths printed before execution
- verify that the workbook, DDs, controlled terms, and checksums come from the intended study-version
- do not create compatibility symlinks without approval

## Data dictionaries

### DD customization is manual — Medium

Subject/sample DDs are usually copied from `DD-masters`, but sometimes must differ:

- remove `MULTIASSAY_ID` when there are no multi-assay datasets
- remove optional columns that are empty in the data
- adjust demographic variables for the study

Current state: the operator checks this manually.

Required handling:

- compare table headers with the applicable DD
- every table column must have a DD entry
- a DD entry with no table column is usually allowed only for intentionally dropped optional variables
- when a study-local DD exists, it overrides the master for that artifact

### Master DD drift — Medium

A master DD can be newer or older than the study’s actual submission. Check which DD was submitted for the prior version before replacing it.

## Controlled terms

### Missing mappings — High

New consortium values can appear at any time. If a required field is NaN after a join, the likely cause is a missing mapping, not a bad query.

Required handling:

- inspect the source value and the CSV
- determine the valid dbGaP target value
- add a mapping only when the target is valid and the user agrees
- never invent a target or drop the row

### Vocabulary drift — Medium

The dbGaP controlled values in the CSV files may change. The sequence metadata template’s `Terms` sheet is the study-specific reference.

## Process and manual steps

### Manual gate confusion — High

The SOP contains portal uploads, provider approvals, curator waits, cluster checksum jobs, SRA transfers, and database updates. These are not notebook steps.

Required handling: stop at each gate and state what the human must do next.

### Output locations — Resolved

The run config resolves `work_dir` to the study-version directory by default. Notebook 2 DS tables, notebook 3 checkpoints, notebook 4 transfer lists, and notebook 5 metadata URLs all use configured paths.

Required handling: report every path written; do not move approved files without confirmation. Override `work_dir` only when intentionally staging checkpoints elsewhere.

### Transfer-list overwrite — Resolved by guard

Notebook 4 refuses to overwrite an existing transfer list unless `allow_transfer_list_overwrite` is `true` in the run config. Preflight reports the existing target and the blocked overwrite.

Required handling: enable the flag only after confirming the existing file is not approved; otherwise choose a new study-version/config or remove the stale file deliberately.

### Non-reference data — Supported

Non-reference libraries that are absent from the consortium APIs and from `Sequence_Data` are supported through the optional `non_ref_workbook` and `non_ref_sheet` run-config fields. Notebook 3 appends those rows after the API-derived libraries. It first expands each source row into one library per sequencing run (`run_key` = filename minus the `_R[123]...` suffix), copies the source metadata to every derived row, and appends the run suffix (`S<number>_L<number>`) to `library_ID` when a source row contains multiple runs. Single-run and placeholder-only rows keep their original `library_ID`. The notebook then sorts each derived library's file slots by read (`R1`, `R2`, `R3`, `I1`, `I2`) with source slot as the tiebreaker, prefixes wide-output filenames with `SAMPLE_ID_`, and retains filetype-only placeholders in the wide output. `df_files_lib.csv` keeps source filenames, matching the API rows.

Checks:

- non-reference `sample_ID` values must already exist in `3a`
- source `sample_ID` and `library_ID` values must be unique before splitting; derived `library_ID` values must be unique and must not overlap the API-derived rows
- each derived library must contain at most one `R1`, `R2`, `R3`, `I1`, and `I2`; a source row with multiple runs must split into separate libraries and all files in a derived library must share the same run key
- a filename must have a filetype and MD5 checksum; a filetype may remain without a filename as an explicit placeholder, which the stage 3 validator reports as a `file-pairing` failure
- duplicate checksums are fatal when any copy belongs to an API file; a duplicate confined to non-reference rows is retained and written to `duplicate-checksums.csv` for the stage 3 validator and manual review

#### Multi-assay non-reference disposition — Accepted exceptions

- expanded 30 non-reference source rows into 38 libraries (6 source rows split by run) and 91 files; final scope is 214 libraries and 517 files
- maximum file slots after splitting is 3, so the filled workbook has 3 file-slot groups
- retained 5 filetype-only placeholders for the ATAC and RNA non-reference source rows
- retained a duplicate MD5 shared by two non-reference source rows; both records stay in the output and the duplicate is reported, not dropped
- `duplicate-checksums.csv`: 2 rows for the duplicate above, including source filenames and prefixed output filenames
- stage 3 result: 41 pass, 1 warning, 3 accepted failures
- observed stage 3 findings: `filename-missing` (2 rows), `file-pairing` (5 placeholder slots), and `checksum-unique` (1 value)
- observed `missing-files.csv`: 2 rows; observed `missing-reads.csv`: 3 rows (the two blank non-reference libraries plus the accepted missing-read exception)
- non-reference source paths are not yet resolved for notebook 4; do not generate or approve a transfer list from this output until they are supplied

### Design-description kit text — Resolved

`design_description` originally interpolated `metadata.library_preparation_kit`, which is blank for ATAC datasets and some RNA datasets, producing `using the  kit`. Notebook 3 now uses `metadata.sequencing_reagent_kit` first, falls back to `metadata.library_preparation_kit`, treats instrument-family-only values such as `NovaSeq` as non-specific, and appends `Kit` only when the value does not already contain a kit name.

- Example run: corrected 65 API rows (63 ATAC plus two RNA libraries) and 20 non-reference ATAC rows.
- The non-reference corrections came from 15 `sample_metadata` source cells; the 15 RNA source descriptions were unchanged.
- One generic-`NovaSeq` source row now uses `Illumina; NovaSeq 6000 S4 Reagent Kit`.
- The five generic-`NovaSeq` RNA rows with a 10x preparation kit retain the 10x kit; one row uses `NovaSeq Kit`.
- Library, sample, file, and checksum counts did not change.

### Excel lock files — Low

Workbooks open in Excel leave `~$*.xlsx` files that are not valid zip archives. Globs must exclude them.

## Legacy and code-quality issues

- Commented-out alternatives and dead cells remain in notebooks 2 and 3. They obscure which path ran.
- Some cells mutate DataFrames in place with `drop(..., inplace=True)`, so re-running a cell can behave differently.
- Several cells write checkpoints twice or with changing columns.
- Notebook 3 contains captured error output in the file. Do not treat captured output as evidence of a successful run.
- Notebook 4’s two transfer branches are now guarded by `transfer_method`; set it in the run config instead of running both branches.

## Triage decision tree

1. Is the active run config’s study/version/consortium/group correct?
2. Are the resolved input paths and the selected workbook the intended ones?
3. Does the raw consortium record contain the value or file?
4. Does the controlled-term mapping exist?
5. Is the join key unique and of the intended cardinality?
6. Is the dataset single-assay, multi-assay parent, or component?
7. Is the row expected in this notebook’s scope (cumulative vs new-only)?
8. Is the config stale, or does preflight report a hardcoded/legacy pattern?
9. Is a manual gate being crossed?

If the answer to 3 is “no” and a required field or file is missing, this is a data issue. Report it to the user/provider; do not code around it.
