# Build this optional tool separately. No application or household data in its image.
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
COPY requirements-dev.txt /build/requirements-dev.txt
RUN awk '/^(pypdf|pillow)==/{copy=1} copy{print} !/\\$/{copy=0}' /build/requirements-dev.txt > /build/document-pins.txt \
    && test "$(grep -Ec '^(pypdf|pillow)==' /build/document-pins.txt)" -eq 2 \
    && pip install --no-cache-dir --only-binary=:all: --no-deps --require-hashes -r /build/document-pins.txt
COPY --chmod=0444 tools/import_documents.py /tool.py
USER 65534:65534
ENTRYPOINT ["python", "-I", "-B", "/tool.py"]
