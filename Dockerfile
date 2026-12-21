FROM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS frontend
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

FROM backend AS runtime
COPY --chown=1000:1000 app/ app/
COPY --chown=1000:1000 migrations/ migrations/
COPY --chown=1000:1000 alembic.ini LICENSE.md SECURITY.md THIRD_PARTY_NOTICES.md ./
COPY --from=frontend --chown=1000:1000 /build/dist/ web/dist/
RUN chmod -R a+rX /srv
USER 1000:1000
EXPOSE 8100
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8100","--no-access-log","--no-proxy-headers","--no-server-header"]
