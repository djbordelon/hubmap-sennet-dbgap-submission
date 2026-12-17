#!/usr/bin/env python3
"""Read-only preflight checks for the dbGaP submission notebooks.

Checks the active run configuration, study-version inputs, and the notebooks
for unsafe legacy patterns: plaintext tokens, hardcoded study IDs or versions,
and study parameter cells.

Exit codes: 0 = clean, 1 = warnings, 2 = blocking findings.
"""

from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

NOTEBOOK_PATTERNS = ("[1-5]_*.ipynb",)
STUDY_ID_RE = re.compile(r"\bphs\d{6}\b")
TOKEN_ASSIGN_RE = re.compile(
    r"\b(?:hubmap_token|sennet_token)\s*=\s*(['\"])([^'\"]{16,})\1"
)
BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}")
V3_XLSX_RE = re.compile(r"v3\.xlsx")
LEGACY_PATH_RE = re.compile(
    r"\{\s*study_number\s*\}\s*/\s*\{\s*version\s*\}"
    r"|f[\"'][^\"']*/\{\s*version\s*\}/"
    r"|\bphs\d{6}/v\d+\b"
)
PARAM_LITERAL_RE = re.compile(
    r"\b(?:study_number|version|consortium)\s*=\s*(['\"])(.*?)\1"
)
GROUP_LITERAL_RE = re.compile(r"\bgroup_names\s*=\s*\[(.*?)\]", re.DOTALL)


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

    def add(self, level: str, check: str, message: str, detail: str = "") -> None:
        self.findings.append(Finding(level, check, message, detail))

    def count(self, level: str) -> int:
        return sum(1 for f in self.findings if f.level == level)

    def emit(self, as_json: bool) -> None:
        if as_json:
            print(
                json.dumps(
                    {
                        "findings": [f.as_dict() for f in self.findings],
                        "summary": {
                            "pass": self.count("PASS"),
                            "warn": self.count("WARN"),
                            "fail": self.count("FAIL"),
                        },
                    },
                    indent=2,
                )
            )
            return

        print("dbGaP submission preflight")
        print("=" * 64)
        for f in self.findings:
            print(f"[{f.level}] {f.check}: {f.message}")
            if f.detail:
                for line in f.detail.splitlines():
                    print(f"    {line}")
        print("-" * 64)
        print(
            f"Summary: {self.count('PASS')} pass, "
            f"{self.count('WARN')} warn, {self.count('FAIL')} fail"
        )

    def exit_code(self) -> int:
        if self.count("FAIL"):
            return 2
        if self.count("WARN"):
            return 1
        return 0


def warn(report: Report, check: str, message: str, detail: str = "") -> None:
    report.add("WARN", check, message, detail)


def fail(report: Report, check: str, message: str, detail: str = "") -> None:
    report.add("FAIL", check, message, detail)


def ok(report: Report, check: str, message: str, detail: str = "") -> None:
    report.add("PASS", check, message, detail)


def unsafe_or_warn(
    report: Report,
    strict: bool,
    check: str,
    message: str,
    detail: str = "",
) -> None:
    if strict:
        fail(report, check, message, detail)
    else:
        warn(report, check, message, detail)


def find_notebooks(root: Path) -> list[Path]:
    candidates: list[Path] = []
    for base in (root / "notebooks", root):
        if not base.is_dir():
            continue
        for pattern in NOTEBOOK_PATTERNS:
            candidates.extend(Path(p) for p in glob.glob(str(base / pattern)))
    unique: dict[str, Path] = {}
    for path in candidates:
        if ".ipynb_checkpoints" in path.parts:
            continue
        unique[str(path.resolve())] = path.resolve()
    return sorted(unique.values(), key=lambda p: p.name)


def cell_source(cell: dict[str, Any]) -> str:
    src = cell.get("source", "")
    return "".join(src) if isinstance(src, list) else str(src)


def scan_notebooks(report: Report, notebooks: list[Path], strict: bool) -> None:
    for notebook in notebooks:
        try:
            data = json.loads(notebook.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - report any parse failure
            fail(report, "notebook-json", f"{notebook.name}: invalid JSON", str(exc))
            continue
        ok(report, "notebook-json", f"{notebook.name}: valid JSON")

        code_cells = [
            (idx, cell_source(cell))
            for idx, cell in enumerate(data.get("cells", []))
            if cell.get("cell_type") == "code"
        ]

        token_locations: list[str] = []
        bearer_locations: list[str] = []
        study_locations: dict[str, list[str]] = {}
        v3_locations: list[str] = []
        legacy_path_locations: list[str] = []
        parameter_locations: list[str] = []
        has_env_tokens = False
        has_config_loader = False
        has_config_paths = False

        for idx, src in code_cells:
            if TOKEN_ASSIGN_RE.search(src):
                token_locations.append(f"cell {idx}")
            if BEARER_RE.search(src):
                bearer_locations.append(f"cell {idx}")
            if V3_XLSX_RE.search(src):
                v3_locations.append(f"cell {idx}")
            legacy_lines = [
                line
                for line in src.splitlines()
                if LEGACY_PATH_RE.search(line)
                and not line.lstrip().startswith(("print(", "#"))
            ]
            if legacy_lines:
                legacy_path_locations.append(f"cell {idx}")

            for study_id in STUDY_ID_RE.findall(src):
                study_locations.setdefault(study_id, []).append(f"cell {idx}")

            if notebook.name[:1] in {"2", "3", "4", "5"}:
                literal_params = PARAM_LITERAL_RE.findall(src)
                literal_groups = GROUP_LITERAL_RE.search(src)
                if literal_params or (
                    literal_groups and literal_groups.group(1).strip()
                ):
                    parameter_locations.append(f"cell {idx}")

            if (
                'os.environ.get("HUBMAP_TOKEN"' in src
                and 'os.environ.get("SENNET_TOKEN"' in src
            ):
                has_env_tokens = True
            if "dbgap_config" in src:
                has_config_loader = True
            if "study_dir = cfg.study_dir" in src:
                has_config_paths = True

        if token_locations:
            unsafe_or_warn(
                report,
                strict,
                "secrets",
                f"{notebook.name}: plaintext token assignment detected (values redacted)",
                "locations: " + ", ".join(token_locations)
                + "\nRotate exposed tokens; use HUBMAP_TOKEN / SENNET_TOKEN.",
            )
        if bearer_locations:
            unsafe_or_warn(
                report,
                strict,
                "secrets",
                f"{notebook.name}: literal bearer token detected (value redacted)",
                "locations: " + ", ".join(bearer_locations),
            )
        if not token_locations and not bearer_locations:
            ok(report, "secrets", f"{notebook.name}: no literal tokens detected")
        if has_env_tokens:
            ok(report, "tokens-environment", f"{notebook.name}: tokens read from environment")

        if v3_locations:
            unsafe_or_warn(
                report,
                strict,
                "hardcoded-version",
                f"{notebook.name}: hardcoded v3 workbook reference",
                "locations: " + ", ".join(v3_locations),
            )
        if legacy_path_locations:
            unsafe_or_warn(
                report,
                strict,
                "legacy-paths",
                f"{notebook.name}: legacy study_number/version path expression",
                "locations: " + ", ".join(legacy_path_locations),
            )
        for study_id, locations in sorted(study_locations.items()):
            unsafe_or_warn(
                report,
                strict,
                "hardcoded-study",
                f"{notebook.name}: study ID {study_id} appears in code",
                "cells: " + ", ".join(locations),
            )
        if parameter_locations:
            unsafe_or_warn(
                report,
                strict,
                "legacy-parameters",
                f"{notebook.name}: literal study parameter cell(s) still present",
                "cells: " + ", ".join(parameter_locations)
                + "\nUse notebooks/dbgap_run_config.json instead.",
            )

        if notebook.name[:1] in {"2", "3", "4", "5"}:
            if has_config_loader and has_config_paths:
                ok(report, "run-config-cell", f"{notebook.name}: uses run config paths")
            else:
                unsafe_or_warn(
                    report,
                    strict,
                    "run-config-cell",
                    f"{notebook.name}: does not load dbgap_config.py paths",
                    "Add the standard run-config cell before running.",
                )


def load_config_module(root: Path) -> ModuleType | None:
    module_path = root / "notebooks" / "dbgap_config.py"
    if not module_path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("dbgap_config", module_path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def check_config(
    report: Report,
    root: Path,
    strict: bool,
    config_path: str | None,
    study: str | None,
    version: str | None,
    consortium: str | None,
) -> None:
    module = load_config_module(root)
    if module is None:
        fail(
            report,
            "run-config",
            "notebooks/dbgap_config.py not found",
            "Create the run-config module and select a JSON file first.",
        )
        return

    try:
        cfg = module.load_run_config(config_path=config_path, project_root=root)
    except Exception as exc:  # noqa: BLE001 - config errors are findings
        fail(report, "run-config", f"could not load run configuration: {exc}")
        return

    ok(report, "run-config", f"active run config: {cfg.config_path}")
    ok(
        report,
        "run-config-selected",
        f"selected study: {cfg.study_number}/{cfg.version} ({cfg.consortium})",
        "groups: " + ", ".join(cfg.group_names) if cfg.group_names else "groups: none",
    )
    if cfg.dataset_ids:
        ok(
            report,
            "dataset-id-mode",
            f"dataset IDs: {len(cfg.dataset_ids)}; group/organs and cumulative lookups skipped",
        )
    else:
        ok(report, "dataset-id-mode", "dataset IDs: none; group/organs mode")

    mismatches = []
    if study and study != cfg.study_number:
        mismatches.append(f"--study {study} != config {cfg.study_number}")
    if version and version != cfg.version:
        mismatches.append(f"--version {version} != config {cfg.version}")
    if consortium and consortium != cfg.consortium:
        mismatches.append(f"--consortium {consortium} != config {cfg.consortium}")
    if mismatches:
        unsafe_or_warn(
            report,
            strict,
            "run-config-selection",
            "command-line study selection does not match the run config",
            "\n".join(mismatches),
        )
    elif any((study, version, consortium)):
        ok(report, "run-config-selection", "command-line selection matches run config")
    else:
        ok(report, "run-config-selection", "using the active run config")

    if cfg.study_dir.is_dir():
        ok(report, "study-dir", f"study-version directory: {cfg.study_dir}")
    else:
        fail(
            report,
            "study-dir",
            f"study-version directory not found: {cfg.study_dir}",
            "Check study_number, version, and study_root in the run config.",
        )

    if cfg.controlled_terms_dir.is_dir():
        ok(report, "controlled-terms", f"controlled terms: {cfg.controlled_terms_dir}")
        expected = {
            "dataset-type_library-strategy.csv",
            "analyte-class_library-source.csv",
            "library_layout.csv",
            "instrument-vendor_platform.csv",
            "instrument_model.csv",
            "protocol-doi_title.csv",
        }
        missing = sorted(
            name for name in expected if not (cfg.controlled_terms_dir / name).exists()
        )
        if missing:
            warn(
                report,
                "controlled-terms",
                f"missing {len(missing)} expected controlled-term file(s)",
                "\n".join(missing),
            )
    else:
        fail(
            report,
            "controlled-terms",
            f"controlled-terms directory not found: {cfg.controlled_terms_dir}",
        )

    if cfg.dd_masters_dir.is_dir():
        ok(report, "dd-masters", f"DD masters: {cfg.dd_masters_dir}")
    else:
        warn(
            report,
            "dd-masters",
            f"DD-masters directory not found: {cfg.dd_masters_dir}",
            "Study-local DDs may still exist; verify the study folder.",
        )

    if cfg.sequence_workbook is None:
        warn(
            report,
            "sequence-metadata",
            "no sequence metadata workbook selected or detected",
            "Set sequence_workbook in the run config before notebooks 3-4.",
        )
    elif cfg.sequence_workbook.is_file():
        ok(report, "sequence-metadata", f"sequence metadata workbook: {cfg.sequence_workbook.name}")
    else:
        fail(
            report,
            "sequence-metadata",
            f"configured sequence workbook not found: {cfg.sequence_workbook}",
        )

    if cfg.non_ref_workbook is None:
        ok(report, "non-reference", "no optional non-reference workbook configured")
    elif cfg.non_ref_workbook.is_file():
        ok(
            report,
            "non-reference",
            f"non-reference workbook: {cfg.non_ref_workbook.name} "
            f"(sheet: {cfg.non_ref_sheet})",
        )
    else:
        fail(
            report,
            "non-reference",
            f"configured non-reference workbook not found: {cfg.non_ref_workbook}",
        )

    if cfg.consortium == "HuBMAP":
        if cfg.checksum_files:
            ok(
                report,
                "checksums",
                f"found {len(cfg.checksum_files)} checksum shard(s)",
                "\n".join(path.name for path in cfg.checksum_files),
            )
        else:
            warn(
                report,
                "checksums",
                "no checksum shard files found",
                f"Expected {cfg.checksum_glob} in {cfg.study_dir}.",
            )
    else:
        ok(report, "checksums", "SenNet: file metadata comes from the files API")

    if cfg.transfer_method == "sennet_gz_csv":
        if cfg.gz_files_csv and cfg.gz_files_csv.is_file():
            ok(report, "transfer-method", f"SenNet gz-files CSV: {cfg.gz_files_csv.name}")
        else:
            fail(
                report,
                "transfer-method",
                f"SenNet gz-files CSV not found: {cfg.gz_files_csv}",
                "Set gz_files_csv in the run config or switch transfer_method.",
            )
    else:
        if cfg.source_path_prefix:
            ok(report, "transfer-method", "sequence workbook with a source path prefix")
        else:
            warn(
                report,
                "transfer-method",
                "source_path_prefix is empty",
                "Notebook 4 needs the protected data root for this study.",
            )

    if cfg.transfer_list_path.exists():
        if cfg.allow_transfer_list_overwrite:
            warn(
                report,
                "transfer-list",
                "existing transfer list will be overwritten (allow_transfer_list_overwrite=true)",
                str(cfg.transfer_list_path),
            )
        else:
            warn(
                report,
                "transfer-list",
                "existing transfer list found; notebook 4 will refuse to overwrite it",
                str(cfg.transfer_list_path)
                + "\nSet allow_transfer_list_overwrite only after confirming it is not approved.",
            )
    else:
        ok(report, "transfer-list", f"transfer list target: {cfg.transfer_list_path}")

    uuid_manifest = cfg.study_dir / f"{cfg.study_number}{cfg.version}-sample-uuids.tsv"
    if uuid_manifest.exists():
        ok(report, "uuid-manifest", f"UUID manifest: {uuid_manifest.name}")
    else:
        warn(
            report,
            "uuid-manifest",
            f"UUID manifest missing: {uuid_manifest.name}",
            "Expected after notebook 2; required before checksum generation.",
        )

    lock_files = sorted(cfg.study_dir.glob("~$*")) if cfg.study_dir.is_dir() else []
    if lock_files:
        warn(
            report,
            "excel-lock",
            f"{len(lock_files)} Excel lock file(s) present",
            "\n".join(path.name for path in lock_files),
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", help="dbGaP study accession, e.g. phs000000")
    parser.add_argument("--version", help="study version, e.g. v2")
    parser.add_argument(
        "--consortium", choices=["HuBMAP", "SenNet"], help="consortium for the run"
    )
    parser.add_argument(
        "--config",
        help="run configuration JSON (default: $DBGAP_RUN_CONFIG or notebooks/dbgap_run_config.json)",
    )
    parser.add_argument(
        "--root",
        default=".",
        help="project root containing notebooks/ and studies/ (default: .)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="treat plaintext tokens, hardcoded IDs, and legacy parameter cells as failures",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser().resolve()
    report = Report()
    ok(report, "root", f"project root: {root}")
    if not root.is_dir():
        fail(report, "root", f"project root does not exist: {root}")
        report.emit(args.json)
        return report.exit_code()

    if bool(args.study) != bool(args.version):
        fail(
            report,
            "arguments",
            "--study and --version must be supplied together",
            "Omit both to use the run config.",
        )
    if args.study and not STUDY_ID_RE.fullmatch(args.study):
        fail(
            report,
            "arguments",
            f"invalid study accession: {args.study!r}",
            "Expected a value such as phs000000.",
        )
    if args.version and not re.fullmatch(r"v\d+", args.version):
        warn(report, "arguments", f"unexpected version format: {args.version!r}")

    notebooks = find_notebooks(root)
    if notebooks:
        ok(report, "notebooks", f"found {len(notebooks)} workflow notebook(s)")
        scan_notebooks(report, notebooks, args.strict)
    else:
        fail(
            report,
            "notebooks",
            "no workflow notebooks found",
            "Looked for [1-5]_*.ipynb under notebooks/ and the project root.",
        )

    check_config(
        report,
        root,
        args.strict,
        args.config,
        args.study,
        args.version,
        args.consortium,
    )

    report.emit(args.json)
    return report.exit_code()


if __name__ == "__main__":
    sys.exit(main())
