from __future__ import annotations

import csv
from pathlib import Path

from provas_ai.exporter import DEFAULT_COLUMNS, write_platform_csv
from provas_ai.models import QuestionRecord
from provas_ai.review import write_pre_export_review
from provas_ai.taxonomy import REAL_TAXONOMY_OBSERVATION, TaxonomyCatalog


def _valid_question(**overrides: object) -> QuestionRecord:
    data = {
        "codigo_questao": "TAX2026-Q01",
        "banca": "FUVEST",
        "aplicacao": "2026",
        "arquivo_origem": "fixture.pdf",
        "pagina": 1,
        "numero_original": "1",
        "enunciado": "Texto com Ciencias, maca, coracao, acao e frequencia.",
        "alternativas": {"A": "maca", "B": "coracao", "C": "acao", "D": "frequencia", "E": "opcao"},
        "resposta_correta": "A",
        "resolucao_html": "<p>Resolucao completa.</p>",
        "status_validacao": "auto_valid",
        "taxonomia_area": "Ciências da Natureza",
        "taxonomia_disciplina": "Biologia",
        "taxonomia_assunto": "Citologia: Bioenergética",
        "competencia": "Competência 1",
        "habilidade": "H1",
        "dificuldade": "Média",
    }
    data.update(overrides)
    return QuestionRecord(**data)  # type: ignore[arg-type]


def test_real_taxonomy_loads_admin_json_and_banca_csv_supplement() -> None:
    catalog = TaxonomyCatalog.load_real()

    assert catalog.advisory_only is True
    assert catalog.extracted_at == "2026-06-19T05:23:55.162Z"
    assert catalog.has_banca_application("FUVEST", "2026")
    assert catalog.has_banca_application("ENCCEJA", "2024")
    assert not catalog.has_banca_application("ITA", "2025")


def test_legacy_taxonomy_load_does_not_fallback_to_real_snapshot_by_default(tmp_path: Path) -> None:
    catalog = TaxonomyCatalog.load(tmp_path)

    assert catalog.advisory_only is False
    assert catalog.subjects == set()
    assert catalog.skills == set()
    assert catalog.banca_applications == set()


def test_real_taxonomy_validates_subject_and_skill_by_category() -> None:
    catalog = TaxonomyCatalog.load_real()

    assert catalog.validate_subject("Ciências da Natureza", "Biologia", "Citologia: Bioenergética")
    assert not catalog.validate_subject("Ciências da Natureza", "Biologia", "Assunto Inventado")
    assert catalog.validate_skill("Ciências da Natureza", "Competência 2", "H5")
    assert not catalog.validate_skill("Ciências da Natureza", "Competência 2", "H10")
    assert catalog.validate_skill("Ciências Humanas", "Competência 2", "H10")


def test_real_taxonomy_rollout_marks_observation_without_blocking(tmp_path: Path) -> None:
    question = _valid_question(
        banca="ITA",
        aplicacao="2025",
        taxonomia_assunto="Assunto Inventado",
        competencia="Competência 2",
        habilidade="H10",
    )

    write_pre_export_review(tmp_path, [question])

    assert REAL_TAXONOMY_OBSERVATION in question.observacoes
    manifest = tmp_path / "revisao_pre_export" / "manifesto_revisao.csv"
    with manifest.open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=";"))
    assert rows[0]["review_status"] == "aprovada_pre_export"
    assert "taxonomia_fora_do_catalogo" not in rows[0]["issues"]
    assert "competencia_habilidade_fora_do_catalogo" not in rows[0]["issues"]


def test_platform_csv_preserves_portuguese_accents_without_replacement_question_marks(tmp_path: Path) -> None:
    question = _valid_question(
        enunciado="Texto com Ciências, maçã, coração, ação e frequência.",
        alternativas={
            "A": "maçã correta",
            "B": "coração incorreto",
            "C": "ação incompleta",
            "D": "frequência baixa",
            "E": "opção restante",
        },
        resolucao_html="<p>Resolução com acentuação preservada.</p>",
    )
    csv_path = tmp_path / "questoes.csv"

    write_platform_csv(csv_path, [question], DEFAULT_COLUMNS)

    raw = csv_path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert "Ciências" in text
    assert "maçã" in text
    assert "coração" in text
    assert "Resolução" in text
    assert "?" not in text
