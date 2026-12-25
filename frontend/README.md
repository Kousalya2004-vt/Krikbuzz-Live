# Krikbuzz Live — frontend

React 19 + Vite mobile-first client for Krikbuzz Live.

```bash
npm install
npm run dev      # http://127.0.0.1:5173, proxies /api and /ws to 127.0.0.1:8000
npm run build    # writes dist/ (served by the backend when present)
npm run lint
```

See the root [README.md](../README.md) for the API contract, architecture and test instructions.

Optional env: `VITE_API_BASE` (API origin for cross-origin deploys), `VITE_WS_URL` (full WebSocket URL).
