"""
Spectra HTTP API (FastAPI).

Run locally:  python -m uvicorn src.api.main:app --reload --port 8000
Docs:         http://127.0.0.1:8000/api/docs

This package only translates HTTP requests to calls into ``src.services`` and
results back into JSON.  It contains no scientific logic and no Streamlit code.
"""
