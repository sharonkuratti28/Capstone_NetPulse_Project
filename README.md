# NetPulse

NetPulse is a small FastAPI modular monolith. Device endpoints are separated into routes, services, repositories, and domain events. Devices and alerts are stored in the local SQLite database `netpulse.db`, so they persist across server restarts.

## Run Locally

```bash
python -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8001
```

The API is available at `http://127.0.0.1:8001`. Open `http://127.0.0.1:8001/docs` for the interactive API documentation.

`GET /devices` returns a list sorted by device ID. Optional `status` and `device_type` parameters filter by their enum values; `search` matches names case-insensitively or IPv4 addresses by substring. `limit` must be between 1 and 100, and `offset` must be nonnegative. With neither pagination parameter, all matches are returned; with only `offset`, the default page size is 20 (`DEFAULT_PAGE_SIZE`).

## Structured Logging

Application events are emitted as JSON, for example:

```json
{"event":"device_status_changed","level":"info","timestamp":"2026-11-30T17:21:38.693480Z","request_id":"lab-trace-401","device_id":"9dd51195-cca5-430c-8f46-58aeb4025b5b"}
```

`request_id` correlates events from one HTTP request; `device_id` identifies a device across requests. Clients may supply an `X-Request-ID` containing 1-64 ASCII letters, numbers, underscores, or hyphens. The server generates an ID if the header is missing or invalid and returns it in the response. Client-supplied IDs are not guaranteed to be unique.

`request_completed` includes the method, route template (or path if unmatched), status code, and `duration_ms`. A successful online-to-offline transition also emits `device_status_changed` and `offline_alert_created` with the same request ID. A repeated offline-to-offline update does not create another alert.

- `INFO`: successful workflow events and request completion.
- `WARNING`: handled device errors, such as a missing or duplicate device.
- `ERROR`: unexpected exceptions, with the exception type and stack frames; the exception is re-raised.

Log only necessary, safe fields. Do not log request bodies, passwords, tokens, credentials, connection URLs, or personal data. Structured logs redact the top-level fields `password`, `token`, `api_key`, `authorization`, and `secret`, regardless of case. This is a last-resort safety net, not a substitute for careful logging; it does not inspect nested sensitive structures or arbitrary messages. Avoid putting secrets in URLs: Uvicorn's separate access logs may include query strings.

## Authentication and Roles

The API uses Argon2 password hashes and signed HS256 bearer tokens with a 30-minute lifetime. Argon2 stores a one-way password verifier; JWT signing authenticates token contents but does not encrypt them, so the token contains only a username and timestamps. On first backend import, a strong random signing key is written to the ignored local `.env` file with restrictive permissions. Copy `.env.example` to `.env`, leave the signing key blank for local generation, and set `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` to distinct values of at least 12 characters. Never commit `.env` or share passwords.

Create the two demo users without overwriting existing accounts:

```bash
python -m scripts.seed_users
python -m scripts.seed_users
```

The first run creates missing accounts; the second skips them. The fixed usernames are `netpulse-admin` and `netpulse-viewer`. The command prints only created/existing/total counts. It exits without writing if either password is missing or too short. No demo users are created automatically.

`POST /auth/login` and `GET /health` are public. `GET /auth/me` and device, alert, analytics, summary, and probe reads require `Authorization: Bearer <access-token>`. Both roles may read. Only Admin may `POST /devices` or `PATCH /devices/{device_id}/status`; the API checks the active user and current role in SQLite on every request. Viewer write attempts receive 403; missing or invalid credentials receive a generic 401 with `WWW-Authenticate: Bearer`.

The React app is served at `http://127.0.0.1:5173` and proxies `/api` to the backend on port 8001. Tokens and profiles remain in memory only, so refresh requires signing in again. Logout clears the session and dashboard state. CORS allows only configured localhost/127.0.0.1 development origins, and API responses include `nosniff`, `DENY`, and `strict-origin-when-cross-origin` headers.

The Hands-on 9 schema change preserves the existing `devices` and `alerts` tables and adds `users` through `Base.metadata.create_all()`. A byte-for-byte pre-change backup is available locally as `netpulse.db.pre-hands-on9-auth-20261204.bak` and is ignored by Git.

See [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md) for verified controls, baseline findings, and residual risks.

## Runtime Notes

Uvicorn is the ASGI server that runs the FastAPI ASGI application. ASGI supports async endpoints such as the simulated probe. The probe handler currently performs a synchronous SQLAlchemy lookup before awaiting the simulation, which briefly blocks the event loop; this is a small-lab trade-off. In a larger application, move synchronous database work to a `def` route or offload it to a thread pool, or use an async SQLAlchemy driver and session. The older WSGI interface uses a synchronous request/response model rather than ASGI's native async support.

## Test

```bash
python -m pytest -q
```

The Hands-on 9 backend suite covers login, JWT validation, role enforcement, CORS, security headers, user seeding, and schema preservation. Build the React app with `cd frontend && npm run build`.