# NetPulse

NetPulse is a FastAPI and React device-monitoring app. FastAPI serves the API, React provides the dashboard, and SQLite stores devices, alerts, and users. Existing device and alert records are preserved when the users table is added.

## Requirements

- Python 3.12 (used for verification)
- Node.js and npm

## 1. Set Up Python

Run these commands from the repository root.

Linux/macOS:

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

Windows PowerShell:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 2. Configure Local Secrets

Create your local environment file:

```bash
cp .env.example .env
```

In Windows PowerShell, use `Copy-Item .env.example .env`. Open `.env` and set `DEMO_ADMIN_PASSWORD` and `DEMO_VIEWER_PASSWORD` to different passwords, each at least 12 characters long. Leave `JWT_SECRET_KEY` blank; the app generates a strong local key on first startup. Do not share or commit `.env`.

## 3. Start the Backend

In a terminal at the repository root, with the Python virtual environment active:

```bash
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8001
```

Keep this terminal running. On startup, FastAPI creates any missing tables, including `users`, without replacing existing device or alert records.

- API health: <http://127.0.0.1:8001/health>
- Interactive API docs: <http://127.0.0.1:8001/docs>

## 4. Create Demo Users

After the backend has started at least once, open a second terminal at the repository root and activate the same Python environment. Then run:

```bash
python -m scripts.seed_users
python -m scripts.seed_users
```

The first run creates missing accounts; the second skips existing ones. Expected usernames are `netpulse-admin` and `netpulse-viewer`. The command reports counts only and never prints passwords or hashes. It does not overwrite existing accounts or modify devices and alerts.

## 5. Start the React Dashboard

Open a third terminal:

```bash
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Open <http://127.0.0.1:5173/> and sign in with one of the usernames from Step 4 and its password from your local `.env`.

## 6. Use the App

| Capability | Admin | Viewer |
| --- | --- | --- |
| View devices, alerts, and analytics | Yes | Yes |
| Register devices | Yes | No |
| Change device status | Yes | No |

The API enforces these permissions; hiding a React control is not the security boundary. Access tokens last 30 minutes and are kept in memory, so refreshing the browser requires signing in again. Signing out clears the session.

`GET /health` and `POST /auth/login` are public. Other device, alert, analytics, summary, and probe reads require a bearer token. Invalid or missing tokens return 401; Viewer write attempts return 403. Device search supports name and IP; status/type filters and pagination are available on `GET /devices`.

## 7. Run Checks

From the repository root:

```bash
python -m pytest -q
git diff --check
cd frontend
npm run lint
npm run build
```

## Security Notes

Passwords are stored as Argon2 hashes. JWTs are signed, not encrypted. CORS is limited to the configured local frontend origins; responses include `nosniff`, `DENY`, and `strict-origin-when-cross-origin` headers. For the reviewed controls and limitations, see [SECURITY_ASSESSMENT.md](SECURITY_ASSESSMENT.md). Local HTTP is for development only; production needs HTTPS and managed secret storage. MFA, refresh tokens, token revocation, password reset, and production rate limiting are not implemented.

The password-free login screenshot is [images/phase9/login-screen.png](images/phase9/login-screen.png). Admin/Viewer dashboard screenshots require locally configured demo accounts.