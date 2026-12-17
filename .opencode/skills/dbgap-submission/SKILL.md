---
name: dbgap-submission
description: Use when running, modifying, troubleshooting, or validating the HuBMAP/SenNet-to-dbGaP submission notebooks (1-5), including subject/sample tables, sequence metadata, file transfer lists, controlled-term joins, multi-assay libraries, and output fidelity checks.
---

# dbGaP Submission Notebooks

## Overview

This skill formalizes the HuBMAP/SenNet → dbGaP submission workflow implemented in five Jupyter notebooks. It tells an agent how to run the notebooks for one study-version, diagnose data versus code problems, modify the notebooks safely, and verify that the output files satisfy dbGaP requirements.

The primary deliverable is the set of output files. Loading those files into dbGaP through the Submission Portal, updating the task tracker, and transferring FASTQs to SRA are human tasks.

## When to use this skill

Use it when asked to:

- run notebook 1, 2, 3, 4, or 5 for a study-version
- investigate a failed cell, unexpected row count, missing dataset, or bad join
- add or change notebook functionality
- review subject/sample tables, sequence metadata, checksum manifests, or file transfer lists
- verify that input datasets are faithfully represented in the outputs

Do not use it to design new consortia integrations or to replace the existing `hubmap-data-search` and `sennet-data-search` skills. Invoke those skills when generating or debugging ElasticSearch queries.

## Source-of-truth documents

| Document | Role |
|---|---|
| `docs/skill-specifications.md` | Authoritative scope, terminology, file organization, and current issues |
| `docs/dbGaP-Submission-SOP.md` | Human process context and where the manual gates occur |
| `docs/dbGaP-Study-Submission-Guide.html` | dbGaP schema and submission context |
| `notebooks/DD-masters/*.xlsx` | Master data dictionaries for step 2 tables |
| `notebooks/controlled-terms/*.csv` | Consortium-to-dbGaP controlled-vocabulary mappings |

Read the relevant document before changing behavior. Do not infer dbGaP rules from a single spreadsheet when a DD or the submission guide answers the question.

## Operating contract

### One run is one study-version

Before running or editing anything, establish:

- `study_number` — e.g. `phs000000`
- `version` — e.g. `v3`
- `consortium` — `HuBMAP` or `SenNet`
- `group_names` — one or more consortium group names
- `organs` — optional human-readable organ names; empty means no organ filter
- `dataset_ids` — optional explicit consortium dataset IDs; empty means normal group/organs mode

If any value is missing or ambiguous, stop and ask. Never infer the study from the most recently edited folder or from a workbook name. Notebook 1 is the exception: it reports across groups and does not use a study configuration.

### Active run configuration

Notebooks 2-5 load a single JSON run config through `notebooks/dbgap_config.py`. Do not edit study parameter cells; a run is selected by config.

- Default: `notebooks/dbgap_run_config.json`
- Per-study examples: `notebooks/run_configs/<phs>_<version>.json`
- Switch with `DBGAP_RUN_CONFIG=notebooks/run_configs/phs000000_v1.json`
- Set `DBGAP_PROJECT_ROOT` if the notebooks are launched outside the repository

The config resolves the study directory, controlled terms, DD masters, workbook, checksum shards, transfer-list target, and metadata-URL target. Confirm the printed `Run config: <phs>/<version>` line before executing cells. Notebook 4 refuses to overwrite an existing transfer list unless `allow_transfer_list_overwrite` is explicitly enabled.

Optional `checksum_studies_dir` and `dbgap_code_dir` record environment-specific helper-script locations for checksum generation and sequence metadata. They are configuration metadata, not validation dependencies, so local runs can omit them. Never hardcode these locations in notebook markdown or code.

Optional `organs` narrows new eligible-dataset queries in notebook 2 and gates dataset scope in notebook 3. Use human-readable names (`"Lung (Left)"`, `"Brain"`), not API codes. An empty list preserves full group-scoped behavior. The previous-submission reconciliation query is not organ-filtered.

Optional `dataset_ids` makes notebook 2 use an explicit dataset list as the full submission scope. IDs must match the configured consortium (`HBM...` or `SNT...`); group names and organs are ignored, multi-assay parents are expanded to their component datasets, and previous-submission/SRA reconciliation is skipped. An empty list preserves normal cumulative group/organs mode.

### Stay inside the deliverable

Produce and validate files. Do **not** perform or simulate:

- Study Config or Study Data Outline completion
- dbGaP Submission Portal uploads
- provider or curator email/approval
- task-tracker updates
- checksum generation or file transfer on the submission cluster
- SRA/Aspera file transfer
- database updates performed by the database owner

Stop and hand control back to the human at each of those gates. The SOP describes these steps as context; it is not an agent runbook.

### Secrets

The workflow notebooks now read tokens from `HUBMAP_TOKEN` and `SENNET_TOKEN`; no token values belong in notebook source. Tokens that were previously stored in notebooks should be treated as compromised and rotated.

- Never print, copy, quote, commit, or include token values in a report or diff.
- Export tokens in the shell that launches Jupyter; the notebooks fail with a clear error when the required token is absent.
- Redact token-like values when quoting notebook content (`<redacted>`).
- Do not write tokens into this skill, scripts, logs, markdown, notebooks, or output files.
- Preflight reports plaintext token assignments as failures in `--strict` mode.

### Information fidelity

Every dataset specified as input must be accounted for in the outputs. “Accounted for” means:

- present under the expected dbGaP sample ID, or
- intentionally excluded for a documented and reported reason

Never silently drop rows, deduplicate without a reported count, or let a join remove records. Every merge that changes row or entity counts must be followed by a count check and an explanation of the expected cardinality.

### Change discipline

- Edit existing notebooks in place. Do not create replacement notebooks or fork the workflow.
- Preserve cell order, existing markdown rationale, and unrelated code.
- Add or expand markdown cells that explain **why** a step exists, what assumption it encodes, and what a reviewer should check. Do not add comments that merely restate code.
- Prefer small, parameterized, idempotent changes. Keep manual conditional blocks explicit and safe.
- Do not overwrite approved files, previous-version outputs, or shared DD masters without explicit confirmation.
- After editing a notebook, verify that the file is still valid notebook JSON before running it.
- Update `CHANGELOG.md` in this skill directory whenever this skill, its references, or notebooks 1-5 change. Add the entry under `[Unreleased]` with the category, affected files/sections, and validation result; do not create a dated release section unless explicitly asked.

## Start-of-run protocol

1. **Confirm the run config.** Restate `study_number`, `version`, `consortium`, and `group_names` from the active config. Select the intended file with `DBGAP_RUN_CONFIG` if it is not `notebooks/dbgap_run_config.json`.
2. **Confirm inputs and paths.** The config resolves `studies/<phs>/<version>/`, controlled terms, DD masters, workbook, checksums, and output targets. Confirm the paths printed by the notebook config cell; do not rely on the process working directory.
3. **Run preflight.** From the project root:

   ```bash
   python3 .opencode/skills/dbgap-submission/scripts/preflight.py \
     --config notebooks/dbgap_run_config.json --strict --root .
   ```

   Preflight is read-only. Treat blocking findings as stop conditions. `--study`, `--version`, and `--consortium` are optional consistency checks against the config.
4. **Confirm tokens.** Export `HUBMAP_TOKEN` and/or `SENNET_TOKEN` in the Jupyter environment. Never paste token values into a notebook cell.
5. **Inventory inputs.** Confirm the required template, DD, checksum, prior-version, and controlled-term files exist. If an input is absent, report exactly what is missing and which notebook needs it.
6. **Confirm the gate.** Check that the human prerequisite for the notebook has happened (e.g., the sequence metadata template was issued by the curator before running notebook 3).
7. **Execute in order.** Run cells top-to-bottom. Do not execute past a manual gate.
8. **Validate outputs.** Run the validator and complete the manual checks in `references/validation-checklists.md`.
9. **Report.** State files written, counts, exclusions, warnings, and the next human gate.

## Notebook workflow

Detailed per-notebook instructions, expected inputs/outputs, and failure signatures are in `references/notebook-runbook.md`.

| Notebook | Purpose | Primary outputs | Human gate before/after |
|---|---|---|---|
| `1_eligible-datasets-report.ipynb` | Find published, protected, not-yet-submitted datasets across providers | `hubmap_eligible.xlsx`, `sennet_eligible.xlsx` | After: study assignment and Study Config |
| `2_make-subject-sample-tables.ipynb` | Build cumulative subject/sample tables and the checksum UUID manifest | `2a_SubjectConsent_DS.txt`, `3a_SSM_DS.txt`, `5a_SubjectPhenotype_DS.txt`, `6a_SampleAttributes_DS.txt`, `<phs><version>-sample-uuids.tsv` | Before: study number and Study Config. After: table review and portal submission |
| `3_sequence-metadata.ipynb` | Fill the curator-issued sequence metadata sheet for **new** datasets only | filled sequence spreadsheet, `df_seq_out.csv`, troubleshooting CSVs, `missing-files.csv` | Before: tables approved and template issued. After: provider approval and curator upload clearance |
| `4_make-file-transfer-list.ipynb` | Produce source paths and destination filenames for SRA transfer | configured `transfer_list_path` (default `<phs><version>_seq-file-paths.tsv`) | Before: curator clearance. After: human/SRA transfer |
| `5_update-dbgap-fields.ipynb` | Generate the table used to record dbGaP ingestion in the consortium database | configured `metadata_urls_path` | Before: dbGaP confirms files loaded. After: handoff to database owner |

## Execution conventions

- Do not execute a whole notebook when it spans a manual gate. Run the segment before the gate, report, and stop.
- Prefer interactive cell execution while diagnosing. Use `nbclient`/`nbconvert` only after the parameters, inputs, and gates are confirmed.
- Before re-running an expensive API section, use the checkpoint CSVs (`df_seq_datasets.csv`, `df_files.csv`, `df_files_lib.csv`, `df_seq_out.csv`) in the configured work directory if they are current.
- Record what each run wrote. Checkpoints and DS outputs default to the study-version directory through the run config.
- Do not assume a run is idempotent. Several cells append to lists or mutate DataFrames in place.
- If a notebook would write outside the configured work directory, stop and confirm the config before proceeding.

## Troubleshooting framework

### Classify the problem first

Ask whether the record from the consortium is wrong, or the code that transforms it is wrong. Evidence beats intuition:

- Query the entity API directly for the affected dataset.
- Inspect the controlled-term CSV row for the observed value.
- Compare row counts before and after each join.
- Compare the current version with the previous version’s outputs.
- Check whether the affected dataset is single-assay, a multi-assay parent, or a multi-assay component.
- Check the active run config for a stale study, version, workbook, or transfer method. Preflight flags legacy hardcoded IDs and parameter cells.

If the metadata record is missing a required value, report a data issue to the user/provider. Do not invent a mapping to make the cell pass.

### Common symptom table

| Symptom | Likely cause | First check |
|---|---|---|
| `KeyError` or missing column | API/consortium field drift, or wrong consortium branch | Inspect the entity JSON; check the `consortium ==` branch |
| Required field is NaN | Controlled-term mapping missing | Inspect the relevant CSV and the source value |
| Row count explodes after merge | Non-unique join key, especially `library_name` | Confirm the intended cardinality; join on `library_ID` where required |
| Duplicate `library_ID` | Multi-assay assay collision or filename reuse | Check RNA/ATAC directories and library-name derivation |
| Missing files | Checksum manifest incomplete, wrong shard set, or parent/component UUID mismatch | Reconcile manifest, sequence metadata, and file list counts |
| Component dataset absent | Multi-assay parent lacks components | Check `creation_action` and the missing-component handling section |
| Wrong datasets included | Step 2 cumulative vs step 3 new-only scope confusion | Compare against the previous version and the study UUID list |
| 401/403 | Missing, expired, or wrong-consortium token | Ask the user to refresh the token; never print it |
| File-not-found | Wrong run config or stale path | Check `study_root`, `study_dir`, workbook, and controlled-terms settings in the active config |
| Unexpected `~$` workbook error | Excel lock file was picked up | Exclude `~$*` files from globs |

Deeper guidance and known defects are in `references/known-issues.md`.

### Do not paper over failures

- Do not drop a failing dataset without reporting it.
- Do not edit a controlled-term mapping to a value that is not in the dbGaP vocabulary.
- Do not edit a notebook to make it run for a different study; select or create a run config instead.
- Do not add silent `try/except` blocks around joins or API calls.

## Editing notebooks

When asked to modify a notebook:

1. Locate the relevant markdown section and its code cells. Use section anchors and headings, not fixed cell indices.
2. Keep study-specific values in `notebooks/dbgap_run_config.json` or `notebooks/run_configs/`. If code hardcodes a study ID, version, or file name, replace it with a config-derived value before extending the code.
3. Use the resolved `study_dir`, `work_dir`, `controlled_terms_dir`, `sequence_workbook`, `checksum_files`, and transfer/metadata targets from the config cell. Do not scatter `../` fixes.
4. Preserve the existing behavior unless the task requires changing it. If behavior must change, state the old behavior, the new behavior, and the reason in a markdown cell.
5. Add checks next to risky transformations:
   - row/entity counts before and after a merge
   - uniqueness of `library_ID` and checksums
   - coverage of input dataset IDs in the output
   - explicit reporting of exclusions
6. Keep operator-controlled blocks explicit. Convert comments such as “run only if…” into clearly named flags or derived conditions with a safe default.
7. Validate the notebook JSON and re-read the edited cells before running.
8. Report the exact cells/sections changed and any outputs that must be regenerated.

Do not embed credentials in edited cells. Tokens come from environment variables; Google credentials come from `GOOGLE_APPLICATION_CREDENTIALS`. If an existing cell contains a literal credential, replace it with an environment lookup and tell the user rotation is advisable.

## Validation

Run the read-only validator after producing outputs:

```bash
python3 .opencode/skills/dbgap-submission/scripts/validate_study_outputs.py \
  --study phs000000 --version v2 --consortium HuBMAP --root .
```

Use `--json` for machine-readable output. `--stage auto` infers the furthest stage with outputs present; pass `--stage 1` through `--stage 5` to validate a specific handoff. The validator checks what can be checked deterministically; it does not replace review. Stage 1 does not need a study-version directory, and legacy eligible workbooks in the parent directory can be reached with `--root ..`.

Run preflight immediately before execution and keep `--strict` enabled for agent-driven runs:

```bash
python3 .opencode/skills/dbgap-submission/scripts/preflight.py \
  --config notebooks/dbgap_run_config.json --strict --root .
```

`--strict` turns plaintext tokens, hardcoded study IDs or versions, and legacy parameter cells into failures.

Complete the artifact-by-artifact manual checks in `references/validation-checklists.md`. At minimum, verify:

- input dataset coverage and every reported exclusion
- table headers against the DD masters
- required sequence-metadata columns and controlled values
- `library_ID` and checksum uniqueness
- absence of gaps in `filename_N`, `MD5_checksum_N`, and `filetype_N`
- cumulative scope for notebook 2 versus new-only scope for notebooks 3 and 4
- transfer-list rows against the sequence metadata
- output file names and locations against the spec

Report each finding as `PASS`, `WARN`, or `FAIL`, with the file, check, count, and recommended action.

## Reference index

- `references/notebook-runbook.md` — per-notebook inputs, outputs, sections, gates, and failure signatures
- `references/data-model-and-terminology.md` — dataset/sample/library/multi-assay semantics and consortium differences
- `references/validation-checklists.md` — deterministic and manual checks per artifact
- `references/known-issues.md` — spec issues plus observed notebook defects and triage guidance
- `CASE_STUDY.md` — design rationale and validation approach for the workflow
- `CHANGELOG.md` — dated history of skill and notebook changes
- `scripts/preflight.py` — read-only pre-run checks
- `scripts/validate_study_outputs.py` — read-only output validation

## Quick reference: output naming

| Artifact | Name |
|---|---|
| Eligible HuBMAP report | `hubmap_eligible.xlsx` |
| Eligible SenNet report | `sennet_eligible.xlsx` |
| Subject consent | `2a_SubjectConsent_DS.txt` |
| Subject sample mapping | `3a_SSM_DS.txt` |
| Subject phenotypes | `5a_SubjectPhenotype_DS.txt` |
| Sample attributes | `6a_SampleAttributes_DS.txt` |
| Data dictionaries | `2b_SubjectConsent_DD.xlsx`, `3b_SSM_DD.xlsx`, `5b_SubjectPhenotypes_DD.xlsx`, `6b_SampleAttributes_DD.xlsx` |
| Dataset UUID manifest | `<phs><version>-sample-uuids.tsv` |
| Sequence metadata template | `<phs>.xlsx` |
| Filled sequence metadata | `<phs>_filled.xlsx` or the curator-requested name |
| Sequence metadata working CSV | `df_seq_out.csv` |
| Missing-file report | `missing-files.csv` |
| File transfer list | configured `transfer_list_path`; default `<phs><version>_seq-file-paths.tsv` |
| dbGaP metadata update | configured `metadata_urls_path`; default `<phs>_<version>_metadata_urls.tsv` or `<phs_accession>_metadata_urls.tsv` |

All tabular DS outputs are ASCII, tab-separated, with a header row unless the SOP says otherwise.
