from __future__ import annotations

import csv
from pathlib import Path

from .taxonomy import TaxonomyCatalog, infer_application_from_path, infer_banca_from_path
from .utils import file_sha1


INVENTORY_COLUMNS = [
    "path",
    "filename",
    "bytes",
    "sha1",
    "banca",
    "aplicacao",
]


def iter_pdfs(root: Path) -> list[Path]:
    if root.is_file() and root.suffix.lower() == ".pdf":
        return [root]
    return sorted(p for p in root.rglob("*.pdf") if p.is_file())


def build_inventory(root: Path, output: Path, taxonomy_dir: Path | None = None) -> int:
    catalog = TaxonomyCatalog.load(taxonomy_dir)
    pdfs = iter_pdfs(root)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=INVENTORY_COLUMNS, delimiter=";")
        writer.writeheader()
        for pdf in pdfs:
            writer.writerow(
                {
                    "path": str(pdf),
                    "filename": pdf.name,
                    "bytes": pdf.stat().st_size,
                    "sha1": file_sha1(pdf),
                    "banca": infer_banca_from_path(pdf, catalog),
                    "aplicacao": infer_application_from_path(pdf),
                }
            )
    return len(pdfs)

