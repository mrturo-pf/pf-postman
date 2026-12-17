# Environments and setup

Postman environments, local authentication bootstrap, and one-time synchronization setup.

## Environments: LOCAL vs GCP

Both environments share the URL variables and the verified Identity Platform JWT
variable `pf-svc-user-token`. Reference, income, and user business requests send
`Authorization: Bearer {{pf-svc-user-token}}`. The API Gateway does not publish backend
health (`/reference/health` and `/income/health` return `404` there); only the proxy
liveness `GET {{pf-svc-gateway-url}}/health` is public and keyless (no JWT, no API key).
The `pf-svc-reference / Health` and `pf-svc-income / Health` requests are therefore valid
only against LOCAL direct services. Whichever environment is active in
the Postman UI overrides the collection's harmless defaults, so switching target just
means picking a different environment from the dropdown -- no request needs editing.
The token is bootstrapped locally through the collection's `Authentication` folder:

1. Obtain a short-lived Google OAuth access token through an interactive OAuth 2.0
   Authorization Code + PKCE login. The first login is intentionally interactive; Postman
   cannot silently impersonate a Google user.
2. Store that short-lived credential only in the active environment variable
   `google-oauth-access-token`.
3. Run `Authentication / Exchange Google OAuth credential`. Its test script exchanges the
   Google credential through Identity Platform `accounts:signInWithIdp` and stores only the
   returned `idToken`, `refreshToken`, and local expiry timestamp in secret environment
   variables.
4. Protected requests use the collection pre-request script. It refreshes near-expiry tokens
   through `securetoken.googleapis.com` and skips the request with an actionable message if
   bootstrap data is missing.

Never commit any of these values. The collection cannot perform the initial Google consent
without a user interaction, but token exchange and subsequent refresh are automated.

### Local Google OAuth bootstrap

Use the local helper to obtain the first Google OAuth credential without putting client settings
or tokens in the repository:

```bash
cd postman
mkdir -p secrets
chmod 700 secrets
cat > secrets/google-oauth.env <<'EOF'
GOOGLE_CLIENT_ID='your-web-client-id.apps.googleusercontent.com'
GOOGLE_CLIENT_SECRET='your-client-secret'
REDIRECT_URI='https://oauth.pstmn.io/v1/callback'
EOF
chmod 600 secrets/google-oauth.env
python3 scripts/google-oauth-pkce-bootstrap.py
```

The helper opens Google's interactive consent page, validates OAuth state/PKCE, and saves the
short-lived response to `secrets/google-oauth-token.json` with mode `0600`. Copy only its
`access_token` locally into the Postman environment variable `google-oauth-access-token`,
then run `Authentication / Exchange Google OAuth credential`. Never commit either file or
paste their contents into chat or workflow inputs.

| | `pf-ecosystem.postman_environment.local.json` | `pf-ecosystem.postman_environment.gcp.json` |
|---|---|---|
| `*-url` values | `http://localhost:8001` / `:8000` | real Cloud Run URLs |
| `pf-local-user-id` (synthetic local user, non-secret) | `1` | absent |
| `pf-svc-user-token` in the committed file | always `""` | always `""` |
| Real token comes from | a local Identity Platform test login | a local Identity Platform test login |
| `pf-ops-billing-workload-token` in the committed file | always `""` | always `""` |

`pf-ops-billing-workload-token` is used only by `pf-ops-billing / Send daily cloud cost report` (GCP only): a Google identity token of an approved workload principal, which the request sends instead of the user JWT. Leave it empty in git.

**Why the token field is always empty in git:** a Postman `"type": "secret"` variable
only masks the value in the UI; the raw value is still plain text in an exported JSON
file. Put a short-lived Identity Platform ID token into the active Postman environment
locally. Never commit the token, paste it into workflow inputs, or store it in the
collection.

Practical effect: editing `*-url` values here and pushing updates Postman immediately.
The collection already adds the `Bearer` prefix, so paste only the raw ID token into
`pf-svc-user-token`. Obtain a fresh token after expiry and keep production allowlist
restrictions unchanged.

## User context for pf-svc-income: LOCAL vs GCP

`pf-svc-income` fails closed: except `/health`, `/docs`, `/redoc`, and `/openapi.json`,
every request needs the trusted headers `X-PF-User-ID` (positive integer) and
`X-PF-User-Status: ACTIVE`. Otherwise it answers `401 USER_CONTEXT_REQUIRED`, or
`403 USER_DISABLED` for a non-active status. The legacy `X-API-Key` header is retired for
income and is no longer sent.

- **GCP:** requests go through the API Gateway with the JWT in `pf-svc-user-token`. Only
  `pf-svc-gateway-proxy` produces the trusted headers, after validating the JWT; it
  strips any client-supplied copies. The GCP environment has no `pf-local-user-id`, so
  the collection never sends `X-PF-User-*` there.
- **LOCAL:** the runners and Postman call income directly on `localhost` with no proxy,
  so they supply the headers themselves. The LOCAL environment defines the non-secret
  `pf-local-user-id` (default `1`); the collection pre-request script then adds
  `X-PF-User-ID` and `X-PF-User-Status: ACTIVE` only to requests whose URL starts with a
  loopback `pf-svc-income-url`. The Python runners read `PF_LOCAL_USER_ID` (default `1`).

These headers are only a convenience for local direct calls; they are not a security
mechanism, because any client can forge them. Never send them to a gateway or remote
target. The local stack must run a `pf-svc-income` version that includes the fail-closed
user-context middleware.

## One-time setup

1. **Get a Postman API key**: go to
   [`https://web.postman.co/settings/me/api-keys`](https://web.postman.co/settings/me/api-keys)
   (the UI hides this outside of general Settings) → **Generate API Key**. Copy it, you
   won't see it again.

2. **Find the collection's and each environment's UID**: open it in the Postman **web
   app** (not desktop) — the URL looks like
   `https://<workspace>.postman.co/workspace/.../collection/<UID>` or `.../environment/<UID>`.
   If something doesn't exist in Postman yet, create it first (**Import** in the Postman
   app using the matching JSON here), then read its UID off the URL.

3. **Add every secret** in `pf-postman` (Settings → Secrets and variables → Actions →
   New repository secret):

   | Secret | Value |
   |---|---|
   | `POSTMAN_API_KEY` | from step 1 |
   | `POSTMAN_COLLECTION_UID` | the collection's UID |
   | `POSTMAN_ENV_UID_LOCAL` | the `LOCAL` environment's UID |
   | `POSTMAN_ENV_UID_GCP` | the `GCP` environment's UID |
   | `PF_SVC_API_KEY` | restricted GCP API Gateway consumer key for the managed PF gateway service |
   | `PF_SHEETS_API_KEY` | pf-sheets `GET_CLP_API_KEY` Script Property -- Apps Script editor → Project Settings → Script Properties (no CLI/file access, it's cloud-only) |

   Prefer piping values into `gh secret set` over pasting them anywhere they'd be
   echoed/logged, e.g.:
   ```bash
   # Local services intentionally need no gateway key; only configure the GCP key.
   gcloud services api-keys get-key-string <gateway-key-id> \
     | gh secret set PF_SVC_API_KEY --repo mrturo-pf/pf-postman
   ```
   Production values living in GCP Secret Manager may be blocked from direct CLI access
   by VPC Service Controls, depending on org policy -- fetch them via the GCP Console
   or an already-authorized path instead if `gcloud secrets versions access` is denied.

4. After merging a validated pull request to `main`, check the **Actions** tab — the
   validation and both sync jobs (`sync-collection`, `sync-environments`) should
   turn green. For a manual operational retry, use `gh workflow run`.
