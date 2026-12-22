FROM --platform=$BUILDPLATFORM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS frontend
WORKDIR /build
COPY web/package*.json ./
RUN --mount=type=secret,id=build_ca if [ -f /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; npm ci --ignore-scripts --no-audit --no-fund
COPY web/ .
RUN npm run build

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS backend
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt .
RUN --mount=type=secret,id=build_ca if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements.txt

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS renderer-deps
# Use the same Python ABI on both platforms. Copy dependencies as a separate
# layer so a release builder can reuse the pinned browser layers without executing them.
RUN --mount=type=bind,source=requirements-agent.txt,target=/requirements-agent.txt --mount=type=secret,id=build_ca \
    set -e; install -d -o 11001 -g 11001 -m 0755 /out/run/render && \
    if [ -f /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    python -m pip install --target /out/opt/renderer --no-compile --no-cache-dir --require-hashes --only-binary=:all: -r /requirements-agent.txt

FROM mcr.microsoft.com/playwright/python:v1.66.1-noble@sha256:1d5f6a9023d01cfbde83df74ac04bd7993bdde2ca3533ae78d1d06db8a2bc9f2 AS renderer
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp PYTHONPATH=/opt/renderer:/srv
COPY --link --from=renderer-deps /out/ /
COPY --link --chmod=0555 tools/browser_client.py tools/privacy_browser.py tools/reviewed_browser.py tools/live_browser.py tools/worker_socket.py /srv/tools/
USER 11001:11001
CMD ["python","-m","tools.reviewed_browser"]

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS relay
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1
COPY --chmod=0555 tools/worker_socket.py tools/reviewed_https.py tools/
RUN install -d -o 11002 -g 11002 -m 0755 /run/relay
USER 11002:11002
CMD ["python","-m","tools.reviewed_https"]

FROM backend AS runtime
COPY --chmod=0555 tools/browser_client.py tools/worker_socket.py tools/
COPY --chown=1000:1000 app/ app/
COPY --chown=1000:1000 migrations/ migrations/
COPY --chown=1000:1000 alembic.ini LICENSE.md SECURITY.md THIRD_PARTY_NOTICES.md ./
COPY --from=frontend --chown=1000:1000 /build/dist/ web/dist/
RUN chmod -R a+rX /srv
USER 1000:1000
EXPOSE 8100
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8100","--no-access-log","--no-proxy-headers","--no-server-header"]
