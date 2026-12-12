# Automated coverage and tests

OpenAPI coverage checks, read-only Newman smoke tests, and local integration fixtures.

## Automated endpoint coverage

[`scripts/check-api-coverage.py`](../scripts/check-api-coverage.py) compares the
OpenAPI operations exported by `pf-svc-reference` and `pf-svc-income` with the requests
in this collection. It reports missing and stale method/path pairs without
calling an API or mutating data.

Generate sanitized OpenAPI snapshots from the running services, then run:

```bash
python3 scripts/check-api-coverage.py \
  --openapi pf-svc-reference=/tmp/pf-svc-reference-openapi.json \
  --openapi pf-svc-income=/tmp/pf-svc-income-openapi.json
```

The command exits non-zero when a service folder is missing, an OpenAPI operation
has no Postman request, a Postman request no longer exists in OpenAPI, or an
an undocumented operation appears more than once in the collection. The current
intentional duplicates are refresh operations with different modes and the two
JSON import workflows; they are listed in `INTENTIONAL_DUPLICATES` in the checker.
Snapshots are runtime inputs and must not contain credentials, authorization headers, or
production payloads. The checker can also fetch the documents directly with GET:

```bash
python3 scripts/check-api-coverage.py \
  --openapi-url pf-svc-reference=https://example-rates/openapi.json \
  --openapi-url pf-svc-income=https://example-income/openapi.json
```

The former manual GCP workflows (`run-api-coverage.yml`,
`run-gcp-error-contracts.yml`, and `run-gcp-pdf-validation.yml`) were removed as
stale. Run the coverage checker locally against explicit read-only OpenAPI URLs.
This coverage check is the first layer of local API validation; Newman execution
and mutating fixture workflows remain separate safety tiers.

### Read-only Newman smoke tests

[`scripts/run-postman-smoke.py`](../scripts/run-postman-smoke.py) creates a temporary
collection containing only `GET`, `HEAD`, and `OPTIONS` requests, then runs it with
Newman and produces a JUnit report. It excludes `pf-sheets` by default because its
committed URL is an external Web App; pass `--include-sheets` only when that call is
explicitly approved. Specific export-job status requests are also excluded by
default because job IDs are not stable fixtures; pass `--include-job-status` only
when a valid job ID is prepared. Specific payroll period IDs are also excluded by
default; pass `--include-payroll-period` only with a valid fixture ID. Specific
template IDs are also excluded by default; pass `--include-template` only with a
valid fixture ID. It also selects the Health request per target from the environment's
`pf-svc-gateway-url`: for a non-loopback gateway (GCP) it excludes
`pf-svc-reference / Health` and `pf-svc-income / Health` (the gateway does not publish
backend health) and keeps `pf-svc-gateway-proxy / Health`; for a loopback URL (LOCAL) it
keeps the two backend Health requests and excludes `pf-svc-gateway-proxy / Health` (no
local proxy). Excluded Health requests are printed before the selected-request count.
It never changes the committed collection.

Install Newman and run locally with a materialized environment:

```bash
npm install --global newman
python3 scripts/run-postman-smoke.py \
  --environment /tmp/postman-environment.json \
  --report test-results/postman-smoke.xml
```

Use `--include-sheets` only for an explicitly approved external Web App check.

[`scripts/generate-synthetic-payroll-pdf.py`](../scripts/generate-synthetic-payroll-pdf.py)
generates the stable local PDF fixture used by the preview → JSON validation flow:

```bash
python3 scripts/generate-synthetic-payroll-pdf.py \
  --output /tmp/pf-synthetic-payroll.pdf
```

The fixture contains no real payroll data and is written to a temporary path.

The manual [`run-postman-smoke.yml`](../.github/workflows/run-postman-smoke.yml)
workflow injects API keys into an ephemeral environment file and supports LOCAL or
GCP targets. It is intentionally read-only; imports, refreshes, creates, updates,
deletes, and stop-job requests require a separate safety boundary.

The [`run-postman-integration-local.yml`](../.github/workflows/run-postman-integration-local.yml)
workflow is the disposable LOCAL gate. It checks out the PF services, boots a
PostgreSQL test database, runs OpenAPI coverage and read-only smoke tests, executes
synthetic mutations, resets the database on exit, and uploads JUnit/log artifacts.
It has no GCP, Neon, or production target. Invalid gateway-key cases are reserved for
explicit GCP gateway validation; local direct services require no client key but do
require the trusted user-context headers, which the runners and the LOCAL environment
supply.

### Local integration fixtures

[`scripts/run-postman-integration.py`](../scripts/run-postman-integration.py) runs a
synthetic `pf-svc-income` employer → contract → template create/update workflow.
It rejects non-loopback URLs, sends the trusted local user-context headers
(`X-PF-User-ID` from `PF_LOCAL_USER_ID`, default `1`, and `X-PF-User-Status: ACTIVE`;
see [`environments.md`](environments.md#user-context-for-pf-svc-income-local-vs-gcp)),
generates unique fixture identifiers, and always attempts cleanup in `finally`. The
local stack must run a `pf-svc-income` build with the fail-closed user-context
middleware:

```bash
python3 scripts/run-postman-integration.py
```

Use `--dry-run` to inspect the workflow without mutation. For the full disposable
local run, use:

```bash
scripts/run-local-integration.sh
```

That wrapper backs up the local database, rebuilds it with `local-up-test`, runs the
integration workflow, and rebuilds the test database again on exit. It rejects
non-loopback targets. Never point either runner at GCP, Neon, or production.

### Local error-contract checks

[`scripts/check-local-error-contracts.py`](../scripts/check-local-error-contracts.py)
checks expected `404` and `400/422` responses plus the income user-context contract
against loopback services, without persisting data: a request without the headers
returns `401 USER_CONTEXT_REQUIRED`, `X-PF-User-Status: DISABLED` returns
`403 USER_DISABLED`, and `/health` without headers returns `200`. These cases require a
`pf-svc-income` build that includes the fail-closed middleware. Headers are never sent
to non-loopback targets.
