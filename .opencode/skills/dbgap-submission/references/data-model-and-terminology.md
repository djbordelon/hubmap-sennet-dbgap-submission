# Data Model and Terminology

## Core entities

### Study

A dbGaP study is registered under an accession such as `phs000000`. A study belongs to one consortium (HuBMAP or SenNet) and one or more group names. A run applies to exactly one study-version.

### Version

A study may have multiple versions, e.g. `phs000000v2`. Each version has a distinct set of datasets, typically adding new datasets to the previous version.

Implications:

- Subject/sample tables are **cumulative** across versions.
- Sequence metadata and file transfer lists cover **new datasets only** for the version being submitted.
- Prior-version datasets must still be discoverable through the consortium search API. The “already submitted” marker is normally a dbGaP/SRA URL field.

### Dataset vs sample

HuBMAP and SenNet call the sequencing data product a **dataset**. dbGaP calls it a **sample**.

| Consortium | dbGaP |
|---|---|
| Dataset | Sample (`SAMPLE_ID`) |
| Dataset ID (`HBM...`, `SNT...`) | `SAMPLE_ID` |
| Source/donor | Subject (`SUBJECT_ID`) |
| Consortium sample | Not the dbGaP sample; an intermediate tissue entity |

Do not confuse the consortium’s “sample” entity with dbGaP’s sample. When the spec or SOP says sample in a dbGaP context, it means a consortium dataset.

### Subject

A subject is the de-identified donor/source. The consortium may expose donor metadata at the dataset, source, or donor level depending on consortium and entity type.

- `SUBJECT_ID` should be stable across versions.
- `SOURCE_SUBJECT_ID` is the identifier used in the source system, paired with `SUBJECT_SOURCE`.
- A subject may map to many samples in the SSM.

### Library

A library is one sequencing library prepared from a sample. It is a dbGaP concept; HuBMAP and SenNet do not have a first-class library entity.

- One dataset/sample can contain multiple libraries.
- A library can span multiple files (R1, R2, I1, I2).
- `library_ID` must be unique across the sequence metadata sheet.
- A typical construction is `{consortium_dataset_id}_{filename_stem}`, where the filename stem removes read suffixes and path.
- Multi-assay datasets can produce colliding library names because RNAseq and ATACseq of the same tissue may share a stem. Use assay-identifying information or the directory context to disambiguate.

### File

A file is a FASTQ or related sequence file. Files may be associated with:

- the dataset itself (single-assay), or
- the multi-assay parent, even when the sample reported to dbGaP is a component dataset.

File identity is established by checksum. Use checksum to detect duplicate file records, especially for multi-assay datasets.

## Multi-assay data

A multi-assay dataset has a parent dataset and component datasets, each with its own assay (e.g., 10X Multiome = RNAseq + ATACseq).

Reporting rules:

- The **component dataset IDs** are the dbGaP samples.
- The parent identifier links related components through `MULTIASSAY_ID`.
- Files are often attached to the parent rather than the components.
- Files must be separated by assay before being associated with the correct component.
- Some parents lack components. The notebook has a documented workaround; report every affected parent instead of dropping it silently.

Common multi-assay types:

| Type | Components |
|---|---|
| 10X Multiome | ATACseq, RNAseq |
| SNARE-seq2 | ATACseq, RNAseq |
| Visium (no probes) | Histology, RNAseq |
| Visium (with probes) | Histology, RNAseq |

The authoritative list for a given query is in the consortium search API and in the `hubmap-data-search` / `sennet-data-search` skills. Treat this table as a starting point, not a closed list.

## Consortium differences

| Concern | HuBMAP | SenNet |
|---|---|---|
| Dataset ID field | `hubmap_id` | `sennet_id` |
| Organ | organ abbreviation plus mapped organ name | `organ_hierarchy` |
| Donor/source metadata | nested donor fields | source/donor fetched separately in some paths |
| File source | checksum TSV manifest generated on the checksum cluster | files API, including protected files |
| Multi-assay file join | dataset UUID | parent UUID for `Multi-Assay Split` components |
| Search endpoint | `search.api.hubmapconsortium.org` | `search.api.sennetconsortium.org` |
| Entity endpoint | `entity.api.hubmapconsortium.org` | `entity.api.sennetconsortium.org` |

Always confirm field names against a live entity record before changing column-selection code. Field drift is a common cause of `KeyError`.

## Controlled vocabulary mappings

The CSVs in `notebooks/controlled-terms/` map consortium values to dbGaP values. They are applied with `pandas.DataFrame.merge()`.

| File | Source field | Target field |
|---|---|---|
| `dataset-type_library-strategy.csv` | `dataset_type` | `library_strategy` |
| `analyte-class_library-source.csv` | `metadata.analyte_class` | `library_source` |
| `library_layout.csv` | `metadata.library_layout` | `library_layout` |
| `instrument-vendor_platform.csv` | `metadata.acquisition_instrument_vendor` | `platform` |
| `instrument_model.csv` | `metadata.acquisition_instrument_model` | `instrument_model` |
| `protocol-doi_title.csv` | `metadata.preparation_protocol_doi` | protocol title for `design_description` |
| `hubmap-organs.csv` | organ abbreviation | organ display name |

`design_description` reagent-kit text is built from `metadata.sequencing_reagent_kit`, falling back to `metadata.library_preparation_kit` when the sequencing kit is blank. Instrument-family-only values such as `NovaSeq` use the preparation kit when available; otherwise append `Kit` only when the value does not already contain a kit name.

File reports distinguish source and destination names: `df_files_lib.csv` keeps source filenames, `df_seq_out.csv` uses `SAMPLE_ID_`-prefixed output filenames, and `duplicate-checksums.csv` includes both as `filename` and `output_filename`.

Rules:

- Consortium values were added from observed records. New values may appear and require new rows.
- `#NOT_USED` rows document valid dbGaP target values that are not currently mapped. Do not delete them.
- Do not map a source value to an invented target value. If the target is not in the dbGaP vocabulary, escalate.
- Use exact joins. Normalize whitespace and DOI prefixes before merging.
- After a join, check for unmatched source values (NaN target) rather than dropping them.

### Vocabulary examples

Do not treat these as exhaustive. Read the CSVs for the current mapping.

- `analyte_class`: RNA → TRANSCRIPTOMIC; DNA → GENOMIC; DNA + RNA → OTHER; Nucleic acid + protein → OTHER.
- `library_layout`: paired-end/paired end → paired; single-end/single end → single.
- `platform`: Illumina → ILLUMINA; BGI Genomics → BGISEQ.
- `instrument_model`: vendor strings normalized to dbGaP model names, e.g. NovaSeq 6000 → Illumina NovaSeq 6000.
- `library_strategy`: ATACseq → ATAC-seq; RNAseq → RNA-Seq; WGS → WGS.

## Sequence metadata spreadsheet

The curator-issued workbook contains at least:

- `Instructions and Contact Info`
- `Terms`
- `Sequence_Data`

`Sequence_Data` has one row per library and file-column groups to the right for each file.

Identity and cardinality:

- `sample_ID`: consortium dataset ID; may repeat across libraries.
- `library_ID`: unique library identifier; must not repeat.
- Non-reference source rows with multiple sequencing runs are expanded into one library per run; a repeated `sample_ID` is expected, while each derived `library_ID` must be unique.
- Checksum columns: each file record should have a unique checksum.
- File columns: spreadsheet slots are `filename`, `filename.1`, ... (notebook CSVs use `filename_1`, ...); the same applies to `MD5_checksum` and `filetype`. No gaps.
- `filetype`: usually `fastq`, also `fastq.gz` or image-related values depending on the study.

Design description:

- Standard form references the assay, instrument, reagent kit, protocol title, and protocol DOI.
- Visium image rows have a different standard description.
- Protocol URLs must resolve to DOI URLs, not raw protocols.io URLs.

## File transfer list

Two columns, no header in the current notebook:

1. source path on the consortium filesystem
2. destination filename for SRA

Destination names are normally prefixed with `sample_ID` to keep files traceable to a dbGaP sample.

## Naming and scope summary

| Concept | Scope |
|---|---|
| Eligible report | consortium-wide or group-filtered, all studies |
| Subject/sample tables | cumulative for one study-version |
| Sequence metadata | new datasets for one study-version |
| File transfer list | files in that version’s approved sequence metadata |
| Metadata URL update | files confirmed loaded by dbGaP |

## Terms to avoid

- “sample” without qualification — say “consortium dataset” or “dbGaP sample”.
- “library” as a synonym for dataset — a dataset may contain several libraries.
- “submitted” without saying whether it means uploaded to dbGaP, approved by the provider, or loaded into SRA.
- “complete” when only the notebooks have run — the human gates remain.
