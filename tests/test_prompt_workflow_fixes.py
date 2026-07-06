from __future__ import annotations

import csv
import json
from pathlib import Path

from provas_ai.ai_enrich import (
    ENRICH_SCHEMA,
    _apply_deterministic_overrides,
    _apply_manual_overrides,
    _manual_overrides,
    _prompt,
)
from provas_ai.models import QuestionRecord
from provas_ai.openai_provider import _text_format
from provas_ai.review import write_pre_export_review
from provas_ai.taxonomy import TaxonomyCatalog


def _question(**overrides: object) -> QuestionRecord:
    data = {
        "codigo_questao": "FIX2026-Q01",
        "banca": "FUVEST",
        "aplicacao": "2026",
        "arquivo_origem": "fixture.pdf",
        "pagina": 1,
        "numero_original": "1",
        "enunciado": "Enunciado completo.",
        "alternativas": {"A": "um", "B": "dois", "C": "tres", "D": "quatro"},
        "resposta_correta": "A",
        "resolucao_html": "<p>Resolucao.</p>",
        "hash_origem": "hash-fixture",
        "status_validacao": "auto_valid",
        "taxonomia_area": "Ciências da Natureza",
        "taxonomia_disciplina": "Biologia",
        "taxonomia_assunto": "Citologia: Bioenergética",
        "competencia": "Competência 1",
        "habilidade": "H1",
        "dificuldade": "Média",
        "observacoes": "",
    }
    data.update(overrides)
    return QuestionRecord(**data)  # type: ignore[arg-type]


def test_low_ai_confidence_enters_review_gate(tmp_path: Path) -> None:
    question = _question(observacoes="ia_confianca=0.25")

    write_pre_export_review(tmp_path, [question])

    manifest = tmp_path / "revisao_pre_export" / "manifesto_revisao.csv"
    with manifest.open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=";"))
    assert "ia_baixa_confianca_revisar" in rows[0]["issues"]
    assert rows[0]["review_status"] == "revisar_ia"


def test_manual_answer_override_by_hash(monkeypatch, tmp_path: Path) -> None:
    overrides_path = tmp_path / "answer_overrides.json"
    overrides_path.write_text(
        json.dumps(
            {
                "hash-fixture": {
                    "letter": "C",
                    "note": "gabarito ajustado por revisao humana",
                    "resolucao": "<p>Resolucao revisada.</p>",
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("provas_ai.ai_enrich._OVERRIDES_PATH", overrides_path)
    _manual_overrides.cache_clear()
    question = _question(resposta_correta="A", resolucao_html="<p>Antiga.</p>")

    try:
        changed = _apply_manual_overrides(question)
    finally:
        _manual_overrides.cache_clear()

    assert changed is True
    assert question.resposta_correta == "C"
    assert question.resolucao_html == "<p>Resolucao revisada.</p>"
    assert "gabarito ajustado por revisao humana" in question.observacoes


def test_openai_structured_output_uses_strict_schema() -> None:
    text_format = _text_format("questoes_enriquecimento", ENRICH_SCHEMA)

    schema_format = text_format["format"]
    assert schema_format["strict"] is True
    assert schema_format["schema"]["additionalProperties"] is False
    assert schema_format["schema"]["properties"]["items"]["items"]["additionalProperties"] is False


def test_enrichment_prompt_includes_few_shot_before_questions() -> None:
    catalog = TaxonomyCatalog(
        subjects={("Ciencias Humanas", "Economia e Politica", "Sistema Tributario e Fiscal")},
        skills={("Ciencias Humanas", "Competencia 5", "H25")},
    )

    prompt = _prompt([_question()], catalog)

    assert "EXEMPLO_ENTRADA:" in prompt
    assert '"codigo_questao":"EX_Q01"' in prompt
    assert prompt.index("EXEMPLO_SAIDA_ESPERADA:") < prompt.index("QUESTOES:")


def test_deterministic_override_logs_hash_for_json_migration(capsys) -> None:
    question = _question(
        enunciado="Considere p(x)=x3-3x+7=0 com raizes a, b e c. Calcule (a+1)(b+1)(c+1).",
        alternativas={"A": "-9", "B": "9", "C": "0", "D": "7"},
        resposta_correta="B",
        hash_origem="hash-algebra-fixture",
    )

    changed = _apply_deterministic_overrides(question)
    output = capsys.readouterr().out

    assert changed is True
    assert question.resposta_correta == "A"
    assert (
        "OVERRIDE_HASH: hash_origem='hash-algebra-fixture' "
        "override=gabarito_algebrica_x3-3x+7"
    ) in output
