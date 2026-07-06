from __future__ import annotations

import csv
import hashlib
import os
import re
import shutil
import sys
import unicodedata
from pathlib import Path

from baixar_pdfs_vestibulares import (
    ACCESSIBILITY_OR_COLOR_VARIANTS,
    STUDY_NEGATIVE_TERMS,
    STUDY_POSITIVE_TERMS,
    csv_arg_values,
    int_arg_value,
    normalized_blob,
    years_in_text,
)


ROOT = Path(__file__).resolve().parent
DOWNLOAD_ROOT = ROOT / "vestibulares-pdfs"
MANIFEST = DOWNLOAD_ROOT / "_manifest" / "downloads.csv"
OUTPUT = ROOT / "provas_brutas"


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def clean_token(value: str) -> str:
    value = value.upper()
    value = value.replace("Á", "A").replace("À", "A").replace("Â", "A").replace("Ã", "A")
    value = value.replace("É", "E").replace("Ê", "E")
    value = value.replace("Í", "I")
    value = value.replace("Ó", "O").replace("Ô", "O").replace("Õ", "O")
    value = value.replace("Ú", "U").replace("Ç", "C")
    value = unicodedata.normalize("NFKD", value)
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[^A-Z0-9]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value


def source_prefix(source: str) -> str:
    mapping = {
        "ENEM_INEP": "ENEM",
        "ENCCEJA_INEP": "ENCCEJA",
        "UFJF_PISM": "UFJF_PISM",
        "CEBRASPE_PAS": "CEBRASPE_PAS",
        "REPOSITORIOS_MEDICINA": "MEDICINA",
    }
    return mapping.get(source, clean_token(source))


def infer_year(row: dict[str, str], path: Path) -> str:
    blob = " ".join([path.name, row.get("label", ""), row.get("url", ""), row.get("path", "")])
    m = re.search(r"(20\d{2}|19\d{2})", blob)
    return m.group(1) if m else "ANO"


def infer_phase(row: dict[str, str], path: Path) -> str:
    source = row.get("source", "")
    blob = clean_token(" ".join([path.stem, row.get("label", ""), row.get("url", ""), row.get("path", "")]))

    if source == "ENEM_INEP":
        m = re.search(r"(?:^|_)D([1-6])(?:_|$)", blob)
        if m:
            return f"D{m.group(1)}"
        if "PPL" in blob:
            return "PPL"
        return "REGULAR"

    if source == "FUVEST":
        if re.search(r"2A|SEGUNDA|F2", blob):
            return "F2"
        if re.search(r"1A|PRIMEIRA|F1", blob):
            return "F1"
        return "GERAL"

    if source == "UNICAMP":
        if re.search(r"2A|SEGUNDA|F2", blob):
            return "F2"
        if re.search(r"1A|PRIMEIRA|F1", blob):
            return "F1"
        return "GERAL"

    if source == "UERJ":
        if "1EQ" in blob or "EQ1" in blob:
            return "EQ1"
        if "2EQ" in blob or "EQ2" in blob:
            return "EQ2"
        if "ED" in blob or "DISCURSIVO" in blob:
            return "ED"
        return "GERAL"

    if source == "UFJF_PISM":
        m = re.search(r"PISM_?([123])", blob)
        if m:
            return f"PISM{m.group(1)}"
        m = re.search(r"MODULO_?([123])", blob)
        if m:
            return f"PISM{m.group(1)}"
        return "PISM"

    if source == "CEBRASPE_PAS":
        m = re.search(r"ETAPA_?([123])|PAS_?([123])", blob)
        if m:
            return f"PAS{m.group(1) or m.group(2)}"
        return "PAS"

    if source == "ACAFE":
        if "INVERNO" in blob:
            return "INVERNO"
        if "VERAO" in blob:
            return "VERAO"
        return "GERAL"

    return "GERAL"


def infer_type(row: dict[str, str], path: Path) -> str:
    blob = clean_token(" ".join([path.stem, row.get("label", ""), row.get("url", ""), row.get("path", "")]))
    if any(x in blob for x in ["GB", "GABARITO"]):
        return "GABARITO"
    if any(x in blob for x in ["PADRAO", "RESPOSTA"]):
        return "PADRAO_RESPOSTA"
    if any(x in blob for x in ["REDACAO", "TEMA"]):
        return "REDACAO"
    if any(x in blob for x in ["PROVA", "PV", "CADERNO"]):
        return "PROVA"
    if "EDITAL" in blob:
        return "EDITAL"
    return "DOCUMENTO"


def detail_tokens(row: dict[str, str], path: Path) -> list[str]:
    blob = clean_token(" ".join([path.stem, row.get("path", "")]))
    tokens: list[str] = []

    for pattern in [
        r"(?:^|_)CD\d{1,2}(?:_|$)",
        r"(?:^|_)PPL(?:_|$)",
        r"(?:^|_)LIBRAS(?:_|$)",
        r"(?:^|_)LEDOR(?:_|$)",
        r"(?:^|_)BRAILE(?:_|$)",
        r"(?:^|_)NVDA(?:_|$)",
    ]:
        for m in re.finditer(pattern, blob):
            token = m.group(0).strip("_")
            if token not in tokens:
                tokens.append(token)

    if "AMPLIADA" in blob and "SUPERAMPLIADA" not in blob:
        tokens.append("AMPLIADA")
    if "SUPERAMPLIADA" in blob or "SUPER_AMPLIADA" in blob:
        tokens.append("SUPERAMPLIADA")
    if "DIGITAL" in blob:
        tokens.append("DIGITAL")
    if "REAPLICACAO" in blob:
        tokens.append("REAPLICACAO")
    if "INGLES" in blob:
        tokens.append("INGLES")
    if "ESPANHOL" in blob:
        tokens.append("ESPANHOL")

    return tokens[:6]


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    for i in range(2, 10000):
        candidate = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"nao foi possivel gerar nome unico para {path}")


def file_sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalized_name(row: dict[str, str], path: Path) -> str:
    prefix = source_prefix(row.get("source", ""))
    year = infer_year(row, path)
    phase = infer_phase(row, path)
    doc_type = infer_type(row, path)
    parts = [prefix, year, phase, doc_type]
    parts.extend(detail_tokens(row, path))
    name = clean_token("_".join(parts))
    return f"{name}.pdf"


def is_prova_gabarito_row(row: dict[str, str], path: Path) -> bool:
    blob = normalized_blob(" ".join([path.name, row.get("label", ""), row.get("url", "")]))
    if "inep gov br enem" in blob:
        return False
    if any(term in blob for term in ACCESSIBILITY_OR_COLOR_VARIANTS):
        return False
    if row.get("source", "") == "UERJ":
        return not any(term in blob for term in STUDY_NEGATIVE_TERMS)
    if any(term in blob for term in STUDY_NEGATIVE_TERMS):
        return False
    return any(term in blob for term in STUDY_POSITIVE_TERMS)


def relevant_year_for_row(row: dict[str, str], path: Path) -> int | None:
    primary_years = years_in_text(" ".join([path.name, row.get("label", ""), row.get("url", "")]))
    if primary_years:
        return max(primary_years)
    fallback_years = years_in_text(row.get("path", ""))
    if fallback_years:
        return max(fallback_years)
    return None


def main() -> int:
    if not MANIFEST.exists():
        raise SystemExit(f"manifesto nao encontrado: {MANIFEST}")

    include_sources = csv_arg_values("--source")
    exclude_sources = csv_arg_values("--exclude-source")
    min_year = int_arg_value("--min-year")
    only_prova_gabarito = "--only-prova-gabarito" in sys.argv

    OUTPUT.mkdir(parents=True, exist_ok=True)
    for existing in OUTPUT.iterdir():
        if existing.is_file() and (existing.suffix.lower() == ".pdf" or existing.name == "_mapa_renomeacao.csv"):
            existing.unlink()
    copied = 0
    skipped = 0
    seen_hashes: set[str] = set()
    rows_out: list[dict[str, str]] = []

    with MANIFEST.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            source = row.get("source", "").upper()
            if include_sources and source not in include_sources:
                skipped += 1
                continue
            if exclude_sources and source in exclude_sources:
                skipped += 1
                continue
            status = row.get("status", "")
            kind = row.get("kind", "")
            src_paths: list[Path] = []
            if status == "ok" and kind == "pdf":
                src_paths = [Path(row.get("path", ""))]
            elif status.startswith("ok_zip_extracted") and kind == "zip":
                zip_path = Path(row.get("path", ""))
                extract_dir = zip_path.with_suffix("")
                if extract_dir.exists():
                    src_paths = sorted(extract_dir.rglob("*.pdf"))
            else:
                skipped += 1
                continue
            if not src_paths:
                skipped += 1
                continue
            for src in src_paths:
                if not src.exists() or src.suffix.lower() != ".pdf":
                    skipped += 1
                    continue
                if only_prova_gabarito and not is_prova_gabarito_row(row, src):
                    skipped += 1
                    continue
                if min_year is not None:
                    year = relevant_year_for_row(row, src)
                    if year is None or year < min_year:
                        skipped += 1
                        continue
                digest = file_sha1(src)
                if digest in seen_hashes:
                    skipped += 1
                    continue
                seen_hashes.add(digest)
                dest = unique_path(OUTPUT / normalized_name(row, src))
                shutil.copy2(src, dest)
                copied += 1
                rows_out.append(
                    {
                        "original_path": str(src),
                        "normalized_path": str(dest),
                        "source": row.get("source", ""),
                        "url": row.get("url", ""),
                        "label": row.get("label", ""),
                    }
                )

    map_path = OUTPUT / "_mapa_renomeacao.csv"
    with map_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["original_path", "normalized_path", "source", "url", "label"])
        writer.writeheader()
        writer.writerows(rows_out)

    print(f"copiados={copied}")
    print(f"ignorados={skipped}")
    print(f"saida={OUTPUT}")
    print(f"mapa={map_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
