# Spectra: React frontend + FastAPI backend in one container.
#
#   docker build -t spectra .
#   docker run --rm -p 8000:8000 spectra        # then open http://localhost:8000
#
# The frontend is served by FastAPI from the same origin, so no CORS settings
# are needed. Reference spectra come from the small, byte-identical subset in
# Data/reference_subset (build it with scripts/build_reference_subset.py).

# --- 1. Build the React app -------------------------------------------------
FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# Same-origin API calls: leave VITE_API_BASE_URL empty.
RUN npm run build

# --- 2. Python runtime ----------------------------------------------------------
FROM python:3.15-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY requirements-api.txt ./
RUN pip install -r requirements-api.txt

COPY src/ src/
COPY Data/reference_subset/ Data/reference_subset/
COPY --from=web /web/dist web/dist

RUN useradd --create-home --uid 10001 spectra
USER spectra

ENV SPECTRA_WEB_DIST=/app/web/dist \
    SPECTRA_SPLIB07_ZIP=/app/Data/reference_subset/ASCIIdata_splib07a_subset.zip \
    PORT=8000
EXPOSE 8000

# One worker: the free tier has 512 MB of memory. Hosting platforms set PORT.
CMD ["sh", "-c", "exec uvicorn src.api.main:app --host 0.0.0.0 --port \"${PORT}\" --workers 1 --no-server-header"]
