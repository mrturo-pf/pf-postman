# AGENTS.md — pf-postman

Ecosystem rules are defined once in the root
[`AGENTS.md`](https://github.com/mrturo-pf/pf-base/blob/main/AGENTS.md); this file adds
only what is specific to `pf-postman`.

## Scope

`pf-postman` owns the PF ecosystem's Postman collection and environments. It is the
single source of truth for Postman request catalogs, examples, environment URLs, and the
repository-to-Postman synchronization workflow:

- the collection for `pf-svc-reference`, `pf-svc-income`, `pf-svc-user`, and `pf-sheets`;
- `LOCAL` and `GCP` Postman environments;
- sanitized request examples and chained request scripts;
- the GitHub Actions workflows that validate, test, and synchronize these files.

Service repositories remain the source of truth for HTTP implementation and API
contracts. When an endpoint changes, update the owning service's API documentation
and then update the matching Postman request here.

## Architecture

| Path | Purpose |
| --- | --- |
| `pf-ecosystem.postman_collection.json` | The collection |
| `pf-ecosystem.postman_environment.{local,gcp}.json` | The two environments |
| `scripts/` | Coverage checker, smoke and integration runners, fixture generators |
| `.github/workflows/` | `validate.yml`, `sync-postman.yml`, `run-postman-smoke.yml`, `run-postman-integration-local.yml`, `language-check.yml` |

## Invariants

- Never commit API keys, passwords, tokens, connection strings, personal data,
  payroll data, or raw production payloads.
- API-key variables in committed JSON must remain empty strings or placeholders. Real
  values are GitHub Secrets, injected only into throwaway files during the sync
  workflow, and never printed in logs.
- Do not add Postman requests whose purpose is only to demonstrate errors; keep those
  cases in automated tests and API documentation.
- Sort every `item` array alphabetically by the item's `name`, case-insensitively,
  including top-level service folders, nested folders, subfolders, and requests.
- The `run-postman-smoke.yml` workflow may execute only the generated read-only subset.
  Mutating, destructive, provider-refresh, and job-stop requests require isolated
  fixtures and a separate explicit safety boundary.
- The `run-postman-integration-local.yml` workflow is the only automated mutation path
  and must remain loopback-only with disposable database reset cleanup. The local
  integration runner must reject non-loopback URLs, generate unique synthetic
  identifiers, and attempt cleanup in `finally`; the disposable wrapper may reset only
  the local database after creating a backup. Never run either runner against GCP,
  Neon, or production.
- Local error-contract checks may exercise expected `401/403`, `404`, and `400/422`
  responses without persisting data; do not add them to the happy-path smoke tier.
  Remote error and PDF validation checks have no automated workflow; any manual run
  requires an approved HTTPS GCP target, synthetic data, and `mode=validate` for PDF
  imports, without uploading response bodies or persisting payroll data.

## Contracts

- Keep collection requests grouped by service and synchronized with each service's
  `docs/api.md`.
- Keep the collection covered by `scripts/check-api-coverage.py`, run locally against
  read-only OpenAPI URLs; missing, stale, or duplicate mappings must be resolved or
  explicitly documented before release.
- Synchronization is one-way (`repository JSON → GitHub Actions → Postman API`). Edits
  made directly in Postman are not pulled back; export intentional UI changes and
  reconcile them here.
- Required repository secrets: `POSTMAN_API_KEY`, `POSTMAN_COLLECTION_UID`,
  `POSTMAN_ENV_UID_LOCAL`, `POSTMAN_ENV_UID_GCP`, service API keys for the environments,
  and `PF_SHEETS_API_KEY`.

## Validation

Before committing collection or environment changes:

```bash
jq empty pf-ecosystem.postman_collection.json
jq empty pf-ecosystem.postman_environment.local.json
jq empty pf-ecosystem.postman_environment.gcp.json
git diff --check
```

## Workflow

Follow the root
[contribution workflow](https://github.com/mrturo-pf/pf-base/blob/main/AGENTS.md#repository-contribution-workflow),
[shared rules](https://github.com/mrturo-pf/pf-base/blob/main/AGENTS.md#shared-rules),
and [GitHub and network operations](https://github.com/mrturo-pf/pf-base/blob/main/AGENTS.md#github-and-network-operations).
Required checks: `Documentation language`, `Postman assets validation`, and
`docs-links / Documentation links`. The
`validate.yml` workflow runs `Postman assets validation` on every pull request, without
a path filter, because a required check that does not run blocks the merge. A merge to
`main` that changes the collection, an environment, or `sync-postman.yml` triggers
`sync-postman.yml`, which re-validates and then synchronizes to Postman.

## References

- [`README.md`](README.md)
- [`docs/ci.md`](docs/ci.md), [`docs/environments.md`](docs/environments.md),
  [`docs/automation.md`](docs/automation.md), [`docs/collection.md`](docs/collection.md)
