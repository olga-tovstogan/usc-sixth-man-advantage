# Repository rules

- Use only the supplied competition dataset.
- Never scrape or blend external basketball data.
- Preserve original raw files unchanged, including the source PDF and ZIP.
- Never fabricate columns, calculations, findings, or test results.
- Separate observed data, analytical inference, and recommendation.
- Keep credentials and restricted data out of Git. Do not commit raw data or source archives.
- After the initial foundation, never develop directly on `main`.
- All current analytical and dashboard work belongs on `olga-dashboard`.
- Do not merge, deploy, invite collaborators, change permissions, or modify repository access without explicit authorization.
- Every central metric and important transformation must be reproducible and tested.
- The dashboard must focus on one actionable coaching or management decision.
- Standard box-score metrics may be supporting information but cannot be the main analytical contribution.

## Development

Use the project `.venv`. Run the full pipeline, tests, Streamlit checks, and `git diff --check` before committing analytical work. Confirm the active branch and inspect staged paths. Generated processed data stays local and is recreated from the supplied archive. Never infer unsupported variables or equate observational association with causal individual impact.
