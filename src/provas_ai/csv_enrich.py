from __future__ import annotations

import csv
from pathlib import Path

from .ai_enrich import enrich_questions_with_gemini
from .codes import question_number_from_code, standard_question_code
from .exporter import DEFAULT_COLUMNS, write_platform_csv
from .models import QuestionRecord
from .taxonomy import TaxonomyCatalog, infer_application_from_path, infer_banca_from_path
from .utils import norm_key, read_csv_rows


def _header(path: Path) -> list[str]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter=";")
        return next(reader, DEFAULT_COLUMNS)


def _infer_banca_from_csv_path(path: Path, catalog: TaxonomyCatalog) -> str:
    guessed = infer_banca_from_path(path, catalog)
    blob = norm_key(path.stem)
    if "ALBERT_EINSTEIN" in blob or "EINSTEIN" in blob:
        return catalog.canonical_banca("Albert Einstein")
    return guessed


def standardize_question_code(code: str, banca: str, aplicacao: str, row_index: int, source: Path) -> str:
    return standard_question_code(code, banca, aplicacao, row_index=row_index, source=source)


def _alternatives(row: dict[str, str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for letter, column in [
        ("A", "alternativa_a"),
        ("B", "alternativa_b"),
        ("C", "alternativa_c"),
        ("D", "alternativa_d"),
        ("E", "alternativa_e"),
    ]:
        value = (row.get(column, "") or "").strip()
        if value:
            out[letter] = value
    return out


def _row_to_question(row: dict[str, str], source: Path, row_index: int, catalog: TaxonomyCatalog) -> QuestionRecord:
    banca = (row.get("banca", "") or "").strip() or _infer_banca_from_csv_path(source, catalog)
    aplicacao = (row.get("aplicacao", "") or "").strip() or infer_application_from_path(source)
    codigo = standardize_question_code(row.get("codigo_questao", ""), banca, aplicacao, row_index, source)
    resposta = (row.get("alternativa_correta", "") or "").strip().upper()[:1]
    alternatives = _alternatives(row)
    if resposta and resposta not in alternatives:
        resposta = ""

    return QuestionRecord(
        codigo_questao=codigo,
        banca=banca,
        aplicacao=aplicacao,
        arquivo_origem=str(source),
        pagina=0,
        numero_original=str(question_number_from_code(row.get("codigo_questao", ""), row_index)),
        enunciado=(row.get("enunciado", "") or "").strip(),
        texto_complementar=(row.get("texto_complementar_html", "") or "").strip(),
        resolucao_html=(row.get("resolucao_html", "") or "").strip(),
        imagem_url=[
            item.strip()
            for item in (row.get("imagem_url", "") or "").split("|")
            if item.strip()
        ],
        alternativas=alternatives,
        resposta_correta=resposta,
        taxonomia_area=(row.get("categoria", "") or "").strip(),
        taxonomia_disciplina=(row.get("subcategoria", "") or "").strip(),
        taxonomia_assunto=(row.get("assunto", "") or "").strip(),
        competencia=(row.get("competencia", "") or "").strip(),
        habilidade=(row.get("habilidade", "") or "").strip(),
        dificuldade=(row.get("dificuldade", "") or "").strip(),
        tem_imagem=bool((row.get("imagem_url", "") or "").strip()),
        status_validacao="needs_review",
    )


def enrich_platform_csv(
    input_path: Path,
    output_path: Path,
    taxonomy_dir: Path | None = None,
    model: str | None = None,
    openai_model: str | None = None,
    provider: str | None = None,
    batch_size: int = 4,
    limit: int = 0,
    force: bool = True,
    workers: int = 0,
) -> list[QuestionRecord]:
    catalog = TaxonomyCatalog.load(taxonomy_dir)
    rows = list(read_csv_rows(input_path))
    questions = [_row_to_question(row, input_path, idx, catalog) for idx, row in enumerate(rows, start=1)]
    enriched = enrich_questions_with_gemini(
        questions,
        taxonomy_dir=taxonomy_dir,
        model=model,
        batch_size=batch_size,
        limit=limit,
        force=force,
        workers=workers,
        provider=provider,
        openai_model=openai_model,
    )
    columns = _header(input_path)
    write_platform_csv(output_path, enriched, columns)
    return enriched
