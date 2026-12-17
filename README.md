# dbGaP Submission Workflow

A reproducible Jupyter workflow for preparing HuBMAP and SenNet datasets for dbGaP submission. The repository documents the full path from eligibility search through subject/sample tables, sequence metadata, file transfer lists, and dbGaP field updates, while keeping study-specific data and credentials out of source control.

## What this demonstrates

- Translating a multi-stage submission SOP into executable, reviewable notebooks.
- Reconciling consortium dataset, sample, library, and file identities across APIs and curator workbooks.
- Handling multi-assay datasets, parent/component relationships, non-reference libraries, checksums, and missing-read evidence.
- Validating outputs with deterministic scripts plus explicit manual checklists.
- Treating credentials and study data as environment inputs, not repository content.

## Contents

- `notebooks/` — workflow notebooks 1-5, the shared Python config loader, and controlled-term CSV mappings.
- `.opencode/skills/dbgap-submission/` — the agent skill, references, validation/preflight scripts, case study, and changelog.
- `examples/run_config.example.json` — placeholder-only run configuration for the workflow.

## Workflow notebooks

1. `1_eligible-datasets-report.ipynb` — find published, protected datasets eligible for submission.
2. `2_make-subject-sample-tables.ipynb` — build subject/sample tables and the dataset UUID manifest.
3. `3_sequence-metadata.ipynb` — fill the curator-issued sequence metadata workbook.
4. `4_make-file-transfer-list.ipynb` — build the source-path/destination file transfer list.
5. `5_update-dbgap-fields.ipynb` — prepare the table used to record dbGaP ingestion.

Notebooks 2-5 are driven by a local JSON run config. The repository includes only a placeholder example; real study configs are intentionally excluded.

## Running locally

Create a local config under `notebooks/run_configs/` from the example, then select it with `DBGAP_RUN_CONFIG`. Tokens are read from the environment:

```bash
export HUBMAP_TOKEN='...'
export SENNET_TOKEN='...'
export DBGAP_RUN_CONFIG='notebooks/run_configs/<study>_<version>.json'
```

Run the read-only checks before execution:

```bash
python3 .opencode/skills/dbgap-submission/scripts/preflight.py --strict
python3 .opencode/skills/dbgap-submission/scripts/validate_study_outputs.py --help
```

Study assignment, portal uploads, provider approvals, file transfers, and database updates are human steps outside the scope of this repository.

## Intentionally excluded

The following are intentionally not tracked:

- `studies/` — generated submission tables, checkpoints, manifests, and study outputs.
- `docs/` — internal specifications and SOP documents referenced by the skill.
- `*.xlsx` — curator-issued templates, data dictionaries, eligibility reports, and Excel lock files.
- `notebooks/dbgap_run_config.json` and `notebooks/run_configs/` — local study configurations.
- `*.private.md`, `*-ids.txt`, and `archive*.txt` — private notes and study/sample identifier lists.
- Notebook outputs and execution counts — all notebooks are committed with source cells only.

## Further reading

- [Case study](.opencode/skills/dbgap-submission/CASE_STUDY.md) — design decisions, invariants, and validation approach.
- [Skill README](.opencode/skills/dbgap-submission/README.md) — runbook, references, and quick checks.

## Security

Never commit API tokens, study outputs, curator templates, or local configs. Use `HUBMAP_TOKEN` and `SENNET_TOKEN` from the environment; the notebooks fail clearly when a required token is absent. See [SECURITY.md](.opencode/skills/dbgap-submission/SECURITY.md) and run `python3 .opencode/skills/dbgap-submission/scripts/check_public_release.py` before publishing.

## License

Code and notebooks are licensed under the [MIT License](LICENSE). Documentation and narrative references are licensed under [CC BY 4.0](LICENSE-docs). Third-party templates and data are not included.
