"""Build a standalone source ZIP without CI artifact storage or external services.

Usage: python flowpass_clinicas/build_package.py
The archive contains only flowpass_clinicas/ and never includes local databases.
"""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "flowpass_clinicas"
DESTINATION = ROOT / "dist" / "FlowPass-Clinicas-v1-independiente.zip"
SKIP = {"__pycache__", ".venv", ".pytest_cache", "data", "node_modules"}

def build():
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(DESTINATION, "w", ZIP_DEFLATED) as archive:
        for file in sorted(SOURCE.rglob("*")):
            if not file.is_file():
                continue
            relative = file.relative_to(ROOT)
            if any(part in SKIP for part in relative.parts):
                continue
            if file.suffix.lower() in {".sqlite3", ".db", ".pyc"}:
                continue
            archive.write(file, relative.as_posix())
    checksum = sha256(DESTINATION.read_bytes()).hexdigest()
    (DESTINATION.parent / (DESTINATION.name + ".sha256")).write_text(
        checksum + "  " + DESTINATION.name + "\n", encoding="utf-8"
    )
    return DESTINATION, checksum

if __name__ == "__main__":
    path, checksum = build()
    print("Archivo:", path)
    print("SHA256:", checksum)
