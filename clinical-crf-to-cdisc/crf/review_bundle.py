"""Build a local, self-contained Phase 1 review download from one snapshot."""
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZIP_DEFLATED, ZipFile

from .review_excel import workbook


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2,
                      allow_nan=False).encode("utf-8")


def review_bundle(data):
    files = {
        "Registry.json": encode(data),
        "Registry.xlsx": workbook(data),
        "QC.json": encode({"parser": data["qc"], "independent": data["coverage"]}),
        "Standards.json": encode(data["standards"]),
    }
    manifest = {
        "batch": data["batch"],
        "study": data["study"],
        "purpose": "Phase 1 CRF review only",
        "sha256": {name: sha256(content).hexdigest() for name, content in files.items()},
    }
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
        archive.writestr("Manifest.json", encode(manifest))
    return buffer.getvalue()
