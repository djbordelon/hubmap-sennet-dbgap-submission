#!/usr/bin/env python3
"""Read-only validation of dbGaP submission notebook outputs.

Checks table schemas, identifier consistency, sequence metadata completeness,
library/checksum uniqueness, file-column gaps, transfer-list coverage, and the
dbGaP metadata update table.

Exit codes: 0 = clean, 1 = warnings, 2 = failures.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

try:
    import pandas as pd
except ImportError:  # pragma: no cover - environment guard
    print("ERROR: pandas is required to validate outputs.", file=sys.stderr)
    raise SystemExit(2)


TABLE_FILES = {
    "2a": "2a_SubjectConsent_DS.txt",
    "3a": "3a_SSM_DS.txt",
    "5a": "5a_SubjectPhenotype_DS.txt",
    "6a": "6a_SampleAttributes_DS.txt",
}
DD_FILES = {
    "2a": "2b_SubjectConsent_DD.xlsx",
    "3a": "3b_SSM_DD.xlsx",
    "5a": "5b_SubjectPhenotypes_DD.xlsx",
    "6a": "6b_SampleAttributes_DD.xlsx",
}
CORE_COLUMNS = {
    "2a": ["SUBJECT_ID", "CONSENT", "SEX"],
    "3a": ["SUBJECT_ID", "SAMPLE_ID"],
    "5a": ["SUBJECT_ID"],
    "6a": ["SAMPLE_ID", "BODY_SITE", "ANALYTE_TYPE", "IS_TUMOR"],
}
REQUIRED_METADATA_COLUMNS = [
    "phs_accession",
    "sample_id",
    "library_id",
    "title/short description",
    "library_strategy",
    "library_source",
    "library_selection",
    "library_layout",
    "platform",
    "instrument_model",
    "design_description",
    "filetype",
]
CONTROLLED_TERM_FILES = {
    "library_strategy": ("dataset-type_library-strategy.csv", "library_strategy"),
    "library_source": ("analyte-class_library-source.csv", "library_source"),
    "library_layout": ("library_layout.csv", "library_layout_dbgap"),
    "platform": ("instrument-vendor_platform.csv", "platform"),
    "instrument_model": ("instrument_model.csv", "instrument_model_dbgap"),
}
EXPECTED_FILETYPES = {
    "fastq",
    "fastq.gz",
    "fq",
    "fq.gz",
    "bam",
    "cram",
    "txt",
    "csv",
    "tsv",
    "h5",
    "h5ad",
    "loom",
    "mtx",
    "gz",
    "tar",
    "tif",
    "tiff",
    "ome.tif",
    "ome.tiff",
    "svs",
    "czi",
    "png",
    "jpg",
    "jpeg",
}


@dataclass
class Finding:
    level: str
    check: str
    message: str
    detail: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "level": self.level,
            "check": self.check,
            "message": self.message,
            "detail": self.detail,
        }


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    context: dict[str, Any] = field(default_factory=dict)

    def add(self, level: str, check: str, message: str, detail: str = "") -> None:
        self.findings.append(Finding(level, check, message, detail))

    def count(self, level: str) -> int:
        return sum(1 for f in self.findings if f.level == level)

    def emit(self, as_json: bool) -> None:
        summary = {
            "pass": self.count("PASS"),
            "warn": self.count("WARN"),
            "fail": self.count("FAIL"),
        }
        if as_json:
            print(
                json.dumps(
                    {
                        "context": self.context,
                        "findings": [f.as_dict() for f in self.findings],
                        "summary": summary,
                    },
                    indent=2,
                    default=str,
                )
            )
            return

        print("dbGaP submission output validation")
        print("=" * 72)
        for key, value in self.context.items():
            print(f"{key}: {value}")
        print("-" * 72)
        for f in self.findings:
            print(f"[{f.level}] {f.check}: {f.message}")
            if f.detail:
                for line in f.detail.splitlines():
                    print(f"    {line}")
        print("-" * 72)
        print(
            f"Summary: {summary['pass']} pass, {summary['warn']} warn, "
            f"{summary['fail']} fail"
        )

    def exit_code(self) -> int:
        if self.count("FAIL"):
            return 2
        if self.count("WARN"):
            return 1
        return 0


def pass_(report: Report, check: str, message: str, detail: str = "") -> None:
    report.add("PASS", check, message, detail)


def warn(report: Report, check: str, message: str, detail: str = "") -> None:
    report.add("WARN", check, message, detail)


def fail(report: Report, check: str, message: str, detail: str = "") -> None:
    report.add("FAIL", check, message, detail)


def norm(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.replace("\ufeff", "").strip()
    return "" if text.lower() in {"nan", "none", "nat"} else text


def norm_col(value: Any) -> str:
    text = norm(value)
    text = re.sub(r"\s*\([^)]*\)\s*", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def canonicalize_file_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Map both spreadsheet conventions to filename_N-style names.

    Spreadsheet templates use ``filename``, ``filename.1``, ``filename.2`` for
    slots 1, 2, 3. Notebook output CSVs use ``filename_1``, ``filename_2``.
    """

    rename: dict[str, str] = {}
    existing = set(df.columns)
    taken: set[str] = set()
    for column in df.columns:
        target = None
        if column in {"filename", "md5_checksum"}:
            target = f"{column}_1"
        else:
            match = re.fullmatch(r"(filename|md5_checksum|filetype)\.(\d+)", column)
            if match:
                target = f"{match.group(1)}_{int(match.group(2)) + 1}"
        if target and target != column and target not in existing and target not in taken:
            rename[column] = target
            taken.add(target)
    return df.rename(columns=rename) if rename else df


def read_tsv(path: Path) -> pd.DataFrame:
    df = pd.read_csv(
        path,
        sep="\t",
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )
    df.columns = [norm_col(c) for c in df.columns]
    return df.fillna("")


def non_empty(series: pd.Series) -> pd.Series:
    return series.map(norm).ne("")


def values(series: pd.Series) -> list[str]:
    return [v for v in (norm(x) for x in series) if v]


def resolve_study_dir(root: Path, study: str, version: str) -> Path | None:
    for candidate in (
        root / "studies" / study / version,
        root / study / version,
        root / "notebooks" / study / version,
    ):
        if candidate.is_dir():
            return candidate
    return None


def resolve_existing(candidates: Iterable[Path]) -> Path | None:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


@lru_cache(maxsize=None)
def workbook_library_count(path_str: str) -> int:
    path = Path(path_str)
    try:
        df = pd.read_excel(
            path,
            sheet_name="Sequence_Data",
            dtype=str,
            keep_default_na=False,
        )
    except Exception:  # noqa: BLE001
        return -1
    columns = {norm_col(c): c for c in df.columns}
    if "library_id" not in columns:
        return 0
    return int(non_empty(df[columns["library_id"]]).sum())


def find_metadata_workbook(study_dir: Path, study: str) -> Path | None:
    groups = [
        sorted(study_dir.glob(f"{study}*corrected*.xlsx")),
        sorted(study_dir.glob(f"{study}*filled*.xlsx")),
        sorted(study_dir.glob(f"{study}*preview*.xlsx")),
        sorted(study_dir.glob(f"{study}v*.xlsx")),
        sorted(study_dir.glob(f"{study}.xlsx")),
    ]
    candidates = [
        p for group in groups for p in group if not p.name.startswith("~$")
    ]
    if not candidates:
        return None
    for group in groups:
        clean = [p for p in group if not p.name.startswith("~$")]
        for path in sorted(clean, key=lambda p: p.stat().st_mtime, reverse=True):
            if workbook_library_count(str(path)) > 0:
                return path
    return max(candidates, key=lambda p: p.stat().st_mtime)


def find_transfer_list(study_dir: Path, study: str, version: str) -> Path | None:
    exact = [
        study_dir / f"{study}{version}_seq-file-paths.tsv",
        study_dir / f"{study}_{version}_seq-file-paths.tsv",
        study_dir / "sequence_file_paths.tsv",
    ]
    for path in exact:
        if path.exists():
            return path
    patterns = [
        f"{study}*seq-file-paths*.tsv",
        f"{study}*file-paths*.tsv",
        f"{study}*file*paths*.tsv",
        "*seq-file-paths*.tsv",
        "sequence_file_paths.tsv",
    ]
    found: list[Path] = []
    for pattern in patterns:
        found.extend(p for p in study_dir.glob(pattern) if not p.name.startswith("~$"))
    if not found:
        return None
    return max(set(found), key=lambda p: p.stat().st_mtime)


def find_metadata_urls(study_dir: Path, study: str) -> Path | None:
    candidates = sorted(study_dir.glob(f"{study}*metadata_urls*.tsv"))
    candidates = [p for p in candidates if not p.name.startswith("~$")]
    return candidates[-1] if candidates else None


def detect_stage(
    root: Path,
    study_dir: Path | None,
    study: str,
    version: str,
    consortium: str,
) -> int:
    if study_dir:
        if find_metadata_urls(study_dir, study):
            return 5
        if find_transfer_list(study_dir, study, version):
            return 4
        metadata = find_metadata_workbook(study_dir, study)
        if metadata and workbook_library_count(str(metadata)) > 0:
            return 3
        if (study_dir / "df_seq_out.csv").exists():
            return 3
        if any((study_dir / fname).exists() for fname in TABLE_FILES.values()):
            return 2
    prefix = "hubmap" if consortium == "HuBMAP" else "sennet"
    if list(root.glob(f"{prefix}_eligible*.xlsx")):
        return 1
    return 0


def load_controlled_terms(root: Path) -> dict[str, set[str]]:
    directory = resolve_existing(
        [root / "notebooks" / "controlled-terms", root / "controlled-terms"]
    )
    result: dict[str, set[str]] = {}
    if not directory:
        return result
    for term, (filename, target_column) in CONTROLLED_TERM_FILES.items():
        path = directory / filename
        if not path.exists():
            continue
        try:
            df = pd.read_csv(path, dtype=str, keep_default_na=False)
        except Exception:
            continue
        if target_column not in df.columns:
            continue
        result[term] = {norm(v) for v in df[target_column] if norm(v)}
    return result


def check_dd(
    report: Report,
    root: Path,
    study_dir: Path,
    key: str,
    table: pd.DataFrame,
) -> None:
    study_dd = study_dir / DD_FILES[key]
    dd_dir = resolve_existing(
        [
            root / "notebooks" / "DD-masters",
            root / "DD-masters",
            root / "DD masters",
        ]
    )
    dd_path = study_dd if study_dd.exists() else (
        (dd_dir / DD_FILES[key]) if dd_dir else None
    )
    if not dd_path or not dd_path.exists():
        warn(
            report,
            f"{key}-dd",
            f"no DD found for {key}",
            f"Expected {study_dd.name} in the study folder or in DD-masters.",
        )
        return

    try:
        dd = pd.read_excel(dd_path, dtype=str, keep_default_na=False)
    except Exception as exc:  # noqa: BLE001
        fail(report, f"{key}-dd", f"cannot read {dd_path.name}", str(exc))
        return
    if "VARNAME" not in [str(c).strip().upper() for c in dd.columns]:
        fail(report, f"{key}-dd", f"{dd_path.name}: missing VARNAME column")
        return
    dd_vars = {
        norm(v).upper()
        for column in dd.columns
        if str(column).strip().upper() == "VARNAME"
        for v in dd[column]
        if norm(v)
    }
    table_vars = {norm(c).upper() for c in table.columns if norm(c)}

    extra = sorted(table_vars - dd_vars)
    missing = sorted(dd_vars - table_vars)
    if extra:
        fail(
            report,
            f"{key}-dd",
            f"{key}: {len(extra)} table column(s) absent from {dd_path.name}",
            ", ".join(extra[:25]),
        )
    if missing:
        warn(
            report,
            f"{key}-dd",
            f"{key}: {len(missing)} DD variable(s) not present in the table",
            "Allowed only for intentionally dropped optional columns: "
            + ", ".join(missing[:25]),
        )
    if not extra and not missing:
        pass_(report, f"{key}-dd", f"{key}: table columns match {dd_path.name}")
    elif not extra:
        pass_(report, f"{key}-dd", f"{key}: no undeclared table columns")


def check_tables(report: Report, root: Path, study_dir: Path) -> dict[str, pd.DataFrame]:
    tables: dict[str, pd.DataFrame] = {}
    for key, filename in TABLE_FILES.items():
        path = study_dir / filename
        if not path.exists():
            fail(report, f"{key}-file", f"missing {filename}")
            continue
        try:
            df = read_tsv(path)
        except Exception as exc:  # noqa: BLE001
            fail(report, f"{key}-parse", f"cannot parse {filename}", str(exc))
            continue
        tables[key] = df
        pass_(report, f"{key}-file", f"{filename}: {len(df)} row(s)")

        missing = [c for c in CORE_COLUMNS[key] if c.lower() not in df.columns]
        if missing:
            fail(report, f"{key}-columns", f"{filename}: missing core columns", ", ".join(missing))
            continue
        pass_(report, f"{key}-columns", f"{filename}: core columns present")
        check_dd(report, root, study_dir, key, df)

    if "2a" in tables:
        df = tables["2a"]
        subject = df["subject_id"]
        if non_empty(subject).all():
            pass_(report, "2a-subject", "2a: SUBJECT_ID is complete")
        else:
            fail(report, "2a-subject", "2a: empty SUBJECT_ID value(s)")
        dup = subject[non_empty(subject) & subject.duplicated(keep=False)]
        if len(dup):
            fail(report, "2a-subject", f"2a: {dup.nunique()} duplicate SUBJECT_ID value(s)", ", ".join(sorted(set(dup))[:20]))
        else:
            pass_(report, "2a-subject", "2a: SUBJECT_ID is unique")
        consent = non_empty(df["consent"])
        if consent.all():
            pass_(report, "2a-consent", "2a: CONSENT is complete")
        else:
            fail(report, "2a-consent", f"2a: {int((~consent).sum())} empty CONSENT value(s)")
        sex = {norm(v).upper() for v in df["sex"]}
        invalid_sex = sorted(v for v in sex if v and v not in {"1", "2", "UNK"})
        if invalid_sex:
            fail(report, "2a-sex", "2a: unexpected SEX value(s)", ", ".join(invalid_sex))
        elif sex:
            pass_(report, "2a-sex", "2a: SEX values are valid")
        if "source_subject_id" in df.columns and "subject_source" in df.columns:
            has_source = non_empty(df["source_subject_id"])
            has_namespace = non_empty(df["subject_source"])
            mismatched = int((has_source != has_namespace).sum())
            if mismatched:
                fail(
                    report,
                    "2a-source",
                    f"2a: {mismatched} row(s) have only one of SOURCE_SUBJECT_ID/SUBJECT_SOURCE",
                )
            else:
                pass_(report, "2a-source", "2a: source ID and namespace pairing is consistent")

    if "3a" in tables:
        df = tables["3a"]
        sample = df["sample_id"]
        if non_empty(sample).all():
            pass_(report, "3a-sample", "3a: SAMPLE_ID is complete")
        else:
            fail(report, "3a-sample", "3a: empty SAMPLE_ID value(s)")
        dup = sample[non_empty(sample) & sample.duplicated(keep=False)]
        if len(dup):
            fail(report, "3a-sample", f"3a: {dup.nunique()} duplicate SAMPLE_ID value(s)", ", ".join(sorted(set(dup))[:20]))
        else:
            pass_(report, "3a-sample", "3a: SAMPLE_ID is unique")
        if "2a" in tables:
            subjects = {norm(v) for v in tables["2a"]["subject_id"] if norm(v)}
            unknown = sorted(set(values(df["subject_id"])) - subjects)
            if unknown:
                fail(report, "3a-subject", f"3a: {len(unknown)} SUBJECT_ID value(s) absent from 2a", ", ".join(unknown[:20]))
            else:
                pass_(report, "3a-subject", "3a: all subjects exist in 2a")

    if "5a" in tables:
        df = tables["5a"]
        subject = df["subject_id"]
        dup = subject[non_empty(subject) & subject.duplicated(keep=False)]
        if len(dup):
            fail(report, "5a-subject", f"5a: {dup.nunique()} duplicate SUBJECT_ID value(s)", ", ".join(sorted(set(dup))[:20]))
        else:
            pass_(report, "5a-subject", "5a: SUBJECT_ID is unique")
        if "2a" in tables:
            subjects = {norm(v) for v in tables["2a"]["subject_id"] if norm(v)}
            unknown = sorted(set(values(subject)) - subjects)
            if unknown:
                fail(report, "5a-subject", f"5a: {len(unknown)} SUBJECT_ID value(s) absent from 2a", ", ".join(unknown[:20]))
            else:
                pass_(report, "5a-subject", "5a: all subjects exist in 2a")

    if "6a" in tables:
        df = tables["6a"]
        sample = df["sample_id"]
        dup = sample[non_empty(sample) & sample.duplicated(keep=False)]
        if len(dup):
            fail(report, "6a-sample", f"6a: {dup.nunique()} duplicate SAMPLE_ID value(s)", ", ".join(sorted(set(dup))[:20]))
        else:
            pass_(report, "6a-sample", "6a: SAMPLE_ID is unique")
        tumors = {norm(v).lower() for v in df["is_tumor"]}
        invalid = sorted(v for v in tumors if v and v not in {"y", "n", "yes", "no", "1", "2", "unknown", "unk"})
        if invalid:
            fail(report, "6a-tumor", "6a: unexpected IS_TUMOR value(s)", ", ".join(invalid))
        elif tumors:
            pass_(report, "6a-tumor", "6a: IS_TUMOR values are accepted")
        if "multiassay_id" in df.columns:
            multi = non_empty(df["multiassay_id"])
            if not multi.any():
                warn(
                    report,
                    "6a-multiassay",
                    "6a: MULTIASSAY_ID column exists but is empty",
                    "Remove it from the table and DD if the study has no multi-assay data.",
                )
            else:
                pass_(report, "6a-multiassay", "6a: MULTIASSAY_ID is populated")
        if "3a" in tables:
            samples = {norm(v) for v in tables["3a"]["sample_id"] if norm(v)}
            unknown = sorted(set(values(sample)) - samples)
            missing = sorted(samples - set(values(sample)))
            if unknown:
                fail(report, "6a-sample", f"6a: {len(unknown)} SAMPLE_ID value(s) absent from 3a", ", ".join(unknown[:20]))
            if missing:
                fail(report, "6a-sample", f"6a: {len(missing)} 3a SAMPLE_ID value(s) absent from 6a", ", ".join(missing[:20]))
            if not unknown and not missing:
                pass_(report, "6a-sample", "6a: sample set matches 3a")

    return tables


def check_uuid_manifest(report: Report, study_dir: Path, study: str, version: str) -> None:
    path = study_dir / f"{study}{version}-sample-uuids.tsv"
    if not path.exists():
        fail(report, "uuid-manifest", f"missing {path.name}")
        return
    try:
        df = read_tsv(path)
    except Exception as exc:  # noqa: BLE001
        fail(report, "uuid-manifest", f"cannot parse {path.name}", str(exc))
        return
    if df.empty:
        fail(report, "uuid-manifest", f"{path.name}: no rows")
        return
    column = "_id" if "_id" in df.columns else df.columns[0]
    vals = values(df[column])
    if not vals:
        fail(report, "uuid-manifest", f"{path.name}: empty ID column")
        return
    if len(vals) != len(set(vals)):
        fail(report, "uuid-manifest", f"{path.name}: duplicate IDs", f"{len(vals) - len(set(vals))} duplicate row(s)")
    else:
        pass_(report, "uuid-manifest", f"{path.name}: {len(vals)} unique ID(s)")
    if "_id" not in df.columns:
        warn(
            report,
            "uuid-manifest",
            f"{path.name}: no _id column",
            "The checksum script expects a column named _id.",
        )


def check_sequence_metadata(
    report: Report,
    root: Path,
    study_dir: Path,
    study: str,
    version: str,
    tables: dict[str, pd.DataFrame],
) -> dict[str, Any]:
    info: dict[str, Any] = {}
    metadata_path = find_metadata_workbook(study_dir, study)
    if not metadata_path:
        fail(report, "seq-metadata", "no sequence metadata workbook found")
        return info
    info["metadata_workbook"] = str(metadata_path)
    if workbook_library_count(str(metadata_path)) <= 0:
        fail(
            report,
            "seq-metadata",
            "the selected workbook has no filled library rows",
            f"Expected a filled or corrected workbook, found {metadata_path.name}.",
        )
        return info
    pass_(report, "seq-metadata", f"workbook: {metadata_path.name}")

    try:
        df = pd.read_excel(
            metadata_path,
            sheet_name="Sequence_Data",
            dtype=str,
            keep_default_na=False,
        )
    except Exception as exc:  # noqa: BLE001
        fail(report, "seq-metadata", f"cannot read Sequence_Data from {metadata_path.name}", str(exc))
        return info

    df.columns = [norm_col(c) for c in df.columns]
    df = canonicalize_file_columns(df)
    resolved_required = {
        column: (
            column
            if column in df.columns
            else "filetype_1"
            if column == "filetype" and "filetype_1" in df.columns
            else None
        )
        for column in REQUIRED_METADATA_COLUMNS
    }
    missing_cols = [column for column, actual in resolved_required.items() if actual is None]
    if missing_cols:
        fail(report, "seq-metadata", "missing required column(s)", ", ".join(missing_cols))
        return info
    pass_(report, "seq-metadata", "required columns present")

    filled = df[non_empty(df["library_id"])]
    if filled.empty:
        fail(report, "seq-metadata", "no filled library rows (library_ID is empty)")
        return info
    info["library_rows"] = len(filled)
    pass_(report, "seq-metadata", f"{len(filled)} filled library row(s)")

    null_issues: list[str] = []
    for column, actual in resolved_required.items():
        count = int((~non_empty(filled[actual])).sum())
        if count:
            null_issues.append(f"{column}: {count}")
    if null_issues:
        fail(report, "seq-metadata-required", "required columns contain empty values", "\n".join(null_issues))
    else:
        pass_(report, "seq-metadata-required", "required columns are complete")

    accession = set(values(filled["phs_accession"]))
    bad_accession = sorted(v for v in accession if not v.startswith(study))
    if bad_accession:
        fail(report, "seq-metadata-accession", "phs_accession does not match the study", ", ".join(bad_accession))
    else:
        pass_(report, "seq-metadata-accession", f"phs_accession matches {study}")

    library_ids = values(filled["library_id"])
    dup_libs = sorted({v for v in library_ids if library_ids.count(v) > 1})
    if dup_libs:
        fail(report, "library-unique", f"{len(dup_libs)} duplicate library_ID value(s)", ", ".join(dup_libs[:20]))
    else:
        pass_(report, "library-unique", f"{len(library_ids)} library_ID value(s) are unique")

    if "3a" in tables:
        known_samples = {norm(v) for v in tables["3a"]["sample_id"] if norm(v)}
        metadata_samples = set(values(filled["sample_id"]))
        unknown = sorted(metadata_samples - known_samples)
        if unknown:
            fail(
                report,
                "seq-metadata-sample",
                f"{len(unknown)} sample_ID value(s) absent from 3a",
                ", ".join(unknown[:20]),
            )
        else:
            pass_(report, "seq-metadata-sample", "all sample_ID values exist in 3a")

    filename_cols = sorted(
        (int(m.group(1)), c)
        for c in df.columns
        if (m := re.fullmatch(r"filename_(\d+)", c))
    )
    checksum_cols = {int(m.group(1)): c for c in df.columns if (m := re.fullmatch(r"md5_checksum_(\d+)", c))}
    filetype_cols: dict[int, str] = {}
    if "filetype" in df.columns:
        filetype_cols[1] = "filetype"
    for column in df.columns:
        match = re.fullmatch(r"filetype_(\d+)", column)
        if match:
            filetype_cols.setdefault(int(match.group(1)), column)
    info["filename_columns"] = len(filename_cols)

    if not filename_cols:
        warn(report, "seq-metadata-files", "no filename_N columns found")
    else:
        file_count = 0
        gap_rows: list[str] = []
        no_file_rows: list[int] = []
        pairing_issues: list[str] = []
        all_checksums: list[str] = []
        all_filenames: list[str] = []
        all_filetypes: list[str] = []
        for index, row in filled.iterrows():
            slots = [n for n, column in filename_cols if norm(row[column])]
            for n in set(checksum_cols) - set(slots):
                if norm(row[checksum_cols[n]]):
                    pairing_issues.append(f"row {index}: MD5_checksum_{n} has no filename_{n}")
            for n in set(filetype_cols) - set(slots):
                if norm(row[filetype_cols[n]]):
                    pairing_issues.append(f"row {index}: filetype_{n} has no filename_{n}")
            if not slots:
                no_file_rows.append(index)
                continue
            file_count += len(slots)
            highest = max(slots)
            expected = set(range(1, highest + 1))
            if expected - set(slots):
                gap_rows.append(
                    f"row {index}: missing slot(s) {sorted(expected - set(slots))}"
                )
            for n in slots:
                filename = norm(row[dict(filename_cols)[n]])
                checksum_col = checksum_cols.get(n)
                filetype_col = filetype_cols.get(n)
                checksum = norm(row[checksum_col]) if checksum_col else ""
                filetype = norm(row[filetype_col]) if filetype_col else ""
                if not checksum:
                    pairing_issues.append(f"row {index}: filename_{n} has no MD5_checksum_{n}")
                if not filetype:
                    pairing_issues.append(f"row {index}: filename_{n} has no filetype_{n}")
                all_filenames.append(filename)
                all_filetypes.append(filetype.lower())
                if checksum:
                    all_checksums.append(checksum)

        info["file_count"] = file_count
        info["filenames"] = set(all_filenames)
        if no_file_rows:
            fail(
                report,
                "filename-missing",
                f"{len(no_file_rows)} filled library row(s) have no filename",
                "rows: " + ", ".join(str(r) for r in no_file_rows[:20]),
            )
        else:
            pass_(report, "filename-missing", "every filled library row has at least one filename")
        if gap_rows:
            fail(report, "filename-gaps", f"{len(gap_rows)} row(s) have file-column gaps", "\n".join(gap_rows[:20]))
        else:
            pass_(report, "filename-gaps", "no file-column gaps")
        if pairing_issues:
            fail(report, "file-pairing", f"{len(pairing_issues)} filename/checksum/filetype mismatch(es)", "\n".join(pairing_issues[:20]))
        else:
            pass_(report, "file-pairing", "filename, checksum, and filetype columns are paired")
        dup_checksums = sorted({v for v in all_checksums if all_checksums.count(v) > 1})
        if dup_checksums:
            fail(report, "checksum-unique", f"{len(dup_checksums)} duplicate checksum value(s)", ", ".join(dup_checksums[:20]))
        else:
            pass_(report, "checksum-unique", f"{len(all_checksums)} checksum value(s) are unique")
        dup_filenames = sorted({v for v in all_filenames if all_filenames.count(v) > 1})
        if dup_filenames:
            warn(report, "filename-unique", f"{len(dup_filenames)} duplicate filename value(s)", ", ".join(dup_filenames[:20]))
        else:
            pass_(report, "filename-unique", "filenames are unique")
        unknown_types = sorted({v for v in all_filetypes if v and v not in EXPECTED_FILETYPES})
        if unknown_types:
            warn(report, "filetype", "unexpected filetype value(s)", ", ".join(unknown_types))
        else:
            pass_(report, "filetype", "filetype values are expected")

    vocabularies = load_controlled_terms(root)
    if vocabularies:
        for column, allowed in vocabularies.items():
            if column not in filled.columns:
                continue
            observed = set(values(filled[column]))
            unknown = sorted(observed - allowed)
            if unknown:
                warn(
                    report,
                    "controlled-terms",
                    f"{column}: {len(unknown)} value(s) not in the controlled-term mapping",
                    ", ".join(unknown[:20]) + "\nAdd a valid mapping or escalate the metadata value.",
                )
            else:
                pass_(report, "controlled-terms", f"{column}: all values are mapped")
    else:
        warn(report, "controlled-terms", "controlled-terms files not found; vocabulary not validated")

    return info


def looks_like_header(row: list[str]) -> bool:
    text = " ".join(row).lower()
    return (
        ("full_path" in text or "file_path" in text or "source" in text)
        and ("new_name" in text or "dest" in text or "filename" in text)
    )


def check_transfer_list(
    report: Report,
    study_dir: Path,
    study: str,
    version: str,
    seq_info: dict[str, Any],
) -> None:
    path = find_transfer_list(study_dir, study, version)
    if not path:
        fail(report, "transfer-list", "no file transfer list found")
        return
    pass_(report, "transfer-list", f"transfer list: {path.name}")
    try:
        df = pd.read_csv(
            path,
            sep="\t",
            header=None,
            dtype=str,
            keep_default_na=False,
            encoding="utf-8-sig",
        ).fillna("")
    except Exception as exc:  # noqa: BLE001
        fail(report, "transfer-list", f"cannot parse {path.name}", str(exc))
        return
    if df.empty:
        fail(report, "transfer-list", f"{path.name}: no rows")
        return
    first = [norm(v) for v in df.iloc[0].tolist()]
    if looks_like_header(first):
        df = df.iloc[1:].reset_index(drop=True)
    if df.shape[1] < 2:
        fail(report, "transfer-list", f"{path.name}: expected two columns, found {df.shape[1]}")
        return
    source = df.iloc[:, 0].map(norm)
    dest = df.iloc[:, 1].map(norm)
    if (source == "").any() or (dest == "").any():
        fail(report, "transfer-list", f"{path.name}: empty source or destination", f"{int((source == '').sum())} empty source, {int((dest == '').sum())} empty destination")
    else:
        pass_(report, "transfer-list", f"{path.name}: {len(df)} row(s) with both columns")
    bad = dest[(dest == "") | dest.str.startswith("~$") | dest.str.endswith("/")]
    if len(bad):
        fail(report, "transfer-list", f"{path.name}: {len(bad)} invalid destination(s)", ", ".join(sorted(set(bad))[:20]))
    dup = dest[dest.duplicated(keep=False) & (dest != "")]
    if len(dup):
        fail(report, "transfer-list", f"{path.name}: {len(set(dup))} duplicate destination(s)", ", ".join(sorted(set(dup))[:20]))
    else:
        pass_(report, "transfer-list", f"{path.name}: destinations are unique")
    if (source.str.startswith("~") | source.str.contains(r"\$", regex=True)).any():
        warn(report, "transfer-list", f"{path.name}: source path(s) contain shell/home shortcuts")
    if (source != "").all() and not source.str.contains("/").any():
        warn(report, "transfer-list", f"{path.name}: sources appear to be basenames only")

    metadata_filenames = seq_info.get("filenames")
    if metadata_filenames:
        def matches_metadata(destination: str) -> bool:
            return any(
                destination == filename or destination.endswith(f"_{filename}")
                for filename in metadata_filenames
            )

        unmatched = sorted(d for d in set(dest) if d and not matches_metadata(d))
        if unmatched:
            warn(
                report,
                "transfer-coverage",
                f"{path.name}: {len(unmatched)} destination(s) do not match a metadata filename",
                ", ".join(unmatched[:20]),
            )
        elif len(dest) and len(unmatched) == 0:
            pass_(report, "transfer-coverage", f"{path.name}: all destinations match metadata filenames")

    expected = seq_info.get("file_count")
    if expected is not None:
        if len(df) == expected:
            pass_(report, "transfer-coverage", f"{len(df)} transfer row(s) match {expected} metadata file slot(s)")
        else:
            warn(
                report,
                "transfer-coverage",
                f"{len(df)} transfer row(s) vs {expected} metadata file slot(s)",
                "Confirm intentional omissions or deduplication before transfer.",
            )


def check_metadata_urls(report: Report, study_dir: Path, study: str) -> None:
    path = find_metadata_urls(study_dir, study)
    if not path:
        fail(report, "metadata-urls", f"no {study}_metadata_urls.tsv found")
        return
    pass_(report, "metadata-urls", f"metadata URL table: {path.name}")
    try:
        df = read_tsv(path)
    except Exception as exc:  # noqa: BLE001
        fail(report, "metadata-urls", f"cannot parse {path.name}", str(exc))
        return
    if df.empty:
        fail(report, "metadata-urls", f"{path.name}: no rows")
        return
    id_columns = [c for c in df.columns if "id" in c]
    url_columns = [c for c in df.columns if "url" in c]
    if not id_columns:
        fail(report, "metadata-urls", f"{path.name}: no ID column")
    else:
        column = id_columns[0]
        vals = values(df[column])
        if not vals:
            fail(report, "metadata-urls", f"{path.name}: empty ID column {column}")
        elif len(vals) != len(set(vals)):
            fail(report, "metadata-urls", f"{path.name}: duplicate IDs in {column}")
        else:
            pass_(report, "metadata-urls", f"{path.name}: {len(vals)} unique ID(s)")
    if not url_columns:
        fail(report, "metadata-urls", f"{path.name}: no URL column")
    else:
        column = url_columns[0]
        urls = values(df[column])
        if not urls:
            fail(report, "metadata-urls", f"{path.name}: empty URL column {column}")
        else:
            bad = [u for u in urls if "study.cgi" not in u and "dbgap" not in u.lower()]
            if bad:
                warn(report, "metadata-urls", f"{path.name}: {len(bad)} URL(s) do not look like dbGaP study URLs", ", ".join(bad[:10]))
            else:
                pass_(report, "metadata-urls", f"{path.name}: dbGaP URLs present")


def check_eligible(report: Report, root: Path, consortium: str) -> None:
    prefix = "hubmap" if consortium == "HuBMAP" else "sennet"
    candidates = sorted(root.glob(f"{prefix}_eligible*.xlsx"))
    candidates = [p for p in candidates if not p.name.startswith("~$")]
    if not candidates:
        fail(report, "eligible-report", f"no {prefix}_eligible*.xlsx found in {root}")
        return
    path = max(candidates, key=lambda p: p.stat().st_mtime)
    pass_(report, "eligible-report", f"eligible workbook: {path.name}")
    try:
        workbook = pd.ExcelFile(path)
    except Exception as exc:  # noqa: BLE001
        fail(report, "eligible-report", f"cannot read {path.name}", str(exc))
        return
    if not workbook.sheet_names:
        fail(report, "eligible-report", f"{path.name}: no sheets")
        return
    if "summary" not in [s.lower() for s in workbook.sheet_names]:
        warn(report, "eligible-report", f"{path.name}: no summary sheet")
    for sheet in workbook.sheet_names:
        try:
            df = workbook.parse(sheet, dtype=str, keep_default_na=False)
        except Exception as exc:  # noqa: BLE001
            fail(report, "eligible-report", f"{path.name} sheet {sheet}: cannot parse", str(exc))
            continue
        if df.empty:
            warn(report, "eligible-report", f"{path.name} sheet {sheet}: empty")
    pass_(report, "eligible-report", f"{len(workbook.sheet_names)} sheet(s) parsed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", help="dbGaP study accession, e.g. phs000000")
    parser.add_argument("--version", help="study version, e.g. v2")
    parser.add_argument("--consortium", choices=["HuBMAP", "SenNet"], default="HuBMAP")
    parser.add_argument(
        "--root",
        default=".",
        help="project root containing studies/ or flat study folders (default: .)",
    )
    parser.add_argument(
        "--stage",
        default="auto",
        choices=["auto", "1", "2", "3", "4", "5"],
        help="validate outputs through this stage (default: auto)",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser().resolve()
    report = Report()
    report.context = {
        "root": str(root),
        "study": args.study or "",
        "version": args.version or "",
        "consortium": args.consortium,
        "stage_requested": args.stage,
    }
    if not root.is_dir():
        fail(report, "root", f"project root does not exist: {root}")
        report.emit(args.json)
        return report.exit_code()

    study_dir = None
    if args.study and args.version:
        study_dir = resolve_study_dir(root, args.study, args.version)
        if study_dir:
            report.context["study_dir"] = str(study_dir)

    inferred = detect_stage(root, study_dir, args.study or "", args.version or "", args.consortium)
    stage = inferred if args.stage == "auto" else int(args.stage)
    report.context["stage"] = stage
    report.context["stage_inferred"] = inferred

    if stage == 0:
        fail(report, "stage", "no recognized outputs found")
        report.emit(args.json)
        return report.exit_code()

    if stage == 1:
        check_eligible(report, root, args.consortium)

    if stage >= 2:
        if not (args.study and args.version):
            fail(report, "arguments", "--study and --version are required for stage 2 and later")
            report.emit(args.json)
            return report.exit_code()
        if not study_dir:
            fail(
                report,
                "study-dir",
                f"study-version directory not found for {args.study}/{args.version}",
            )
            report.emit(args.json)
            return report.exit_code()
        tables = check_tables(report, root, study_dir)
        check_uuid_manifest(report, study_dir, args.study, args.version)
    else:
        tables = {}

    seq_info: dict[str, Any] = {}
    if stage >= 3 and study_dir and args.study and args.version:
        seq_info = check_sequence_metadata(
            report, root, study_dir, args.study, args.version, tables
        )

    if stage >= 4 and study_dir and args.study and args.version:
        check_transfer_list(report, study_dir, args.study, args.version, seq_info)

    if stage >= 5 and study_dir and args.study:
        check_metadata_urls(report, study_dir, args.study)

    if args.stage != "auto" and inferred < stage:
        warn(
            report,
            "stage",
            f"requested stage {stage}, but only stage {inferred} outputs were detected",
            "Missing artifacts were reported above if they were required.",
        )

    report.emit(args.json)
    return report.exit_code()


if __name__ == "__main__":
    sys.exit(main())
