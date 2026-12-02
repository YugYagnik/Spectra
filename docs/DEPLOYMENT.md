# Deploying Spectra

Nothing has been deployed. This guide and the configuration files were prepared and tested
locally; check each step on the hosting platform yourself.

## Recommended architecture: one container

```
Browser ──HTTPS──▶  one web service (Docker)
                    ├─ FastAPI  /api/*            (src/api)
                    └─ React build  everything else (web/dist, served by FastAPI)
                       reference data: Data/reference_subset/*.zip (inside the image)
```

Why one service:

- **Same origin.** The frontend calls `/api/...` on its own host, so no CORS configuration and no
  build-time API URL are needed.
- **Deep links work.** FastAPI returns `index.html` for client routes such as `/explore`, so
  refreshing any page works. Unknown `/api/...` paths still return JSON 404s, and missing assets
  are real 404s.
- **Reference data travel with the image.** The 10 required USGS files (byte-identical subset,
  24 kB) are copied into the image, so the platform's ephemeral filesystem is not a problem
  and nothing is downloaded at start-up. ScienceBase does not allow scripted downloads of the
  full archive, so fetching it during a build is not an option.
- **The app is stateless.** Uploads are processed in memory and never stored, so no database or
  persistent disk is needed.

## Hosting options (checked against current provider documentation)

| Option | Cost | Fit | Main limits |
|---|---|---|---|
| **Render, free web service (Docker)** | Free | Recommended | 0.1 CPU, 512 MB RAM; spins down after 15 min idle and takes about 1 min to wake; ephemeral filesystem; 750 instance-hours per workspace per month; may be restarted at any time |
| Render, paid starter instance | Paid | Same config, no sleep | Choose a paid plan in `render.yaml` |
| Render static site + separate API | Static site free, API as above | Only if you want a CDN for the frontend | Needs `VITE_API_BASE_URL`, `SPECTRA_CORS_ORIGINS` and a rewrite rule `/* → /index.html` |
| Hugging Face Spaces (Docker) | Paid plan required to create a Docker Space | Not free | Free personal accounts can create only Static Spaces or ZeroGPU Gradio Spaces |
| Koyeb | Paid plans only | Not free | No free plan listed on the current pricing page |

Sources: <https://render.com/docs/free>, <https://render.com/docs/web-services>,
<https://render.com/docs/blueprint-spec>, <https://huggingface.co/docs/hub/spaces-overview>,
<https://www.koyeb.com/pricing>. Free tiers change often; re-check before relying on them.

### What the free tier means in practice

- **Cold starts.** After 15 minutes without traffic the service sleeps. The next visitor waits
  about a minute while Render shows a loading page. Open the site shortly before a demo.
- **CPU.** 0.1 CPU is slow. The first comparison after a start loads the reference spectra (about
  1.3 s on a laptop, likely several times longer on 0.1 CPU); later requests reuse the cache.
- **Memory.** One uvicorn worker is used. Measure the process memory after a comparison locally
  (see "Local production test") and compare it with the 512 MB limit before deploying.
- **Uploads are not kept.** Nothing is written to disk, so restarts lose nothing.

## Configuration

| Variable | Set where | Value for the single-service deployment |
|---|---|---|
| `PORT` | Platform | Render sets it (default 10000). The image defaults to 8000 locally |
| `SPECTRA_WEB_DIST` | Dockerfile | `/app/web/dist` |
| `SPECTRA_SPLIB07_ZIP` | Dockerfile | `/app/Data/reference_subset/ASCIIdata_splib07a_subset.zip` |
| `SPECTRA_API_MAX_UPLOAD_BYTES` | `render.yaml` | `2097152` |
| `SPECTRA_CORS_ORIGINS` | not needed | Only if another origin calls the API (comma-separated, no paths) |
| `VITE_API_BASE_URL` | not needed | Leave empty: same origin |

No secrets are required. Do not put secrets in `VITE_*` variables: they are embedded in the public
JavaScript.

## Security behaviour

- **Uploads.** CSV only (extension and declared type), 2 MiB by default. Requests whose
  `Content-Length` exceeds the limit are rejected with 413 before the body is read; chunked
  uploads without a length are rejected with 411.
- **Errors.** Always `{"error": {status, code, message, details}}`. Unexpected errors return a
  generic 500 and are logged on the server; tracebacks are never sent. Messages about a missing
  archive show only a project-relative path or a file name, never a server directory.
- **CORS.** Off by default. When enabled, only the listed origins, `GET`/`POST` and the
  `Content-Type` header are allowed, without credentials.
- **Process.** The container runs as a non-root user with one worker and no server header.
- **Docs.** The interactive API docs at `/api/docs` stay public. The API has no authentication;
  it stores nothing and accepts only small CSV uploads.

## Step by step (Render)

1. **Build the reference subset** (once, and after any catalogue change), with the full archive
   installed locally:
   ```powershell
   .\.venv\Scripts\python.exe scripts/build_reference_subset.py
   ```
   Commit `Data/reference_subset/` (24 kB). Render builds from your Git repository, so the
   subset must be committed.
2. **Test the production build locally** (next section).
3. **Push** the repository to GitHub (or GitLab or Bitbucket).
4. In the Render Dashboard choose **New > Blueprint**, select the repository, and review the
   `spectra` web service defined in `render.yaml` (Docker, free plan, health check
   `/api/health`, auto-deploy off).
5. Deploy, then check:
   - `https://<service>.onrender.com/api/health` returns `{"status": "ok", ...}` with
     `"reference_library": {"installed": true}`.
   - `/api/v1/references` reports `"available": true` and 8 loaded references.
   - `/`, `/explore` and `/learn` load, including after a browser refresh.
   - Upload `Data/sample_inputs/kaolinite_reference.csv` on the spectrum page, approve
     resampling and compare. Kaolinite should rank first.

## Local production test (no Docker needed)

This runs exactly what the container runs, using the subset and the built frontend:

```powershell
cd web; npm run build; cd ..
$env:SPECTRA_WEB_DIST = "web/dist"
$env:SPECTRA_SPLIB07_ZIP = "Data/reference_subset/ASCIIdata_splib07a_subset.zip"
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --port 8000 --workers 1
```

Open <http://localhost:8000>. To test the image itself, install Docker and run
`docker build -t spectra .` then `docker run --rm -p 8000:8000 spectra`.

## Split deployment (optional)

To host the frontend separately (for example a Render static site):

1. Build it with `VITE_API_BASE_URL=https://<api-host>` (no trailing path).
2. On the API service set `SPECTRA_CORS_ORIGINS=https://<frontend-host>` and leave
   `SPECTRA_WEB_DIST` unset.
3. Add a rewrite rule `/* → /index.html` on the static site so deep links work.

## Licence

Spectra's source code is licensed under the MIT Licence (see `LICENSE` in the repository root).
The USGS spectral data, including the deployment subset baked into the image, are U.S. public
domain and are not covered or relicensed by the MIT licence.
