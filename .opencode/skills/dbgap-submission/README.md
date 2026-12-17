# dbGaP Submission Skill

Agent-oriented operational knowledge for the HuBMAP/SenNet-to-dbGaP submission workflow in this repository.

The skill turns the five-notebook process into a repeatable runbook: establish the study/version, select a JSON run config, run preflight, execute only up to the next human gate, validate outputs, and report evidence. It captures the failure modes that matter in practice — dataset/sample identity, multi-assay parent/component linkage, non-reference libraries, checksum uniqueness, missing reads, controlled terms, and idempotency risks.

## Start here

- `SKILL.md` — operating contract, safety rules, notebook sequence, and validation expectations.
- `references/notebook-runbook.md` — per-notebook inputs, outputs, failure signatures, and gates.
- `references/data-model-and-terminology.md` — dataset, sample, library, and multi-assay semantics.
- `references/validation-checklists.md` — deterministic and manual checks by stage.
- `references/known-issues.md` — sanitized risk register and triage guidance.
- `CASE_STUDY.md` — why the workflow is structured this way and what was validated.
- `CHANGELOG.md` — documentation baselines and workflow changes.

## Quick checks

```bash
python3 scripts/preflight.py --strict
python3 scripts/validate_study_outputs.py --help
python3 scripts/check_public_release.py
```

## Safety

Tokens come from `HUBMAP_TOKEN` and `SENNET_TOKEN`; no credential belongs in a notebook or config. Study inputs, outputs, and local configs live outside source control. See [SECURITY.md](SECURITY.md).

## Related repository files

- [Repository overview](../../../README.md)
- [Example run config](../../../examples/run_config.example.json)
- [Code license](../../../LICENSE)
- [Documentation license](../../../LICENSE-docs)
