# ==============================================================================
# DocMorph — Production Multi-Stage Dockerfile (Same-Origin React + FastAPI)
# License: AGPL-3.0-or-later | Zero paid APIs | Non-root runtime
# ==============================================================================

# ---------- Stage 1: Build React SPA ----------
FROM node:22-alpine AS frontend-builder

WORKDIR /build/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./

ARG VITE_API_BASE_URL=""
ARG VITE_GITHUB_URL="https://github.com/krish0145/DocMorph"
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
ENV VITE_GITHUB_URL=${VITE_GITHUB_URL}

RUN npm run build

# ---------- Stage 2: Python + Document-Processing Runtime ----------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/home/docmorph \
    DOCMORPH_TEMP_DIR=/tmp/docmorph_runtime \
    DOCMORPH_FRONTEND_DIST_DIR=/app/frontend/dist \
    DOCMORPH_DEPLOYMENT_MODE=cloud \
    PORT=10000

# Install LibreOffice headless (writer+core only to reduce image size),
# Tesseract OCR (eng, hin, guj, osd), and Indic/Latin Unicode fonts.
# Ghostscript is intentionally excluded per project decision.
RUN apt-get update && apt-get install -y --no-install-recommends \
      tini \
      libreoffice-writer \
      libreoffice-core \
      tesseract-ocr \
      tesseract-ocr-eng \
      tesseract-ocr-hin \
      tesseract-ocr-guj \
      tesseract-ocr-osd \
      fonts-dejavu-core \
      fonts-lohit-deva \
      fonts-lohit-gujr \
      fonts-noto-core \
      libglib2.0-0 \
      libsm6 \
      libxext6 \
      libxrender1 \
      ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && tesseract --list-langs

# Create unprivileged runtime user and writable temp directory
RUN groupadd --system --gid 10001 docmorph \
    && useradd --system --uid 10001 --gid docmorph --create-home --home-dir /home/docmorph docmorph \
    && mkdir -p /app/backend /app/frontend /tmp/docmorph_runtime \
    && chown -R docmorph:docmorph /app /tmp/docmorph_runtime /home/docmorph

WORKDIR /app/backend

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=docmorph:docmorph backend/app ./app
COPY --chown=docmorph:docmorph backend/pyproject.toml ./
COPY --chown=docmorph:docmorph --from=frontend-builder /build/frontend/dist /app/frontend/dist
COPY --chown=docmorph:docmorph LICENSE THIRD_PARTY_LICENSES.md ./

USER docmorph

EXPOSE 10000

# Lightweight health check against FastAPI /api/v1/health using Python stdlib
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '10000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/health', timeout=4)"

# Use tini as PID 1 so timed-out/killed descendant subprocesses (e.g. soffice.bin)
# are reaped promptly and SIGTERM forwards cleanly to Uvicorn.
ENTRYPOINT ["/usr/bin/tini", "--"]

# Single Uvicorn worker (mandatory for 512 MB RAM tier) honoring provider $PORT.
# Explicitly disable Uvicorn ProxyHeadersMiddleware (--no-proxy-headers) so
# scope["client"] is NEVER overwritten with client-controlled leftmost X-Forwarded-For.
# HTTPS scheme detection is handled safely by DocMorph's _ForwardedProtoMiddleware.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-proxy-headers --timeout-keep-alive 30"]
