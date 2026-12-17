"""Load the active dbGaP run configuration for the submission notebooks.

The notebooks use one JSON file instead of editing study parameter cells. The
file can be selected with ``DBGAP_RUN_CONFIG``; otherwise
``notebooks/dbgap_run_config.json`` is used.

All relative paths in the JSON are resolved against the repository root. A bare
filename for ``sequence_workbook``, ``non_ref_workbook``, ``gz_files_csv``,
``transfer_list_path``, or ``metadata_urls_path`` is resolved against the
study-version directory.

``checksum_studies_dir`` and ``dbgap_code_dir`` are optional paths to
environment-specific helper scripts. They are normally absolute cluster paths
and are not required for notebook execution or validation.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STUDY_RE = re.compile(r"^phs\d{6}$")
VERSION_RE = re.compile(r"^v\d+$")
CONSORTIA = {"HuBMAP", "SenNet"}
DATASET_ID_PREFIXES = {"HuBMAP": "HBM", "SenNet": "SNT"}
TRANSFER_METHODS = {"sequence_workbook", "sennet_gz_csv"}
DEFAULT_CONFIG_NAME = "dbgap_run_config.json"


class ConfigError(RuntimeError):
    """Raised when a run configuration is missing or invalid."""


@dataclass(frozen=True)
class RunConfig:
    project_root: Path
    config_path: Path
    study_number: str
    version: str
    consortium: str
    group_names: tuple[str, ...]
    organs: tuple[str, ...]
    dataset_ids: tuple[str, ...]
    study_root: Path
    study_dir: Path
    work_dir: Path
    controlled_terms_dir: Path
    dd_masters_dir: Path
    checksum_studies_dir: Path | None
    dbgap_code_dir: Path | None
    sequence_workbook: Path | None
    non_ref_workbook: Path | None
    non_ref_sheet: str
    checksum_glob: str
    checksum_files: tuple[Path, ...]
    transfer_method: str
    gz_files_csv: Path | None
    transfer_list_path: Path
    allow_transfer_list_overwrite: bool
    metadata_urls_path: Path
    bioproject_id: str
    phs_access_num: str
    source_path_prefix: str
    sample_filter: tuple[str, ...]
    notes: str
    raw: dict[str, Any]


def _find_project_root(start: Path | None = None) -> Path:
    env_root = os.environ.get("DBGAP_PROJECT_ROOT", "").strip()
    if env_root:
        root = Path(env_root).expanduser().resolve()
        if not (root / "notebooks" / "dbgap_config.py").is_file():
            raise ConfigError(
                f"DBGAP_PROJECT_ROOT={root} does not contain notebooks/dbgap_config.py"
            )
        return root

    start = (start or Path.cwd()).expanduser().resolve()
    for candidate in (start, *start.parents):
        if (candidate / "notebooks" / "dbgap_config.py").is_file():
            return candidate
        if candidate.name == "notebooks" and (candidate / "dbgap_config.py").is_file():
            return candidate.parent
    raise ConfigError(
        "Could not locate the project root. Run from inside the repository or "
        "set DBGAP_PROJECT_ROOT."
    )


def _resolve_path(value: str | os.PathLike[str], base: Path) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (base / path)


def _resolve_optional_path(
    value: str | os.PathLike[str] | None,
    base: Path,
) -> Path | None:
    if value is None or not str(value).strip():
        return None
    return _resolve_path(str(value), base)


def _resolve_study_path(
    value: str | os.PathLike[str] | None,
    study_dir: Path,
    project_root: Path,
) -> Path | None:
    if value is None or not str(value).strip():
        return None
    path = Path(str(value)).expanduser()
    if path.is_absolute():
        return path
    if len(path.parts) > 1:
        return project_root / path
    return study_dir / path


def _latest(candidates: list[Path]) -> Path | None:
    return max(candidates, key=lambda path: path.stat().st_mtime) if candidates else None


def _detect_sequence_workbook(study_dir: Path, study: str, version: str) -> Path | None:
    patterns = (
        f"{study}*corrected*.xlsx",
        f"{study}*filled*.xlsx",
        f"{study}*preview*.xlsx",
        f"{study}{version}.xlsx",
        f"{study}.xlsx",
    )
    for pattern in patterns:
        candidates = [
            path
            for path in study_dir.glob(pattern)
            if path.is_file() and not path.name.startswith("~$")
        ]
        chosen = _latest(candidates)
        if chosen is not None:
            return chosen
    return None


def _config_path(project_root: Path, explicit: str | os.PathLike[str] | None) -> Path:
    value = explicit or os.environ.get("DBGAP_RUN_CONFIG", "").strip()
    if value:
        path = _resolve_path(value, project_root)
        if not path.is_file():
            raise ConfigError(f"Run configuration not found: {path}")
        return path

    candidates = (
        project_root / DEFAULT_CONFIG_NAME,
        project_root / "notebooks" / DEFAULT_CONFIG_NAME,
    )
    for path in candidates:
        if path.is_file():
            return path
    raise ConfigError(
        "No run configuration found. Expected one of: "
        + ", ".join(str(path) for path in candidates)
        + ". Set DBGAP_RUN_CONFIG to select another file."
    )


def load_run_config(
    config_path: str | os.PathLike[str] | None = None,
    project_root: str | os.PathLike[str] | None = None,
) -> RunConfig:
    root = (
        Path(project_root).expanduser().resolve()
        if project_root is not None
        else _find_project_root()
    )
    path = _config_path(root, config_path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - surface config errors clearly
        raise ConfigError(f"Could not read run configuration {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"Run configuration must be a JSON object: {path}")

    study = str(raw.get("study_number", "")).strip()
    version = str(raw.get("version", "")).strip()
    consortium = str(raw.get("consortium", "")).strip()
    if not STUDY_RE.fullmatch(study):
        raise ConfigError(f"Invalid study_number {study!r}; expected e.g. phs000000")
    if not VERSION_RE.fullmatch(version):
        raise ConfigError(f"Invalid version {version!r}; expected e.g. v1")
    if consortium not in CONSORTIA:
        raise ConfigError(
            f"Invalid consortium {consortium!r}; expected one of {sorted(CONSORTIA)}"
        )

    groups_raw = raw.get("group_names", [])
    if isinstance(groups_raw, str):
        groups_raw = [groups_raw]
    group_names = tuple(str(item).strip() for item in groups_raw if str(item).strip())

    organs_raw = raw.get("organs", [])
    if isinstance(organs_raw, str):
        organs_raw = [organs_raw]
    organs = tuple(str(item).strip() for item in organs_raw if str(item).strip())

    dataset_ids_raw = raw.get("dataset_ids", [])
    if isinstance(dataset_ids_raw, str):
        dataset_ids_raw = dataset_ids_raw.split(",")
    dataset_ids: list[str] = []
    seen_dataset_ids: set[str] = set()
    for item in dataset_ids_raw:
        value = str(item).strip().upper()
        if value and value not in seen_dataset_ids:
            dataset_ids.append(value)
            seen_dataset_ids.add(value)
    expected_prefix = DATASET_ID_PREFIXES[consortium]
    invalid_dataset_ids = [
        value for value in dataset_ids if not value.upper().startswith(expected_prefix)
    ]
    if invalid_dataset_ids:
        raise ConfigError(
            f"Invalid dataset_ids for {consortium}: {invalid_dataset_ids}; expected "
            f"{expected_prefix}... identifiers"
        )

    study_root = _resolve_path(raw.get("study_root", "studies"), root)
    study_dir = _resolve_path(
        raw.get("study_dir", study_root / study / version), root
    )
    work_dir = _resolve_path(raw.get("work_dir", study_dir), root)
    controlled_terms_dir = _resolve_path(
        raw.get("controlled_terms_dir", "notebooks/controlled-terms"), root
    )
    dd_masters_dir = _resolve_path(
        raw.get("dd_masters_dir", "notebooks/DD-masters"), root
    )
    checksum_studies_dir = _resolve_optional_path(
        raw.get("checksum_studies_dir"), root
    )
    dbgap_code_dir = _resolve_optional_path(raw.get("dbgap_code_dir"), root)

    configured_workbook = _resolve_study_path(
        raw.get("sequence_workbook"), study_dir, root
    )
    sequence_workbook = configured_workbook or _detect_sequence_workbook(
        study_dir, study, version
    )
    non_ref_workbook = _resolve_study_path(
        raw.get("non_ref_workbook"), study_dir, root
    )
    non_ref_sheet = str(raw.get("non_ref_sheet", "sample_metadata")).strip()
    if not non_ref_sheet:
        non_ref_sheet = "sample_metadata"

    checksum_glob = str(
        raw.get("checksum_glob", f"{study}{version}-seq-file-checksums*.tsv")
    )
    checksum_files = tuple(
        sorted(
            path
            for path in study_dir.glob(checksum_glob)
            if path.is_file() and not path.name.startswith("~$")
        )
    )

    transfer_method = str(raw.get("transfer_method", "sequence_workbook")).strip()
    if transfer_method not in TRANSFER_METHODS:
        raise ConfigError(
            f"Invalid transfer_method {transfer_method!r}; expected one of "
            f"{sorted(TRANSFER_METHODS)}"
        )
    gz_files_csv = _resolve_study_path(raw.get("gz_files_csv"), study_dir, root)

    configured_transfer = _resolve_study_path(
        raw.get("transfer_list_path"), study_dir, root
    )
    transfer_list_path = configured_transfer or (
        study_dir / f"{study}{version}_seq-file-paths.tsv"
    )
    allow_transfer_list_overwrite = raw.get("allow_transfer_list_overwrite", False)
    if not isinstance(allow_transfer_list_overwrite, bool):
        raise ConfigError(
            "allow_transfer_list_overwrite must be true or false, not "
            f"{allow_transfer_list_overwrite!r}"
        )

    bioproject_id = str(raw.get("bioproject_id", "")).strip()
    phs_access_num = str(raw.get("phs_access_num", "")).strip()
    configured_urls = _resolve_study_path(
        raw.get("metadata_urls_path"), study_dir, root
    )
    metadata_urls_path = configured_urls or (
        study_dir
        / (
            f"{phs_access_num}_metadata_urls.tsv"
            if phs_access_num
            else f"{study}_{version}_metadata_urls.tsv"
        )
    )

    source_path_prefix = str(raw.get("source_path_prefix", "")).strip()
    if source_path_prefix and not source_path_prefix.endswith("/"):
        source_path_prefix += "/"

    sample_filter_raw = raw.get("sample_filter", [])
    if isinstance(sample_filter_raw, str):
        sample_filter_raw = [sample_filter_raw]
    sample_filter = tuple(
        str(item).strip() for item in sample_filter_raw if str(item).strip()
    )

    return RunConfig(
        project_root=root,
        config_path=path,
        study_number=study,
        version=version,
        consortium=consortium,
        group_names=group_names,
        organs=organs,
        dataset_ids=tuple(dataset_ids),
        study_root=study_root,
        study_dir=study_dir,
        work_dir=work_dir,
        controlled_terms_dir=controlled_terms_dir,
        dd_masters_dir=dd_masters_dir,
        checksum_studies_dir=checksum_studies_dir,
        dbgap_code_dir=dbgap_code_dir,
        sequence_workbook=sequence_workbook,
        non_ref_workbook=non_ref_workbook,
        non_ref_sheet=non_ref_sheet,
        checksum_glob=checksum_glob,
        checksum_files=checksum_files,
        transfer_method=transfer_method,
        gz_files_csv=gz_files_csv,
        transfer_list_path=transfer_list_path,
        allow_transfer_list_overwrite=allow_transfer_list_overwrite,
        metadata_urls_path=metadata_urls_path,
        bioproject_id=bioproject_id,
        phs_access_num=phs_access_num,
        source_path_prefix=source_path_prefix,
        sample_filter=sample_filter,
        notes=str(raw.get("notes", "")).strip(),
        raw=raw,
    )
