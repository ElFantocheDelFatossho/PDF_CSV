from __future__ import annotations

from collections import Counter
from pathlib import Path

from .exporter import read_questions_jsonl
from .review import _missing_text_context
from .taxonomy import TaxonomyCatalog
from .utils import write_json


def audit_questions(input_path: Path, output_path: Path, taxonomy_dir: Path | None = None) -> dict[str, object]:
    catalog = TaxonomyCatalog.load(taxonomy_dir)
    questions = read_questions_jsonl(input_path)
    status_counts = Counter(q.status_validacao for q in questions)
    missing_alternatives = 0
    missing_enunciado = 0
    invalid_banca_app = 0
    invalid_subject = 0
    invalid_skill = 0
    with_images = 0
    image_bbox_associations = 0
    image_page_unique_associations = 0
    image_blocked = 0
    missing_text_context = 0

    for question in questions:
        if not {"A", "B", "C", "D"}.issubset(question.alternativas):
            missing_alternatives += 1
        if not question.enunciado.strip():
            missing_enunciado += 1
        if question.imagem_url:
            with_images += 1
        observations = question.observacoes or ""
        if "imagem associada por bbox" in observations or "imagem associada com trava de contexto" in observations:
            image_bbox_associations += 1
        if "imagem associada por pagina unica" in observations:
            image_page_unique_associations += 1
        if "imagem da pagina bloqueada" in observations:
            image_blocked += 1
        if _missing_text_context(question):
            missing_text_context += 1
        if not catalog.has_banca_application(question.banca, question.aplicacao):
            invalid_banca_app += 1
        if not catalog.validate_subject(
            question.taxonomia_area, question.taxonomia_disciplina, question.taxonomia_assunto
        ):
            invalid_subject += 1
        if not catalog.validate_skill(question.taxonomia_area, question.competencia, question.habilidade):
            invalid_skill += 1

    total = len(questions)
    data = {
        "total_questions": total,
        "status_counts": dict(status_counts),
        "missing_enunciado": missing_enunciado,
        "missing_required_alternatives": missing_alternatives,
        "with_images": with_images,
        "image_bbox_associations": image_bbox_associations,
        "image_page_unique_associations": image_page_unique_associations,
        "image_blocked_without_safe_context": image_blocked,
        "missing_text_context_for_dependent_prompt": missing_text_context,
        "invalid_banca_application": invalid_banca_app,
        "invalid_subject_taxonomy": invalid_subject,
        "invalid_skill_taxonomy": invalid_skill,
        "schema_like_valid_rate": round(status_counts.get("auto_valid", 0) / total, 4) if total else 0,
    }
    write_json(output_path, data)
    return data
