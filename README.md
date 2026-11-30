# NetPulse

NetPulse is a small FastAPI modular monolith. Device endpoints are separated into routes, services, repositories, and domain events. Devices and alerts are stored in the local SQLite database `netpulse.db`, so they persist across server restarts.

## Run Locally

```bash
python -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`. Open `http://127.0.0.1:8000/docs` for the interactive API documentation.

## Runtime Notes

Uvicorn is the ASGI server that runs the FastAPI ASGI application. ASGI supports async endpoints such as the simulated probe. The probe handler currently performs a synchronous SQLAlchemy lookup before awaiting the simulation, which briefly blocks the event loop; this is a small-lab trade-off. In a larger application, move synchronous database work to a `def` route or offload it to a thread pool, or use an async SQLAlchemy driver and session. The older WSGI interface uses a synchronous request/response model rather than ASGI's native async support.

## Test

```bash
python -m pytest -q
```