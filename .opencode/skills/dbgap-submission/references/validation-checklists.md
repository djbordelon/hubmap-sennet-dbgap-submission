# Validation Checklists

Use these checks after each notebook and before handing files to a human. The validator automates the deterministic subset; the manual checks still apply.

Before execution, run the strict preflight:

```bash
python3 .opencode/skills/dbgap-submission/scripts/preflight.py \
  --config notebooks/dbgap_run_config.json --strict --root .
```

It verifies the active config, study directory, controlled terms, DD masters, workbook, checksum shards, transfer target, and absence of plaintext tokens, hardcoded study IDs, and legacy parameter cells.

After producing outputs, run:

```bash
python3 .opencode/skills/dbgap-submission/scripts/validate_study_outputs.py \
  --study phs000000 --version v2 --consortium HuBMAP --root .
```

Add `--json` for machine-readable output. Exit codes:

- `0` — no failures and no warnings
- `1` — warnings only
- `2` — at least one failure

Report each finding as `PASS`, `WARN`, or `FAIL` with the file, check, count, and action.

## Scope by stage

| Stage | Required artifacts |
|---|---|
| 1 | `hubmap_eligible.xlsx` or `sennet_eligible.xlsx` |
| 2 | `2a`, `3a`, `5a`, `6a` tables and the sample-UUID manifest |
| 3 | those tables plus a filled `Sequence_Data` sheet and working CSVs |
| 4 | stage 3 plus a file transfer list |
| 5 | the configured `metadata_urls_path` (default `<phs>_<version>_metadata_urls.tsv`) |

`--stage auto` infers the furthest stage with outputs present. If a later stage is expected by the human but missing, do not treat that as a pass; report the missing artifact.

Stage 1 does not require a study-version directory. If the eligible workbooks live in the legacy parent directory (for example `dbGaP/hubmap_eligible_*.xlsx`), pass that directory as `--root`; stage 2 and later still use the study-version directory under that root.

## General fidelity

- [ ] Every input dataset is present in the relevant output, or excluded with a reported reason and count.
- [ ] Every exclusion is traceable to a cell or code path.
- [ ] Row/entity counts before and after every merge are explained.
- [ ] No output contains another study’s identifiers.
- [ ] No output contains tokens, local absolute paths, or temporary Excel files.
- [ ] Output file names and locations match the active run config.
- [ ] The active config and printed `study_dir`/`work_dir` are the intended study-version.
- [ ] An existing transfer list was not overwritten unless `allow_transfer_list_overwrite` was deliberately enabled.

## Automated checks

The validator performs these when the files are present.

### Study-version tables

- [ ] All four tables parse as tab-separated text with a header row.
- [ ] Required key columns exist and are non-empty.
- [ ] `SUBJECT_ID` is unique in `2a` and `5a`.
- [ ] `SAMPLE_ID` is unique in `3a` and `6a`.
- [ ] Every `3a.SUBJECT_ID` exists in `2a`.
- [ ] Every `5a.SUBJECT_ID` exists in `2a`.
- [ ] Every `6a.SAMPLE_ID` appears in `3a`.
- [ ] Every table column is declared in the applicable DD.
- [ ] Required core columns are declared in the DD even when study-local DDs differ from masters.
- [ ] `SEX` uses `1`, `2`, or `UNK`.
- [ ] `SOURCE_SUBJECT_ID` and `SUBJECT_SOURCE` are both present or both absent.
- [ ] `IS_TUMOR` values are in the accepted set.
- [ ] The sample-UUID manifest is non-empty and has unique IDs.

### Sequence metadata

- [ ] A filled/corrected workbook is chosen, not the blank template.
- [ ] File columns are read with the correct convention: spreadsheet slots are `filename`, `filename.1`, ... while notebook CSVs use `filename_1`, ...; do not count the first slot twice.
- [ ] `Sequence_Data` contains filled library rows.
- [ ] Required columns exist.
- [ ] Required columns are non-empty for every filled library row.
- [ ] `design_description` contains a non-empty reagent-kit phrase; no `using the  kit.`, `using the kit.`, or `Kit kit` text.
- [ ] `library_ID` is unique.
- [ ] Non-reference source rows with multiple sequencing runs are split into separate libraries; each derived library has copied metadata and at most one `R1`, `R2`, `R3`, `I1`, and `I2`.
- [ ] Non-reference `design_description` values are reviewed for missing kit text; correct the source workbook instead of overriding the copied text in the notebook.
- [ ] Derived non-reference `library_ID` values use the `S<number>_L<number>` run suffix and do not collide with API libraries.
- [ ] Checksums are unique across file records.
- [ ] `duplicate-checksums.csv` was reviewed; API duplicates are fatal, while non-reference-only duplicates have a documented accepted exception.
- [ ] Filenames are unique across the sheet.
- [ ] No `filename_N` / `MD5_checksum_N` / `filetype_N` gaps within a row.
- [ ] Filetype-only or checksum-only slots are reported as pairing failures; only accept them with a documented exception.
- [ ] Non-reference file slots are sorted by read (`R1`, `R2`, `R3`, `I1`, `I2`); all filenames in a derived library share the same run key and destination prefix.
- [ ] Every `sample_ID` appears in `3a` (for the appropriate study-version).
- [ ] Controlled values are in the mapped vocabularies.
- [ ] Filetype values are expected.
- [ ] At least one file column is populated per library row.

### File transfer list

- [ ] The list parses as two columns.
- [ ] Source and destination are non-empty.
- [ ] Destination filenames are unique.
- [ ] No temporary or directory-only paths.
- [ ] Row count matches the number of non-empty `filename`/`filename.N` slots in the sequence metadata, after accounting for reported omissions.
- [ ] Destination basenames overlap the sequence metadata filenames.

### dbGaP metadata update

- [ ] The table has a header.
- [ ] The consortium ID column is non-empty and unique.
- [ ] The dbGaP URL column uses the correct study accession.

## Manual checks

These require judgment or external knowledge.

### Notebook 1 — eligible report

- [ ] Eligibility criteria were applied for both consortia consistently.
- [ ] Already-submitted filtering matches the consortium’s current marker field.
- [ ] Group filtering matches the requested groups.
- [ ] Counts by group, dataset type, and analyte reconcile with the sheets.
- [ ] No workbook sheet name collisions after 30-character truncation.

### Notebook 2 — subject and sample tables

- [ ] Cumulative scope is correct: previous-version subjects and samples are included, unless `dataset_ids` is configured.
- [ ] If `dataset_ids` is configured, the fetch report accounts for every requested ID and expanded component, and the previous-submission/SRA checks are confirmed skipped.
- [ ] If `organs` is configured and `dataset_ids` is empty, all new eligible queries used human-readable organ names and the correct consortium field.
- [ ] New-dataset manifest contains only datasets for this submission.
- [ ] `CONSENT` matches the study’s actual consent group, not the default `1`.
- [ ] `SEX` encoding matches the DD.
- [ ] Empty optional columns were dropped from both the table and the DD.
- [ ] `MULTIASSAY_ID` is present when the study has multi-assay data and absent from the DD when it does not.
- [ ] Cancer-specific `6a` variables were removed for non-cancer studies.
- [ ] Multi-assay parents without components are documented and intentionally handled.
- [ ] Every new dataset is represented as a sample or has a reported reason.
- [ ] The sample-UUID manifest has `_id` plus the consortium-specific dataset ID column and corresponds to the datasets whose checksums will be generated.

### Notebook 3 — sequence metadata

- [ ] Scope is new datasets only, not cumulative.
- [ ] If `organs` is configured, `sequence-organ-out-of-scope.csv` lists every excluded dataset and `df_seq`, `df_seq_datasets`, and the UUID manifest were reduced together.
- [ ] Every new dataset with sequencing files is represented.
- [ ] Multi-assay files are split by assay and linked to the correct component dataset ID.
- [ ] `library_ID` disambiguates RNA/ATAC libraries from the same tissue.
- [ ] Deduplication uses checksum and reports how many rows were removed.
- [ ] Required columns for every row are non-null.
- [ ] Categorical values are valid dbGaP terms.
- [ ] Design descriptions use the correct assay, instrument, reagent kit, and protocol.
- [ ] Protocol URLs are DOI URLs and protocol titles are correct.
- [ ] No file-column gaps.
- [ ] `missing-files.csv` was reviewed; each missing dataset has an owner and next action.
- [ ] The filled workbook was saved under the curator-requested name.

### Notebook 4 — file transfer list

- [ ] One row per file in the **approved** sequence metadata.
- [ ] Destination names are unique and match the approved metadata names.
- [ ] No files from previous versions or other studies.
- [ ] Paths are suitable for the cluster/SRA transfer process.
- [ ] Sensitive local paths are not included in reports sent outside the team.

### Notebook 5 — dbGaP field update

- [ ] Only datasets confirmed loaded by dbGaP are included.
- [ ] BioProject and phs accessions are correct.
- [ ] Duplicate consortium IDs were resolved deliberately.
- [ ] The URL points to the correct study page.
- [ ] The file is handed to the correct database owner.

## Reconciliation recipes

Use these when counts disagree.

### Dataset coverage

```python
input_ids = set(df_input_datasets[consortium_id_column])
output_ids = set(df_seq_out["sample_ID"])
print("missing from output:", sorted(input_ids - output_ids))
print("unexpected in output:", sorted(output_ids - input_ids))
```

For multi-assay, compare component IDs, not parent IDs, unless the parent is intentionally reported as a sample.

### Join cardinality

```python
before = len(df)
merged = df.merge(lookup, how="left", on=key, validate="many_to_one")
assert len(merged) == before, (before, len(merged))
```

If the join is legitimately one-to-many, use `validate="one_to_many"` and assert the expected multiplier.

### Library uniqueness

```python
dupes = df_seq_out[df_seq_out.duplicated("library_ID", keep=False)]
print(len(dupes), dupes[["sample_ID", "library_ID"]].head(20))
```

### File coverage

```python
metadata_files = set(
    df_seq_out.filter(regex=r"^filename_\d+$").stack().dropna().astype(str)
)
transfer_files = set(df_transfer.iloc[:, 1].astype(str))
print("missing from transfer:", sorted(metadata_files - transfer_files))
print("unexpected in transfer:", sorted(transfer_files - metadata_files))
```

If names differ by prefix, compare basenames.

### Column gaps

```python
for n in range(1, max_file_slot + 1):
    f = df[f"filename_{n}"]
    later = [
        df[f"filename_{m}"].notna()
        for m in range(n + 1, max_file_slot + 1)
    ]
    if f.isna().any() and any(series.any() for series in later):
        print("gap at", n)
```

## Stop conditions

Stop and ask the user when:

- the study-version or consortium is ambiguous
- required inputs are missing
- a required dbGaP value has no valid mapping
- datasets are missing from an output without an explanation
- a multi-assay parent/component relationship is inconsistent
- the only way to pass a check is to invent data
- a manual gate has not been confirmed
