# TrendLens frontend

The React website: a question box, a time window, the answer and its sources.

```bash
npm install
npm run dev      # http://localhost:5173, needs the backend on port 8000
npm run lint
npm run build    # output in dist/
```

- `src/components/` holds the page sections, and `src/api/` calls the backend.
- The site calls `/api` on its own address. Vite passes that to the backend in
  development, and nginx does in production.
- In production there is no frontend container: nginx serves the built files.

Setup for the whole project is in the [root README](../README.md).
