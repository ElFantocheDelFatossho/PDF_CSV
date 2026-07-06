from __future__ import annotations

import csv
import hashlib
import html
import json
import re
import unicodedata
from pathlib import Path
from typing import Iterable, Iterator


CSV_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")


def read_text_fallback(path: Path) -> str:
    for encoding in CSV_ENCODINGS:
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="latin-1", errors="replace")


def read_csv_rows(path: Path, delimiter: str = ";") -> Iterator[dict[str, str]]:
    last_error: UnicodeDecodeError | None = None
    for encoding in CSV_ENCODINGS:
        try:
            with path.open("r", encoding=encoding, newline="") as f:
                reader = csv.DictReader(f, delimiter=delimiter)
                for row in reader:
                    yield {str(k): (v or "").strip() for k, v in row.items() if k is not None}
            return
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
    if last_error:
        raise last_error


def load_json(path: Path) -> object:
    return json.loads(read_text_fallback(path))


def file_sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def text_sha1(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8", errors="replace")).hexdigest()


def normalize_spaces(value: str) -> str:
    value = value.replace("\x00", " ")
    value = re.sub(r"[ \t\r\f\v]+", " ", value)
    value = re.sub(r" *\n *", "\n", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def strip_accents(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    return value.encode("ascii", "ignore").decode("ascii")


def norm_key(value: str) -> str:
    value = strip_accents(value).upper()
    value = re.sub(r"[^A-Z0-9]+", "_", value)
    return re.sub(r"_+", "_", value).strip("_")


def slug(value: str, fallback: str = "item") -> str:
    out = norm_key(value).lower().strip("_")
    return out or fallback


def first_year(value: str) -> str:
    match = re.search(r"(20\d{2}|19\d{2})", value)
    return match.group(1) if match else ""


def html_paragraphs(value: str) -> str:
    value = normalize_spaces(value)
    if not value:
        return ""
    parts = [p.strip() for p in re.split(r"\n{2,}", value) if p.strip()]
    return "".join(f"<p>{html.escape(part).replace(chr(10), '<br>')}</p>" for part in parts)


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 10000):
        candidate = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not candidate.exists():
            return candidate
    digest = text_sha1(str(path))[:8]
    return path.with_name(f"{path.stem}_{digest}{path.suffix}")


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def batched(items: Iterable[object], size: int) -> Iterator[list[object]]:
    batch: list[object] = []
    for item in items:
        batch.append(item)
        if len(batch) >= size:
            yield batch
            batch = []
    if batch:
        yield batch

