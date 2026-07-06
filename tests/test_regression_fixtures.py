from __future__ import annotations

import csv
from pathlib import Path

import pytest

from provas_ai.cli import _merge_fallback_questions
from provas_ai.exporter import DEFAULT_COLUMNS, mark_duplicate_question_codes, read_assets_manifest, read_questions_jsonl, write_platform_csv
from provas_ai.models import AssetRecord, QuestionRecord
from provas_ai.parser import build_question_asset_map, parse_marked_text_questions, parse_pdf_questions
from provas_ai.review import normalize_question_images

from .regression_metrics import ROOT, assert_no_regression, load_baseline, run_metrics


@pytest.mark.parametrize("fixture_name", ["UNICAMP", "ENEM", "FUVEST", "UERJ"])
def test_real_fixture_metrics_do_not_regress(fixture_name: str) -> None:
    fixture = load_baseline()["fixtures"][fixture_name]
    run_dir = ROOT / fixture["run_dir"]
    if not run_dir.exists():
        pytest.skip(f"fixture ausente: {run_dir}")

    actual = run_metrics(run_dir)
    assert_no_regression(actual, fixture["metrics"])


def test_unicamp_q13_q14_layout_order_and_bbox() -> None:
    pdf = ROOT / "saida" / "ui_pdf" / "UNICAMP_2026_F1_PROVA_1783271139782_591c62a8" / "UNICAMP_2026_F1_PROVA.pdf"
    if not pdf.exists():
        pytest.skip(f"PDF fixture ausente: {pdf}")

    records = parse_pdf_questions(pdf, start_page=6, limit_pages=1)
    numbers = [record.numero_original for record in records[:3]]
    assert numbers == ["13", "14", "15"]
    q13 = next(record for record in records if record.numero_original == "13")
    q14 = next(record for record in records if record.numero_original == "14")
    assert q13.bbox and q13.layout_column == 0
    assert q14.bbox and q14.layout_column == 1
    assert "alternativas_visuais_revisar" in q13.observacoes


def _fuvest_2026_e2e_run_dir() -> Path:
    return ROOT / "saida" / "ui_pdf" / "FUVEST_2026_FUVEST2026_FASE1_PROVA_V1_1783298175131_2f607bb5"


def _page_assets_from_manifest(run_dir: Path) -> tuple[Path, list[AssetRecord], dict[int, list[str]], dict[int, dict[str, list[str]]]]:
    pdf = run_dir / "FUVEST_2026_FUVEST2026_FASE1_PROVA_V1.pdf"
    assets = read_assets_manifest(run_dir / "assets_manifest.csv")
    page_assets: dict[int, list[str]] = {}
    for asset in assets:
        if asset.kind != "page_raster" and (asset.url or asset.local_path):
            page_assets.setdefault(asset.page, []).append(asset.url or asset.local_path)
    question_assets = build_question_asset_map(pdf, assets)
    return pdf, assets, page_assets, question_assets


def test_fuvest_2026_braced_markers_have_layout_bbox_and_assets() -> None:
    run_dir = _fuvest_2026_e2e_run_dir()
    if not run_dir.exists():
        pytest.skip(f"fixture ausente: {run_dir}")

    pdf, _assets, page_assets, question_assets = _page_assets_from_manifest(run_dir)
    assert sum(len(refs) for page in question_assets.values() for refs in page.values()) > 0

    records = parse_pdf_questions(
        pdf,
        start_page=1,
        limit_pages=5,
        page_assets=page_assets,
        question_assets=question_assets,
    )
    by_number = {record.numero_original: record for record in records}

    assert by_number["04"].bbox and by_number["04"].layout_column == 0
    assert by_number["05"].bbox and by_number["05"].layout_column == 1
    assert by_number["10"].bbox and by_number["10"].layout_column == 0
    assert by_number["05"].imagem_url
    assert by_number["10"].imagem_url


def test_document_ai_questions_inherit_fallback_layout_and_image_assets(tmp_path: Path) -> None:
    run_dir = _fuvest_2026_e2e_run_dir()
    if not run_dir.exists():
        pytest.skip(f"fixture ausente: {run_dir}")

    pdf, assets, page_assets, question_assets = _page_assets_from_manifest(run_dir)
    marked_text = (run_dir / "document_ai_text.txt").read_text(encoding="utf-8")
    primary = parse_marked_text_questions(
        pdf,
        marked_text,
        page_assets=page_assets,
        question_assets=question_assets,
    )
    fallback = parse_pdf_questions(
        pdf,
        start_page=1,
        limit_pages=5,
        page_assets=page_assets,
        question_assets=question_assets,
    )

    merged, recovered = _merge_fallback_questions(primary, fallback)
    by_number = {record.numero_original: record for record in merged}

    assert recovered == 0
    assert by_number["04"].bbox and by_number["04"].layout_column == 0
    assert by_number["05"].bbox and by_number["05"].layout_column == 1
    assert by_number["10"].bbox and by_number["10"].layout_column == 0
    assert by_number["05"].imagem_url
    assert by_number["10"].imagem_url

    summary = normalize_question_images(tmp_path, merged, assets)
    assert summary["composed_questions"] >= 1
    assert any(record.imagem_url for record in merged)


def test_duplicate_question_codes_are_blocked_before_csv(tmp_path: Path) -> None:
    q1 = QuestionRecord(
        codigo_questao="UNCP2026-F1-Q13",
        banca="UNICAMP",
        aplicacao="2026",
        arquivo_origem="fixture.pdf",
        pagina=6,
        numero_original="13",
        enunciado="Questao duplicada um",
        alternativas={"A": "a", "B": "b", "C": "c", "D": "d"},
        hash_origem="a",
    )
    q2 = QuestionRecord(
        codigo_questao="UNCP2026-F1-Q13",
        banca="UNICAMP",
        aplicacao="2026",
        arquivo_origem="fixture.pdf",
        pagina=7,
        numero_original="13",
        enunciado="Questao duplicada dois",
        alternativas={"A": "a", "B": "b", "C": "c", "D": "d"},
        hash_origem="b",
    )

    changed = mark_duplicate_question_codes([q1, q2])
    assert changed == 2
    assert q1.status_validacao == "codigo_duplicado"
    assert q2.status_validacao == "codigo_duplicado"
    assert q1.codigo_questao != q2.codigo_questao
    assert "codigo_duplicado" in q1.observacoes

    csv_path = tmp_path / "questoes.csv"
    write_platform_csv(csv_path, [q1, q2], DEFAULT_COLUMNS)
    lines = csv_path.read_text(encoding="utf-8-sig").splitlines()
    codes = [line.split(";", 1)[0] for line in lines[1:] if line.strip()]
    assert len(codes) == len(set(codes))


def test_fixture_export_rewrites_duplicate_codes(tmp_path: Path) -> None:
    fixture = load_baseline()["fixtures"]["UNICAMP"]
    run_dir = ROOT / fixture["run_dir"]
    if not run_dir.exists():
        pytest.skip(f"fixture ausente: {run_dir}")

    questions = read_questions_jsonl(run_dir / "questions_platform.jsonl")
    original_codes = [question.codigo_questao for question in questions]
    assert len(original_codes) > len(set(original_codes))

    csv_path = tmp_path / "questoes_para_banco.csv"
    write_platform_csv(csv_path, questions, DEFAULT_COLUMNS)
    with csv_path.open("r", encoding="utf-8-sig", newline="") as file:
        codes = [row["codigo_questao"] for row in csv.DictReader(file, delimiter=";")]
    assert len(codes) == len(set(codes))
    assert any("DUP" in code for code in codes)
