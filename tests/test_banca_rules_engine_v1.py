from __future__ import annotations

import json
from pathlib import Path

import pytest

from provas_ai.banca_rules_engine_v1 import BancaLearnModel


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_PATH = ROOT / "tests" / "fixtures" / "banca_learn_test_data.json"


def load_cases() -> list[dict]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["cases"]


def test_model_loads_seeded_bancas_and_legacy_lookup() -> None:
    model = BancaLearnModel()
    assert model.dataset_version == "1.0.0"
    assert set(model.metadata["seeded_bancas"]) == {"UNICAMP", "FUVEST", "UERJ"}
    assert model.resolve_banca(" fundação universitária para o vestibular ") == "FUVEST"
    assert model.resolve_banca("  uérj2025 ") == "UERJ"
    assert model.legacy_pattern("Fuvest")["banca"] == "FUVEST"


@pytest.mark.parametrize("case", load_cases(), ids=lambda item: item["id"])
def test_predictions_match_seed_cases(case: dict) -> None:
    model = BancaLearnModel()
    question_data = case["question_data"]
    banca_hint = case["banca_hint"]
    expectations = case["expectations"]

    resolved_banca = model.resolve_banca(banca_hint)
    if "resolved_banca" in expectations:
        assert resolved_banca == expectations["resolved_banca"]

    layout = model.predict_layout(question_data, banca_hint=banca_hint)
    duplicate = model.predict_duplicate_risk(question_data, banca_hint=banca_hint)
    status = model.predict_status(
        question_data,
        banca_hint=banca_hint,
        layout_prediction=layout,
        duplicate_prediction=duplicate,
    )

    if "layout" in expectations:
        assert layout.predicted_layout == expectations["layout"]
    if "min_layout_confidence" in expectations:
        assert layout.confidence_score >= expectations["min_layout_confidence"]
    if "status" in expectations:
        assert status.predicted_status == expectations["status"]
    if "min_status_confidence" in expectations:
        assert status.confidence_score >= expectations["min_status_confidence"]
    if "max_duplicate_risk" in expectations:
        assert duplicate.risk_score <= expectations["max_duplicate_risk"]
    if "min_duplicate_risk" in expectations:
        assert duplicate.risk_score >= expectations["min_duplicate_risk"]


def test_unknown_banca_abstains_to_needs_review() -> None:
    model = BancaLearnModel()
    question = {
        "banca": "BANCA DESCONHECIDA",
        "enunciado": "Questao sem seed de banca.",
        "alternativas": {"A": "x", "B": "y"},
    }
    prediction = model.predict_status(question)
    assert prediction.banca == "UNKNOWN"
    assert prediction.predicted_status == "needs_review"
    assert prediction.automation_recommendation == "human_review"
    assert prediction.confidence_score == 60


def test_invalid_confidence_scale_is_rejected(tmp_path: Path) -> None:
    invalid_path = tmp_path / "invalid_patterns.json"
    invalid_path.write_text(
        json.dumps(
            {
                "schema_version": "banca_patterns_v1",
                "dataset_version": "1.0.0",
                "confidence_scale": "0-1",
                "metadata": {
                    "advisory_cutoffs": {
                        "automatic_candidate": 90,
                        "human_review_default": 75,
                        "abstain_below": 60,
                    }
                },
                "banca_patterns": {},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="confidence_scale"):
        BancaLearnModel(patterns_path=invalid_path)
