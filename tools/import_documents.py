"""One-shot, offline converter. Run using docs/migration/Dockerfile.

No app imports, credentials, file paths, temporary output or broker access.
Parsers are untrusted. The service validates every resulting JSON field again.
"""

import argparse
import base64
import csv
import hashlib
import io
import json
import logging
import sys
import warnings

MAX_BYTES = 16 * 1024**2
PACKAGE = "family-privacy-offline-v1"


def pdf_lines(raw: bytes) -> list[str]:
    from pypdf import PdfReader

    if not raw.startswith(b"%PDF-"):
        raise ValueError
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 40:
        raise ValueError
    # No forms, document scripts, embedded files or external destinations.
    # Even benign documents must be converted without networking or mounts.
    root = reader.root_object
    if any(key in root for key in ("/OpenAction", "/AA", "/AcroForm")):
        raise ValueError
    if any(key in root.get("/Names", {}) for key in ("/JavaScript", "/EmbeddedFiles")):
        raise ValueError
    output = []
    size = 0
    for page in reader.pages:
        if "/AA" in page:
            raise ValueError
        text = page.extract_text()
        size += len(text)
        if size > 2_000_000:
            raise ValueError
        output.extend(line.strip() for line in text.splitlines() if line.strip())
    if not output:
        raise ValueError
    return output


def pdf(raw: bytes, *, delimiter: str, skip: int = 0, inspect: bool = False) -> dict:
    """Only explicit delimited text tables qualify. Never guess a proprietary layout."""
    lines = pdf_lines(raw)
    if inspect:
        return {"untrusted_text": lines}
    if skip < 0 or len(lines) - skip < 2:
        raise ValueError
    table = csv.reader(lines[skip:], delimiter=delimiter, strict=True)
    headers = next(table)
    if not 1 <= len(headers) <= 64 or len(set(headers)) != len(headers):
        raise ValueError
    records = [dict(zip(headers, row, strict=True)) for row in table]
    if not 1 <= len(records) <= 2500:
        raise ValueError
    return {"records": records}


def png(raw: bytes, *, redacted: bool, broker: str, status: str) -> dict:
    from PIL import Image

    if not redacted:
        raise ValueError
    with Image.open(io.BytesIO(raw), formats=["PNG"]) as image:
        if image.width * image.height > 8_000_000 or image.n_frames != 1:
            raise ValueError
        # Composite alpha on white to discard hidden pixels and omit all metadata.
        visible = Image.new("RGBA", image.size, "white")
        visible.alpha_composite(image.convert("RGBA"))
        gray = visible.convert("L")
        gray.thumbnail((1024, 1024))
        return {
            "records": [{"broker": broker, "status": status}],
            "image": {
                "width": gray.width,
                "height": gray.height,
                "gray8": base64.b64encode(gray.tobytes()).decode("ascii"),
            },
        }


def main() -> int:
    logging.disable(logging.CRITICAL)
    warnings.simplefilter("error")
    parser = argparse.ArgumentParser(description="Read one document from standard input.")
    kinds = parser.add_subparsers(required=True, dest="source")
    report = kinds.add_parser("pdf")
    report.add_argument("--delimiter", choices=(",", "|", ";", "tab"), default=",")
    report.add_argument("--skip", type=int, default=0)
    report.add_argument("--inspect", action="store_true", help="Emit escaped text for local review")
    image = kinds.add_parser("png")
    image.add_argument("--redacted", required=True, action="store_true")
    image.add_argument("--broker", required=True, help="Public broker label only")
    image.add_argument("--status", choices=("removed", "exposed", "unknown"), default="unknown")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if not 1 <= len(raw) <= MAX_BYTES:
            raise ValueError
        if args.source == "pdf":
            converted = pdf(
                raw,
                delimiter="\t" if args.delimiter == "tab" else args.delimiter,
                skip=args.skip,
                inspect=args.inspect,
            )
        else:
            converted = png(raw, redacted=args.redacted, broker=args.broker, status=args.status)
        payload = json.dumps(
            {
                "package": PACKAGE,
                "source": args.source,
                "source_sha256": hashlib.sha256(raw).hexdigest(),
                **converted,
            },
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
        )
        if len(payload) > 4 * 1024**2:
            raise ValueError
        print(payload)
        return 0
    except Exception:
        # Avoid raw parser output, filenames, bytes and field values in diagnostics.
        print(
            "Conversion failed. Check format, limits and column structure offline.", file=sys.stderr
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
