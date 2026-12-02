# NetPulse Frontend

Start the FastAPI application from the repository root on `127.0.0.1:8000` as described in the main README. Then run:

```bash
cd frontend
npm install
npm run dev
```

Vite proxies `/api/devices` to the backend's `/devices` endpoint. Run `npm run build` to type-check and create a production build. The proxy is for the Vite development server; a production deployment must provide an equivalent `/api` proxy.