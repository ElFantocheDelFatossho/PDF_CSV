from __future__ import annotations

import re
from pathlib import Path

from .utils import first_year, norm_key


BANK_PREFIXES = {
    "ENEM": "EN",
    "FUVEST": "FV",
    "UNICAMP": "UNCP",
    "UNESP": "UNSP",
    "UNIFESP": "UNFP",
    "MACKENZIE": "MK",
    "FGV": "FGV",
    "FATEC": "FTC",
    "ENCCEJA": "ENC",
    "SANTA_CASA": "SC",
    "ALBERT_EINSTEIN": "AA",
    "FAMEMA": "FMM",
    "FAMERP": "FMRP",
}


def question_number_from_code(code: str, row_index: int = 0) -> int:
    matches = re.findall(r"Q?(\d{1,4})", (code or "").upper())
    if matches:
        return int(matches[-1])
    return max(1, row_index)


def _prefix_for_banca(banca: str, source: Path | None = None) -> str:
    source_text = norm_key(" ".join(source.parts)) if source else ""
    key = norm_key(banca) or source_text
    aliases = {
        "COMVEST": "UNICAMP",
        "EINSTEIN": "ALBERT_EINSTEIN",
        "ALBERT": "ALBERT_EINSTEIN",
        "SANTA_CASA_SP": "SANTA_CASA",
        "FACULDADE_SANTA_CASA": "SANTA_CASA",
    }
    for needle, canonical in aliases.items():
        if needle in key or needle in source_text:
            return BANK_PREFIXES[canonical]
    for needle, prefix in BANK_PREFIXES.items():
        if needle in key or needle in source_text:
            return prefix
    fallback = re.sub(r"[^A-Z0-9]", "", key)[:6]
    return fallback or "QUEST"


def _phase_fragment(banca: str, source: Path | None = None) -> str:
    blob = norm_key(" ".join([banca or "", " ".join(source.parts) if source else ""]))
    prefix = _prefix_for_banca(banca, source)

    if prefix == "EN":
        parts: list[str] = []
        if any(marker in blob for marker in ["DIA_2", "D2", "PROVA_2", "P2"]):
            parts.append("P2")
        elif any(marker in blob for marker in ["DIA_1", "D1", "PROVA_1", "P1"]):
            parts.append("P1")
        caderno = re.search(r"(?:CADERNO|CAD|C)\D*([1-9]\d?)", blob)
        if caderno:
            parts.append(caderno.group(1))
        return "-".join(parts)

    if prefix == "FV":
        if any(marker in blob for marker in ["FASE_2_DIA_1", "F2D1", "2_DIA_1"]):
            return "F2D1"
        if any(marker in blob for marker in ["FASE_2_DIA_2", "F2D2", "2_DIA_2"]):
            return "F2D2"
        if any(marker in blob for marker in ["FASE_2", "F2"]):
            return "F2"
        if any(marker in blob for marker in ["FASE_1", "F1"]):
            return "F1"

    if prefix in {"UNCP", "UNSP"}:
        if any(marker in blob for marker in ["FASE_2", "F2"]):
            return "F2"
        if any(marker in blob for marker in ["FASE_1", "F1"]):
            return "F1"

    if prefix == "UNFP":
        if any(marker in blob for marker in ["MISTO_DIA_2", "M2", "DIA_2"]):
            return "M2"
        if any(marker in blob for marker in ["MISTO_DIA_1", "M1", "DIA_1"]):
            return "M1"

    if prefix in {"MK", "FTC"}:
        if any(marker in blob for marker in ["2S", "SEGUNDO_SEMESTRE", "SEMESTRAL_2"]):
            return "2S"
        if any(marker in blob for marker in ["1S", "PRIMEIRO_SEMESTRE", "SEMESTRAL", "SEMESTRAL_1"]):
            return "1S"

    if prefix == "FGV":
        if any(marker in blob for marker in ["OBJETIVA", "OBJETIVAS", "OBJ"]):
            return "OBJ"

    if prefix == "ENC":
        if any(marker in blob for marker in ["REGULAR", "REG"]):
            return "REG"

    return ""


def standard_question_code(
    code: str,
    banca: str,
    aplicacao: str,
    row_index: int = 0,
    source: Path | None = None,
) -> str:
    number = question_number_from_code(code, row_index)
    year = first_year(aplicacao) or first_year(code) or (first_year(" ".join(source.parts)) if source else "")
    prefix = _prefix_for_banca(banca, source)
    phase = _phase_fragment(banca, source)
    middle = f"{year}-{phase}" if year and phase else year or phase
    return "-".join(part for part in [f"{prefix}{middle}" if middle else prefix, f"Q{number:02d}"] if part)
