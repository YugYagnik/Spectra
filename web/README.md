# Spectra web frontend

React + TypeScript + Vite frontend for Spectra. It talks to the FastAPI backend in
`../src/api`; **all scientific processing stays in Python**. The frontend only
uploads files, sends explicit settings and displays the backend's results.

The Streamlit app (`../app.py`) is unchanged and can run alongside this one.

## Requirements

- Node.js 22.12 or newer (developed with Node 26 and npm 11)
- The project's Python virtual environment with the backend dependencies
  (`pip install -r ../requirements.txt`)
- Optional: the USGS archive at `Data/usgs_splib07/ASCIIdata/ASCIIdata_splib07a.zip`
  for reference matching (see `../Data/README.md`). Without it the app still
  runs; comparison and reference details report that the archive is missing.

## Install

```powershell
cd web
npm install
```

## Run the complete application (two terminals)

Terminal 1, backend, from the project root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --reload --port 8000
```

Terminal 2, frontend:

```powershell
cd web
npm run dev
```

Open <http://localhost:5173>. API documentation: <http://127.0.0.1:8000/api/docs>.

The Streamlit app is optional and independent:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## API proxy

In development, Vite forwards every request to `/api` to `http://127.0.0.1:8000`
(see `vite.config.ts`), so the browser sees a single origin and no CORS setup
is needed. `npm run preview` uses the same proxy.

## Environment configuration

Copy `.env.example` to `.env.local` to override (both optional):

| Variable | Used by | Default | Purpose |
|---|---|---|---|
| `SPECTRA_API_PROXY_TARGET` | Vite dev/preview server | `http://127.0.0.1:8000` | Where `/api` is forwarded |
| `VITE_API_BASE_URL` | Browser code (build time) | empty (same origin) | Prefix for API calls if the API is served elsewhere; that server must then allow cross-origin requests |

The backend's own settings (`SPECTRA_SPLIB07_ZIP`, `SPECTRA_API_MAX_UPLOAD_BYTES`)
are described in `../src/api/config.py`.

## Scripts

| Command | What it does |
|---|---|
| `npm run dev` | Development server with hot reload on port 5173 |
| `npm run build` | Type-check, then production build into `dist/` |
| `npm run preview` | Serve the production build on port 4173 (with the `/api` proxy) |
| `npm test` | Run the Vitest + React Testing Library suite once |
| `npm run typecheck` | TypeScript check only |

## Production build

```powershell
npm run build
```

`dist/` is a static site. Serve it with any static server and route `/api` to the
FastAPI app (for example a reverse proxy), or run `npm run preview` locally.
Unknown paths must fall back to `index.html` for client-side routing.

## Structure

```
src/
  api/            typed client (client.ts) and response types mirroring src/api/serializers.py
  components/     layout (shell, sidebar, API status), ui (alerts, modal, dropzone…), charts (SVG line chart)
  features/       home (carousel), photo (file checks, pixel statistics), spectrum (panels, settings, results)
  pages/          Home, Planetary Photograph, Reflectance Spectrum, Explore, Learn, Not found
  styles/         tokens.css (design tokens), layout, components, pages
  assets/         original SVG illustrations (not spacecraft images)
  __tests__/      Vitest + Testing Library tests; test/ holds setup, fixtures and helpers
```

## Scientific safeguards in the UI

- Scores are always shown with their units and "lower = closer"; they are never
  presented as probabilities, and candidates are never called identifications.
- Units are pre-selected only when the backend reports them as unambiguous.
- Resampling requires an explicit, unchecked-by-default approval, and the page
  states that interpolation does not create new spectral resolution.
- Results are hidden as soon as the file, units, approval or settings change.
- Photograph statistics describe pixel values only; advanced image analysis is
  shown as unavailable rather than simulated.
