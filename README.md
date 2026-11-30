# NetPulse

NetPulse is a small FastAPI modular monolith. Device endpoints are separated into routes, services, repositories, and domain events. Devices and alerts are stored in memory only, so both reset whenever the server process restarts.

## Run Locally

```bash
python -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`. Open `http://127.0.0.1:8000/docs` for the interactive API documentation.

## Test

```bash
python -m pytest -q
```