#!/usr/bin/env python3
"""Check tracked files for material that must not be published."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

EXCLUDED_PATH_RE = re.compile(
    r"(?:^|/)(?:studies|docs)/"
    r"|(?:^|/)notebooks/run_configs/"
    r"|(?:^|/)notebooks/dbgap_run_config\.json$"
    r"|\.xlsx$"
    r"|\.private\.md$"
    r"|(?:^|/)archive\d+\.txt$"
    r"|(?:^|/)[^/]*-ids\.txt$"
    r"|\.bundle$"
    r"|(?:^|/)__pycache__/"
    r"|\.py[co]$"
)
TOKEN_ASSIGN_RE = re.compile(
    r"\b(?:HUBMAP_TOKEN|SENNET_TOKEN|HUBMAP_API_TOKEN|SENNET_API_TOKEN)"
    r"\s*=\s*(['\"])(?!\.\.\.|<|redacted|your-)[^'\"]{16,}\1",
    re.IGNORECASE,
)
GENERIC_SECRET_RE = re.compile(
    r"\b(?:api[_-]?key|access[_-]?token|secret)\b"
    r"\s*[:=]\s*(['\"])[A-Za-z0-9._~+/=-]{32,}\1",
    re.IGNORECASE,
)
BEARER_RE = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}")
DATASET_ID_RE = re.compile(r"\b(?:HBM|SNT)\d{3}\.[A-Z]{4}\.\d{3}\b")
STUDY_ACCESSION_RE = re.compile(r"\bphs(?!0{6})\d{6}\b")
HIVE_PATH = "/" + "hive/"
INTERNAL_PATH_RE = re.compile(
    HIVE_PATH
    + r"|hive\.psc\.edu"
    + r"|(?:^|[\s\"'=])/(?:Users|home)/[A-Za-z0-9._-]+/"
    + r"|(?:^|[\s\"'=])/(?:sc/arion|pi)/"
)
TEXT_SUFFIXES = {
    "",
    ".csv",
    ".ipynb",
    ".json",
    ".md",
    ".py",
    ".sh",
    ".toml",
    ".tsv",
    ".txt",
    ".yaml",
    ".yml",
}


def tracked_files(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z"],
        check=False,
        capture_output=True,
    )
    if result.returncode != 0:
        return sorted(
            path
            for path in root.rglob("*")
            if path.is_file() and ".git" not in path.parts
        )
    return sorted(
        root / name
        for name in result.stdout.decode("utf-8", errors="replace").split("\0")
        if name
    )


def content_findings(path: Path) -> list[str]:
    try:
        data = path.read_bytes()
    except OSError as exc:
        return [f"could not read: {exc}"]
    if b"\0" in data:
        return []
    text = data.decode("utf-8", errors="replace")
    findings: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        checks = (
            ("token-like assignment", TOKEN_ASSIGN_RE),
            ("generic secret assignment", GENERIC_SECRET_RE),
            ("bearer token literal", BEARER_RE),
            ("real-looking dataset identifier", DATASET_ID_RE),
            ("real-looking study accession", STUDY_ACCESSION_RE),
            ("internal absolute path", INTERNAL_PATH_RE),
        )
        for label, pattern in checks:
            if pattern.search(line):
                findings.append(f"{number}: {label}")
    return findings


def notebook_findings(path: Path) -> list[str]:
    try:
        notebook = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - report malformed notebooks
        return [f"invalid notebook JSON: {exc}"]
    findings: list[str] = []
    for index, cell in enumerate(notebook.get("cells", [])):
        if cell.get("cell_type") != "code":
            continue
        if cell.get("outputs"):
            findings.append(f"cell {index}: captured output")
        if cell.get("execution_count") is not None:
            findings.append(f"cell {index}: execution count")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="repository root (default: .)")
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"FAIL: repository root not found: {root}")
        return 2

    failures = 0
    files = tracked_files(root)
    print(f"Checking {len(files)} tracked file(s) under {root}")

    for path in files:
        relative = path.relative_to(root).as_posix()
        if EXCLUDED_PATH_RE.search(relative):
            print(f"FAIL {relative}: excluded file type is tracked")
            failures += 1
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        findings = content_findings(path)
        if path.suffix.lower() == ".ipynb":
            findings.extend(notebook_findings(path))
        for finding in findings:
            print(f"FAIL {relative}: {finding}")
            failures += 1

    if failures:
        print(f"\n{failures} release check failure(s). Do not publish this snapshot.")
        return 1
    print("PASS: no release blockers found in tracked files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
