# Postman collection — pf ecosystem

Single Postman collection covering all `pf-*` services with an HTTP surface (`pf-svc-reference`,
`pf-svc-income`, `pf-svc-user`, and `pf-sheets` — `pf-db` has no HTTP API; it is DDL/migrations only),
plus two environments (`LOCAL`, `GCP`). After a pull request merges to `main`, the workflow
syncs the repository assets to Postman. Everything lives here as plain JSON so it can be
edited like any other file in this repo (by hand or by code-puppy).

## Contribution workflow

Work on a dedicated branch and open a pull request targeting `main`. `main` is
protected: direct pushes are blocked, and the required checks (`Documentation language`,
`Postman assets validation`, and `docs-links / Documentation links`) must pass before merge. The validation check runs on
the pull request; the merge to `main` triggers the Postman synchronization workflow,
which validates again before synchronizing.

```
edit pf-ecosystem.postman_collection.json
  or pf-ecosystem.postman_environment.{local,gcp}.json
        │
        ▼
   pull request → checks → merge to main → Validate → Synchronize
        │
        ▼
   .github/workflows/sync-postman.yml
  ├─ sync-collection      → PUT .../collections/{POSTMAN_COLLECTION_UID}
  └─ sync-environments    → PUT .../environments/{POSTMAN_ENV_UID_LOCAL|GCP}
        │                    (api-key values injected from GitHub Secrets
        │                     right before the PUT -- see docs/environments.md)
        ▼
Your Postman workspace shows the update -- no manual import needed.
```

This is a **one-way sync: repo → Postman.** Edits made directly in the Postman app are
**not** pulled back automatically -- if you change something in the Postman UI (other
than an api-key value; see [`docs/environments.md`](docs/environments.md)), export it and overwrite the matching JSON file here,
or it gets clobbered on the next push.

## Quick start

1. Pick the `LOCAL` or `GCP` environment in Postman and bootstrap the user token through
   the collection's `Authentication` folder; see
   [`docs/environments.md`](docs/environments.md).
2. Before committing collection or environment changes, run the checks in
   [`AGENTS.md`](AGENTS.md#validation).
3. For first-time synchronization secrets, follow
   [`docs/environments.md#one-time-setup`](docs/environments.md#one-time-setup).

## Documentation

- [`AGENTS.md`](AGENTS.md): rules for changing the collection and workflows.
- [`docs/ci.md`](docs/ci.md): CI trigger policy, reruns, and failure triage.
- [`docs/environments.md`](docs/environments.md): `LOCAL` and `GCP` environments, OAuth
  bootstrap, and one-time setup.
- [`docs/automation.md`](docs/automation.md): endpoint coverage, Newman smoke tests,
  and local integration fixtures.
- [`docs/collection.md`](docs/collection.md): structure, ordering, request selection,
  chained requests, and async exports.
- Root [contribution workflow](https://github.com/mrturo-pf/pf-base/blob/main/AGENTS.md#repository-contribution-workflow).
