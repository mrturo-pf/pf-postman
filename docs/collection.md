# Collection structure and policies

Layout of the collection and the rules for selecting, chaining, and ordering requests.

## Structure

- `pf-ecosystem.postman_collection.json` — the collection itself (requests, folders per
  service, example bodies). Edit this directly.
- `pf-ecosystem.postman_environment.local.json` / `.gcp.json` — the two environments.
  Edit `*-url` values freely; `*-api-key` values are always overwritten at sync time
  (see [`environments.md`](environments.md)).

pf-sheets has no local/gcp split (one Apps Script deployment, one Web App URL) so its
two values (`pf_sheets_webapp_url`, `pf_sheets_api_key`) live as plain collection
variables instead of a third environment. `pf_sheets_webapp_url` is committed with its
real value (an Apps Script deployment URL isn't a secret by itself); `pf_sheets_api_key`
follows the same empty-in-git / injected-at-sync-time pattern as every other api-key.

### Collection ordering

Keep the collection deterministically ordered at every level: top-level service
folders, nested folders, subfolders, and requests must be sorted alphabetically by
`name`, using case-insensitive comparison. When adding or moving an item, reorder
its containing `item` array before committing so the JSON remains easy to review
and diffs do not depend on insertion history.

## Health requests

`pf-svc-reference / Health` and `pf-svc-income / Health` target direct service health and
work only in LOCAL. `pf-svc-gateway-proxy / Health` (`GET {{pf-svc-gateway-url}}/health`)
is the public keyless proxy liveness and is GCP/gateway-only. The collection pre-request
script lets it run without a token; the read-only smoke picks the right set per target.

## Workload-only requests

`pf-ops-billing / Send daily cloud cost report` (`POST {{pf-svc-gateway-url}}/billing/reports/daily`)
is GCP/gateway-only and workload-only: it sends `{{pf-ops-billing-workload-token}}` and the
pre-request script skips the user-token refresh for it. It sends a real email and is rate
limited, so it is a POST that the read-only smoke never runs. Its error responses live in
the `pf-ops-billing` `docs/api.md`, not in this collection.

## Request selection policy

The committed Postman collection is an **operational contract catalog**, not a
negative-test or regression-test suite. Every request should represent a real
operation that a user or integration may intentionally perform.

Include:

- supported happy-path operations;
- supported modes that are useful in normal workflows, such as
  `mode="validate"` when validation-before-commit is an actual product
  capability;
- chained operational workflows, such as PDF preview followed by JSON import;
- CRUD operations for real resources;
- documented request/response examples using variables or clearly synthetic
  values where the operation is still intended to be executed.

Do not add requests whose primary purpose is to demonstrate failure or prove a
regression, including:

- natural-key conflicts;
- `404`, `409`, or `422` demonstrations;
- rollback-only scenarios;
- invalid or unresolved payloads;
- duplicate requests that differ only by a validation/error expectation;
- fake IDs or incomplete bodies that cannot represent an intentional operation.

Those cases belong in automated unit/integration tests and in the service's
API documentation when they define the public error contract. A request may
mention expected error statuses in its description when that information helps
explain the real operation, but the collection should not contain a standalone
request solely to trigger that error.

Before adding a request, ask: **would a real consumer intentionally send this
request to perform a supported operation, or is it only a test fixture?** If it
is only a fixture, keep it in tests instead.


Just edit the JSON by hand, or ask code-puppy to add it (e.g. "add a POST to
/payroll/import/json under the pf-svc-income folder, with this example body"). Keep requests
grouped in a top-level folder per service (`pf-svc-reference`, `pf-svc-income`, `pf-sheets`),
matching each service's `docs/api.md`, so this collection never drifts further from
reality than those docs do.

## Chained requests (pf-svc-income: preview → import)

`Payroll/Preview/Preview a PDF payslip` and `Payroll/Import/Import
JSON (from last Preview)` requests are wired together with Postman scripts so you
never have to copy/paste a preview response by hand:

1. Run **Preview a PDF payslip** with one or more PDFs attached under the `files`
   form-data key. Its **Tests** script stashes the raw response array into the
   collection variable `last_pdf_preview_response`.
2. Run **Import JSON (from last Preview)**. Its **Pre-request Script** reads that
   variable, wraps it as `{ "mode": <import_json_mode>, "periods": [...] }`, and overwrites the
   request's raw JSON body with it before sending -- no manual editing needed.

`last_pdf_preview_response` is declared (empty) as a top-level collection variable
purely so it shows up in the Postman UI's variable list; never edit it by hand, and
never commit a real value into it (it's request/response scratch space, not config).

The request's `mode` comes from a second collection variable, `import_json_mode`,
committed with the value `"validate"`. To persist a chained import, set
`import_json_mode` to `"commit"` in the collection's variable list (Postman UI, or the
request-level/environment override) -- no script editing required. The default stays
`"validate"` on purpose: a chained import must never silently persist real payroll data
just because someone forgot to flip a variable back after testing a commit.

If you add more chained pairs like this in the future, follow the same shape: a
`Tests` script on the producer request writing one collection variable, a
`Pre-request Script` on the consumer request reading it and mutating
`pm.request.body.raw` -- keep the two requests next to each other in the JSON and name
the consumer `"<Thing> (from last <Producer>)"` so the relationship is obvious just
from the sidebar.

## Async export lifecycle

The `pf-svc-reference` export folder contains assertions for the supported async contract:

```text
Trigger financial-data export (async)
  → job_id collection variable
  → Get export job status
  → terminal status
  → file_id on success or error_message on failure/cancellation
```

The trigger and status requests are intentionally not part of the default smoke
workflow. They can start a Google Drive export and therefore require an explicit
manual workflow, approved target, bounded date window, and cleanup/ownership plan.
The `Stop one export job` request remains a separate operator action and is never
invoked automatically.
