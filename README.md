# Spectra

Explore planetary worlds through images and spectra.

Spectra is a web application for looking carefully at planetary data:

- **Reflectance Spectrum.** Upload a reflectance spectrum (CSV). Spectra validates it, handles
  units explicitly, plots it, and ranks its numerical similarity (Spectral Angle Mapper or RMSE)
  to a provisional set of eight USGS laboratory reference spectra. Resampling onto the reference
  wavelengths happens only after you approve it.
- **Planetary Photograph.** Upload a PNG, JPEG or WebP image and see its file details and pixel
  statistics (channel brightness, exposure clipping, a brightness histogram). These describe the
  image, not the surface's composition.
- **Explore.** Browse the reference spectra with their sample IDs, instrument, wavelength coverage
  and caveats.
- **Learn.** Plain-language explanations of reflectance spectra, absorption bands, continuum
  removal, SAM and RMSE, and the limits of spectral identification.

### What Spectra does not do

- It does not identify minerals. Rankings are candidate matches, and scores are not probabilities.
- It does not determine composition from an RGB photograph.
- It does not use machine learning or AI models. All analysis is deterministic and documented in
  `src/spectral/`.
- The reference library is small (eight spectra, about 205–2976 nm). Many minerals reported on
  Mars are not in it.

## Architecture

```
web/            React + TypeScript + Vite frontend (all pages)
src/api/        FastAPI HTTP API (no scientific logic)
src/services/   framework-independent workflow: upload → units → grid check → matching
src/spectral/   scientific engine: spectra, preprocessing, SAM/RMSE matching
src/data/       CSV loader, USGS archive loader, reference catalogue
src/ui/, app.py legacy Streamlit interface (still works; not needed for the web app)
Data/           reference data documentation, deployment subset, sample inputs
tests/          pytest suite (backend, API, Streamlit pages)
```

The frontend only displays results: every scientific calculation runs in Python.

## Quick start (local development)

Requirements: Python 3.15, Node.js 22.12 or newer, Git.

```powershell
git clone <repository-url> Spectra
cd Spectra

# 1. Python environment
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt     # macOS/Linux: .venv/bin/python

# 2. Frontend dependencies
cd web
npm ci
cd ..
```

### 3. Reference spectra

Spectral comparison needs the USGS reference data. Use either:

- **The included subset (simplest).** `Data/reference_subset/ASCIIdata_splib07a_subset.zip` holds
  the 10 files Spectra reads, copied byte for byte from the official archive (see its README).
  ```powershell
  $env:SPECTRA_SPLIB07_ZIP = "Data/reference_subset/ASCIIdata_splib07a_subset.zip"
  ```
- **The full archive** (20.8 MB, needed for the archive integration tests): download it in a
  browser as described in [Data/README.md](Data/README.md) and save it, unextracted, as
  `Data/usgs_splib07/ASCIIdata/ASCIIdata_splib07a.zip`. No variable is needed.

Without either, everything except comparison still works, and the app says the archive is missing.

### 4. Start the backend (terminal 1)

```powershell
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --reload --port 8000
```

API documentation: <http://127.0.0.1:8000/api/docs>. Health check: <http://127.0.0.1:8000/api/health>.

### 5. Start the frontend (terminal 2)

```powershell
cd web
npm run dev
```

Open <http://localhost:5173>. Vite forwards `/api` to the backend, so no CORS setup is needed.

Optional, legacy interface: `.\.venv\Scripts\python.exe -m streamlit run app.py`.

Sample inputs for trying the spectrum page are in `Data/sample_inputs/` (exact copies of two
reference spectra, so they should rank their own mineral first).

## Tests

```powershell
# Backend (archive-dependent tests are skipped when no archive is found)
.\.venv\Scripts\python.exe -m pytest -q tests

# Backend without any archive, to check the "archive missing" behaviour
$env:SPECTRA_SPLIB07_ZIP = "C:\nonexistent\fake.zip"; .\.venv\Scripts\python.exe -m pytest -q tests; Remove-Item Env:SPECTRA_SPLIB07_ZIP

# Frontend
cd web
npm run typecheck
npm test
npm run build
```

## Configuration

Backend (environment variables, all optional):

| Variable | Default | Purpose |
|---|---|---|
| `SPECTRA_SPLIB07_ZIP` | `Data/usgs_splib07/ASCIIdata/ASCIIdata_splib07a.zip` | Reference archive (full or subset) |
| `SPECTRA_API_MAX_UPLOAD_BYTES` | `2097152` (2 MiB) | Largest accepted CSV |
| `SPECTRA_CORS_ORIGINS` | empty (no CORS) | Comma-separated origins allowed to call the API from another site |
| `SPECTRA_WEB_DIST` | empty (API only) | Serve the built frontend (`web/dist`) from the API |

Frontend (`web/.env.example`): `SPECTRA_API_PROXY_TARGET` for the dev proxy, and
`VITE_API_BASE_URL` (build time) only when the API is on a different origin.

## Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). The prepared configuration (`Dockerfile`,
`render.yaml`) runs the API and the built frontend as one service.

## Data sources

Reference spectra: Kokaly, R.F., et al., 2017, *USGS Spectral Library Version 7*, U.S. Geological
Survey Data Series 1035, <https://doi.org/10.3133/ds1035>; data release
<https://doi.org/10.5066/F7RR1WDJ>. U.S. public domain.

## Licence

Spectra's source code is licensed under the [MIT Licence](LICENSE). Copyright (c) 2026 Yug Yagnik.

The USGS Spectral Library Version 7 reference data (including the subset in
`Data/reference_subset/`) are a U.S. Government work in the U.S. public domain (17 U.S.C. 105).
Spectra's MIT licence does not apply to them and does not relicense them. Please cite the USGS
sources listed under [Data sources](#data-sources).
