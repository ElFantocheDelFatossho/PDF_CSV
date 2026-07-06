from __future__ import annotations

import csv
from pathlib import Path

from provas_ai.models import AssetRecord, QuestionRecord
from provas_ai.review import write_pre_export_review


def _question(**overrides: object) -> QuestionRecord:
    data = {
        "codigo_questao": "EN2020-P1-Q01",
        "banca": "ENEM",
        "aplicacao": "2020",
        "arquivo_origem": "fixture.pdf",
        "pagina": 3,
        "numero_original": "1",
        "enunciado": "Questao com imagem.",
        "alternativas": {"A": "um", "B": "dois", "C": "tres", "D": "quatro"},
        "resposta_correta": "A",
        "resolucao_html": "<p>Resolucao.</p>",
        "status_validacao": "auto_valid",
        "taxonomia_area": "Linguagens",
        "taxonomia_disciplina": "Português",
        "taxonomia_assunto": "Gêneros textuais: artigos de opinião, crônicas, reportagens e resenhas",
        "competencia": "Competência 1",
        "habilidade": "H1",
        "dificuldade": "Média",
    }
    data.update(overrides)
    return QuestionRecord(**data)  # type: ignore[arg-type]


def _asset(local_path: Path) -> AssetRecord:
    return AssetRecord(
        asset_id="enem:p3:img1",
        source_pdf="fixture.pdf",
        page=3,
        kind="native_image",
        local_path=str(local_path),
        url="",
        sha1="sha1",
        width=100,
        height=80,
        bbox=[10, 20, 110, 100],
    )


def _read_manifest(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file, delimiter=";"))


def test_review_index_accepts_local_image_path_outside_review_dir(tmp_path: Path) -> None:
    image_path = tmp_path / "assets" / "page" / "p003_img01.jpeg"
    image_path.parent.mkdir(parents=True)
    image_path.write_bytes(b"fake image")
    question = _question(imagem_url=[str(image_path)], tem_imagem=True)

    summary = write_pre_export_review(tmp_path, [question], assets=[])

    assert summary["review_rows"] == 1
    index_html = (tmp_path / "revisao_pre_export" / "index.html").read_text(encoding="utf-8")
    assert "../assets/page/p003_img01.jpeg" in index_html


def test_review_matches_question_image_by_local_asset_path(tmp_path: Path) -> None:
    image_path = tmp_path / "assets" / "page" / "p003_img01.jpeg"
    image_path.parent.mkdir(parents=True)
    image_path.write_bytes(b"fake image")
    question = _question(imagem_url=[str(image_path)], tem_imagem=True)

    summary = write_pre_export_review(tmp_path, [question], assets=[_asset(image_path)])

    rows = _read_manifest(tmp_path / "revisao_pre_export" / "manifesto_revisao.csv")
    question_row = next(row for row in rows if row["codigo_questao"] == "EN2020-P1-Q01")
    assert question_row["asset_id"] == "enem:p3:img1"
    assert "imagem_sem_asset_localizado_no_manifesto" not in question_row["issues"]
    assert not any("asset_sem_questao_segura" in row["issues"] for row in rows)
    assert summary["ignored_orphan_assets"] == 0
