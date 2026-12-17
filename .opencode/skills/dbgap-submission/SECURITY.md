# Security Policy

## Credentials

This workflow reads API tokens from the environment:

```bash
export HUBMAP_TOKEN='...'
export SENNET_TOKEN='...'
```

Never put token values in notebooks, configs, logs, screenshots, issues, pull requests, or chat messages. If a token was ever committed, pasted into a notebook, or shared in a transcript, treat it as compromised and rotate it.

## Sensitive study material

Do not commit:

- study run configs from `notebooks/run_configs/` or `notebooks/dbgap_run_config.json`
- generated study outputs under `studies/`
- curator workbooks, data dictionaries, or eligibility spreadsheets
- `*.private.md`, `*-ids.txt`, or `archive*.txt` identifier lists
- internal specifications, SOPs, local absolute paths, or screenshots containing them

The public snapshot should contain source notebooks, skill references, examples with placeholders, and validation logic only.

## Reporting a problem

For a public repository, use the hosting provider's private security-advisory feature. Do not open a public issue that contains a credential, study identifier, sample identifier, internal path, or study output.

If a secret is exposed, rotate it first, then report the exposure with the value redacted.

## Release check

Before publishing, run:

```bash
python3 .opencode/skills/dbgap-submission/scripts/check_public_release.py
```

The check scans tracked files for token-like literals, real-looking consortium dataset IDs, private path patterns, excluded file types, and notebook outputs. It is a guardrail, not a substitute for review. Also verify that the published snapshot does not include Git history from a private working repository.
