# NetPulse Security Assessment

Assessment for Hands-on 9. The baseline was reviewed before authentication changes; the current-state controls and tests are listed separately so reference counts are not mistaken for observed results.

## Findings and Controls

| Area | Baseline finding | Current control / evidence |
| --- | --- | --- |
| Authentication | Confirmed issue: all application data routes were public. | Argon2 password verification and 30-minute HS256 bearer tokens. Login and health remain public; protected routes return generic 401 responses with `WWW-Authenticate: Bearer`. |
| Authorization | Confirmed issue: device registration and status changes had no role checks. | Active user and current role are loaded from SQLite for each request. Admin alone may register devices or change status; viewers receive 403. |
| Validation | Existing device input, enum, IPv4, search and pagination validation was present. | Existing validation is retained; login fields are bounded, usernames are trimmed, and seed passwords require at least 12 characters. |
| SQL queries | SQLAlchemy ORM statements were already used for application queries. | ORM queries remain parameterized; the user lookup uses a bound SQLAlchemy expression. |
| XSS | No unsafe HTML rendering was found in the React source reviewed. | React continues rendering API values as text; no `dangerouslySetInnerHTML` was introduced. |
| Error handling | Existing domain errors returned safe messages and unexpected errors returned a generic 500. | Invalid login/token responses are generic; permission failures return 403; password values and hashes are excluded from response schemas. |
| Secrets | No authentication signing configuration existed at baseline. | A cryptographically random local JWT key is generated into ignored `.env`; `.env.example` contains placeholders only. Demo passwords are read locally and never printed. |
| Logging | Structured logging already redacted top-level password/token/authorization/secret fields and avoided request bodies. | Existing redaction and request logging are retained. Authentication does not log credentials, bearer tokens, or hashes. |
| CORS | No explicit CORS policy was configured. | CORS is restricted to configured localhost and 127.0.0.1 frontend origins, methods, and headers; credentials are not enabled. |
| Security headers | No application security headers were configured. | Responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`. |
| Probe behavior | Probe was reviewed for write side effects. | The probe only waits briefly and returns a simulated reachability response; it does not modify records. It now requires an authenticated user. |

## Verification

- Baseline: 83 backend tests passed; the existing React build succeeded.
- Current backend: 111 tests passed, including isolated authentication, authorization, token, CORS, header, seed, and schema-preservation tests.
- Current frontend: `npm run build` succeeded.
- Existing learner database before startup schema initialization: 4 devices and 6 alerts; `PRAGMA integrity_check` returned `ok`.
- Backup: `netpulse.db.pre-hands-on9-auth-20261204.bak`, verified byte-for-byte against the pre-change database and ignored by Git.
- Password-free live login screenshot: `images/phase9/login-screen.png`. Admin and Viewer dashboard screenshots remain pending local demo passwords.
- Demo users were not created because `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` were not configured locally. The seed command is covered with isolated databases; live login/browser role checks require the learner to set those local values and run it twice.

## Residual Risks and Limitations

- Local development uses HTTP; use HTTPS in deployment.
- No MFA, refresh tokens, token revocation, password reset, or production rate limiting is included.
- The local `.env` key must be replaced with managed deployment secret storage outside development.
- The installed Starlette/httpx test-client combination emits an existing deprecation warning; tests still pass.