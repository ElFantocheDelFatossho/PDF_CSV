from __future__ import annotations

import csv
import html
import json
import os
import re
import shutil
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .assets import maybe_upload_cloudinary
from .exporter import DEFAULT_COLUMNS, question_to_platform_row
from .models import AssetRecord, QuestionRecord
from .statuses import critical_issue_prefixes, is_critical_status, known_status
from .taxonomy import REAL_TAXONOMY_OBSERVATION, TaxonomyCatalog
from .utils import ensure_dir, file_sha1, slug, unique_path, write_json


@dataclass(frozen=True)
class ReviewLimits:
    max_width: int = 1200
    max_formula_height: int = 80
    max_visual_height: int = 800


REVIEW_COLUMNS = [
    "codigo_questao",
    "numero_original",
    "pagina",
    "stage",
    "review_status",
    "issues",
    "suggested_action",
    "banca",
    "aplicacao",
    "categoria",
    "subcategoria",
    "assunto",
    "competencia",
    "habilidade",
    "dificuldade",
    "tem_imagem",
    "imagem_url",
    "asset_id",
    "asset_kind",
    "asset_local_path",
    "review_local_path",
    "asset_url",
    "width",
    "height",
    "bbox",
    "observacoes",
]


CONTEXT_DEPENDENT_RE = re.compile(
    r"\b("
    r"the\s+(?:text|passage|article|excerpt|reading)|"
    r"this\s+(?:text|passage|article|excerpt)|"
    r"according\s+to\s+(?:the\s+)?(?:text|passage|article|excerpt)|"
    r"the\s+text\s+(?:discusses|states|suggests|implies|mentions|addresses)|"
    r"reading\s+of\s+the\s+(?:first|second|third|fourth|fifth|\d+(?:st|nd|rd|th))\s+paragraph|"
    r"(?:first|second|third|fourth|fifth|\d+(?:st|nd|rd|th))\s+paragraph|"
    r"o\s+(?:texto|trecho|fragmento|paragrafo)|"
    r"este\s+(?:texto|trecho|fragmento|paragrafo)|"
    r"esse\s+(?:texto|trecho|fragmento|paragrafo)|"
    r"com\s+base\s+no\s+(?:texto|trecho|fragmento)|"
    r"de\s+acordo\s+com\s+o\s+(?:texto|trecho|fragmento)|"
    r"segundo\s+o\s+(?:texto|trecho|fragmento)|"
    r"no\s+(?:texto|trecho|fragmento),|"
    r"el\s+texto|este\s+texto|segun\s+el\s+texto|en\s+el\s+texto|"
    r"(?:primer|segundo|tercer|cuarto|quinto)\s+parrafo"
    r")\b"
)
INLINE_CONTEXT_QUOTE_RE = re.compile(r"[\"'“”‘’«»]([^\"'“”‘’«»]{20,})[\"'“”‘’«»]")


def _plain_text(value: str) -> str:
    value = re.sub(r"(?i)<br\s*/?>", " ", value or "")
    value = re.sub(r"(?is)<[^>]+>", " ", value)
    value = html.unescape(value)
    normalized = unicodedata.normalize("NFKD", value.lower())
    value = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", value).strip()


ORPHAN_ASSET_NOISE_RE = re.compile(
    r"\b("
    r"logo|cabecalho|header|rodape|footer|barcode|codigo|gabarito|cartao|folha|"
    r"capa|instrucoes|instrucao|nome|identidade|assinatura|fundacao|universitaria|"
    r"vestibular|fuvest|usp|reserva|000/000|caixa"
    r")\b"
)
QUESTION_ASSET_NOISE_RE = re.compile(
    r"\b("
    r"logo|logotipo|cabecalho|header|rodape|footer|barcode|cartao|folha|"
    r"capa|instrucoes|instrucao|nome|identidade|assinatura|marca_dagua|watermark"
    r")\b"
)
QUESTION_COMPOSITE_KIND = "question_composite"


def _asset_hint(asset: AssetRecord) -> str:
    return _plain_text(
        " ".join(
            [
                str(asset.asset_id or ""),
                str(asset.kind or ""),
                str(asset.detector or ""),
                str(asset.role_hint or ""),
                str(asset.notes or ""),
                Path(str(asset.local_path or "")).name,
            ]
        )
    )


def should_ignore_unassigned_asset(asset: AssetRecord) -> bool:
    """Descarta recortes de layout que nao pertencem a uma questao segura."""
    kind = str(asset.kind or "").strip().lower()
    if kind == "page_raster":
        return True
    if not (asset.url or asset.local_path):
        return True

    try:
        page = int(asset.page or 0)
    except (TypeError, ValueError):
        page = 0
    if page <= 1:
        return True

    hint = _asset_hint(asset)
    if "manual_image_removed" in hint:
        return True
    if "merged_into_question_composite" in hint:
        return True
    if ORPHAN_ASSET_NOISE_RE.search(hint):
        return True

    width = int(asset.width or 0)
    height = int(asset.height or 0)
    if width and height:
        ratio = width / max(height, 1)
        if height <= 90 and width >= 240:
            return True
        if ratio >= 7:
            return True
        if width <= 180 and height >= 220:
            return True
        if kind == "formula_text" and height <= 24:
            return True

    bbox = asset.bbox or []
    if len(bbox) == 4 and asset.page_height:
        try:
            y0 = float(bbox[1])
            y1 = float(bbox[3])
            page_height = float(asset.page_height)
        except (TypeError, ValueError):
            y0 = y1 = page_height = 0.0
        if page_height:
            if y1 <= page_height * 0.16:
                return True
            if y0 >= page_height * 0.86:
                return True

    return False


def should_ignore_question_asset(asset: AssetRecord) -> bool:
    """Descarta logos/cabecalhos/rodapes mesmo quando cairam dentro de uma questao."""
    kind = str(asset.kind or "").strip().lower()
    if kind == "page_raster":
        return True
    if not (asset.url or asset.local_path):
        return True

    hint = _asset_hint(asset)
    if "manual_image_removed" in hint:
        return True
    if "merged_into_question_composite" in hint:
        return True
    if QUESTION_ASSET_NOISE_RE.search(hint):
        return True

    width = int(asset.width or 0)
    height = int(asset.height or 0)
    ratio = width / max(height, 1) if width and height else 0
    if width and height:
        if ratio >= 9 and height <= 120:
            return True
        if width >= 260 and height <= 80:
            return True

    bbox = asset.bbox or []
    if len(bbox) == 4 and asset.page_height:
        try:
            y0 = float(bbox[1])
            y1 = float(bbox[3])
            page_height = float(asset.page_height)
        except (TypeError, ValueError):
            y0 = y1 = page_height = 0.0
        if page_height:
            if y1 <= page_height * 0.12 and (ratio >= 5 or height <= 100):
                return True
            if y0 >= page_height * 0.88 and (ratio >= 5 or height <= 100):
                return True

    return False


def _ref_keys(*refs: str) -> set[str]:
    keys: set[str] = set()
    for ref in refs:
        text = str(ref or "").strip()
        if not text:
            continue
        keys.add(text)
        keys.add(text.replace("\\", "/"))
        keys.add(text.replace("/", "\\"))
        try:
            path_text = str(Path(text))
        except (OSError, ValueError):
            path_text = ""
        if path_text:
            keys.add(path_text)
            keys.add(path_text.replace("\\", "/"))
            keys.add(path_text.replace("/", "\\"))
    return keys


def _asset_ref_map(assets: list[AssetRecord]) -> dict[str, AssetRecord]:
    by_ref: dict[str, AssetRecord] = {}
    for asset in assets:
        for key in _ref_keys(asset.url, asset.local_path):
            by_ref[key] = asset
    return by_ref


def _local_asset_path(asset: AssetRecord, fallback_ref: str = "") -> Path | None:
    for ref in [asset.local_path, asset.url, fallback_ref]:
        text = str(ref or "").strip()
        if not text or text.lower().startswith(("http://", "https://")):
            continue
        try:
            candidate = Path(text)
        except (OSError, ValueError):
            continue
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _append_asset_note(asset: AssetRecord, note: str) -> None:
    parts = [part.strip() for part in str(asset.notes or "").split(";") if part.strip()]
    if note not in parts:
        parts.append(note)
    asset.notes = "; ".join(parts)


def _append_question_note(question: QuestionRecord, note: str) -> None:
    parts = [part.strip() for part in str(question.observacoes or "").split(";") if part.strip()]
    if note not in parts:
        parts.append(note)
    question.observacoes = "; ".join(parts)


def _set_question_note_prefix(question: QuestionRecord, prefix: str, detail: str) -> None:
    parts = [
        part.strip()
        for part in str(question.observacoes or "").split(";")
        if part.strip() and not part.strip().startswith(prefix)
    ]
    if detail:
        parts.append(f"{prefix}: {detail}")
    question.observacoes = "; ".join(parts)


def _mark_real_taxonomy_divergence(question: QuestionRecord, catalog: TaxonomyCatalog) -> list[str]:
    divergences = catalog.real_taxonomy_divergences(
        banca=question.banca,
        aplicacao=question.aplicacao,
        categoria=question.taxonomia_area,
        subcategoria=question.taxonomia_disciplina,
        assunto=question.taxonomia_assunto,
        competencia=question.competencia,
        habilidade=question.habilidade,
    )
    _set_question_note_prefix(question, REAL_TAXONOMY_OBSERVATION, ", ".join(divergences))
    return divergences


def _unique_refs(refs: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for ref in refs:
        text = str(ref or "").strip()
        if not text:
            continue
        marker = text.replace("\\", "/").lower()
        if marker in seen:
            continue
        seen.add(marker)
        result.append(text)
    return result


def _asset_sort_key(asset: AssetRecord) -> tuple[int, float, float, str]:
    bbox = asset.bbox or []
    y0 = float(bbox[1]) if len(bbox) == 4 else 0.0
    x0 = float(bbox[0]) if len(bbox) == 4 else 0.0
    return (int(asset.page or 0), y0, x0, asset.asset_id or asset.local_path or asset.url)


def _union_bbox(assets: list[AssetRecord]) -> list[float]:
    boxes = [asset.bbox for asset in assets if len(asset.bbox or []) == 4]
    if len(boxes) != len(assets):
        return []
    return [
        round(min(float(box[0]) for box in boxes), 2),
        round(min(float(box[1]) for box in boxes), 2),
        round(max(float(box[2]) for box in boxes), 2),
        round(max(float(box[3]) for box in boxes), 2),
    ]


def _compose_question_asset(
    output_dir: Path,
    question: QuestionRecord,
    source_assets: list[AssetRecord],
    max_width: int = 1200,
) -> AssetRecord | None:
    try:
        from PIL import Image, ImageOps  # type: ignore
    except ImportError:
        return None

    image_items = []
    for asset in sorted(source_assets, key=_asset_sort_key):
        local_path = _local_asset_path(asset)
        if not local_path:
            continue
        try:
            with Image.open(local_path) as raw_image:
                image = ImageOps.exif_transpose(raw_image).convert("RGBA")
                if image.width > max_width:
                    next_height = max(1, round(image.height * (max_width / image.width)))
                    image = image.resize((max_width, next_height), Image.Resampling.LANCZOS)
                white = Image.new("RGBA", image.size, (255, 255, 255, 255))
                white.alpha_composite(image)
                image_items.append((asset, white.convert("RGB")))
        except Exception:
            continue

    if len(image_items) < 2:
        for _asset, image in image_items:
            close = getattr(image, "close", None)
            if callable(close):
                close()
        return None

    padding = 18
    gap = 18
    width = max(int(image.width) for _asset, image in image_items) + padding * 2
    height = sum(int(image.height) for _asset, image in image_items) + padding * 2 + gap * (len(image_items) - 1)
    canvas = Image.new("RGB", (width, height), "white")
    y = padding
    for _asset, image in image_items:
        x = (width - int(image.width)) // 2
        canvas.paste(image, (x, y))
        y += int(image.height) + gap
        image.close()

    out_dir = ensure_dir(output_dir / "assets" / "questoes_compostas")
    safe_code = slug(question.codigo_questao or question.numero_original or "questao")
    out = unique_path(out_dir / f"{safe_code}_imagem_unica.png")
    canvas.save(out, "PNG", optimize=True)
    canvas.close()

    sha1 = file_sha1(out)
    first_asset = sorted(source_assets, key=_asset_sort_key)[0]
    source_ids = ", ".join(asset.asset_id or Path(asset.local_path or asset.url).name for asset in source_assets)
    return AssetRecord(
        asset_id=f"{safe_code}:imagem_unica",
        source_pdf=first_asset.source_pdf,
        page=int(first_asset.page or question.pagina or 0),
        kind=QUESTION_COMPOSITE_KIND,
        local_path=str(out),
        url=str(out),
        sha1=sha1,
        public_id="",
        width=width,
        height=height,
        bbox=_union_bbox(source_assets),
        page_width=float(first_asset.page_width or 0),
        page_height=float(first_asset.page_height or 0),
        detector="provas_ai.question_image_composer",
        role_hint="single_question_image_url",
        notes=f"imagens agrupadas em uma imagem unica para {question.codigo_questao}; fontes: {source_ids}",
    )


def normalize_question_images(
    output_dir: Path,
    questions: list[QuestionRecord],
    assets: list[AssetRecord],
) -> dict[str, object]:
    """Garante zero ou uma imagem por questao antes da revisao/publicacao."""
    by_ref = _asset_ref_map(assets)
    composed = 0
    removed = 0
    deduped = 0
    single = 0
    unresolved_multiple = 0
    added_assets: list[AssetRecord] = []

    for question in questions:
        original_refs = _unique_refs(list(question.imagem_url or []))
        if len(original_refs) != len(question.imagem_url or []):
            deduped += 1
        if not original_refs:
            question.imagem_url = []
            question.tem_imagem = False
            continue

        kept_assets: list[AssetRecord] = []
        passthrough_refs: list[str] = []
        for ref in original_refs:
            asset = next((by_ref.get(key) for key in _ref_keys(ref) if by_ref.get(key)), None)
            if asset:
                if should_ignore_question_asset(asset):
                    _append_asset_note(asset, f"auto_removed_non_question_visual: {question.codigo_questao}")
                    removed += 1
                    continue
                if asset.kind == QUESTION_COMPOSITE_KIND:
                    kept_assets = [asset]
                    passthrough_refs = []
                    break
                kept_assets.append(asset)
                continue
            passthrough_refs.append(ref)

        kept_assets = sorted(
            {asset.asset_id or asset.local_path or asset.url: asset for asset in kept_assets}.values(),
            key=_asset_sort_key,
        )
        effective_count = len(kept_assets) + len(passthrough_refs)
        if effective_count == 0:
            question.imagem_url = []
            question.tem_imagem = False
            _append_question_note(question, "imagem descartada automaticamente por ser logo/cabecalho/rodape ou ruido visual")
            continue
        if effective_count == 1:
            if kept_assets:
                ref = kept_assets[0].url or kept_assets[0].local_path
                question.imagem_url = [ref] if ref else []
            else:
                question.imagem_url = [passthrough_refs[0]]
            question.tem_imagem = bool(question.imagem_url)
            single += 1
            continue

        composite = _compose_question_asset(output_dir, question, kept_assets)
        if composite:
            added_assets.append(composite)
            for asset in kept_assets:
                _append_asset_note(asset, f"merged_into_question_composite: {question.codigo_questao}")
            question.imagem_url = [composite.url or composite.local_path]
            question.tem_imagem = True
            _append_question_note(question, f"{len(kept_assets)} imagens agrupadas em imagem unica")
            composed += 1
            continue

        refs = [asset.url or asset.local_path for asset in kept_assets if asset.url or asset.local_path] + passthrough_refs
        question.imagem_url = refs[:1]
        question.tem_imagem = bool(question.imagem_url)
        unresolved_multiple += 1
        _append_question_note(question, "multiplas imagens reduzidas para uma referencia por limite de composicao local")

    if added_assets:
        assets.extend(added_assets)

    return {
        "schema": "provas_ai.question_image_normalization.v1",
        "questions": len(questions),
        "composed_questions": composed,
        "removed_non_question_assets": removed,
        "deduped_questions": deduped,
        "single_image_questions": single,
        "unresolved_multiple_questions": unresolved_multiple,
        "added_assets": len(added_assets),
    }


def _has_inline_context(value: str) -> bool:
    return bool(INLINE_CONTEXT_QUOTE_RE.search(value or "")) or len(_plain_text(value)) >= 700


def _missing_text_context(question: QuestionRecord) -> bool:
    if _plain_text(question.texto_complementar):
        return False
    if _has_inline_context(question.enunciado):
        return False
    return bool(CONTEXT_DEPENDENT_RE.search(_plain_text(question.enunciado)))


def _safe_question_folder(code: str, fallback: str) -> str:
    value = slug(code or fallback or "questao")
    return value[:96] or "questao"


def _asset_maps(assets: list[AssetRecord]) -> tuple[dict[str, AssetRecord], dict[str, AssetRecord]]:
    by_url: dict[str, AssetRecord] = {}
    by_local: dict[str, AssetRecord] = {}
    for asset in assets:
        if asset.url:
            by_url[asset.url] = asset
        if asset.local_path:
            by_local[str(Path(asset.local_path))] = asset
    return by_url, by_local


def _copy_asset(asset: AssetRecord | None, question_dir: Path, index: int) -> str:
    if not asset or not asset.local_path:
        return ""
    source = Path(asset.local_path)
    if not source.exists() or not source.is_file():
        return ""
    suffix = source.suffix or ".png"
    kind = slug(asset.kind or "asset")
    target = question_dir / f"{index:02d}_{kind}_{asset.width}x{asset.height}{suffix}"
    shutil.copy2(source, target)
    return str(target)


def _asset_issues(asset: AssetRecord | None, limits: ReviewLimits, require_public_url: bool = False) -> list[str]:
    if not asset:
        return ["imagem_sem_asset_localizado_no_manifesto"]
    issues: list[str] = []
    width = int(asset.width or 0)
    height = int(asset.height or 0)
    kind = asset.kind or ""

    if require_public_url and not asset.url.lower().startswith(("http://", "https://")):
        issues.append("imagem_sem_url_publica")
    if width and width > limits.max_width and kind != QUESTION_COMPOSITE_KIND:
        issues.append(f"imagem_largura_acima_{limits.max_width}px")
    if kind == "formula_text":
        if height and height > limits.max_formula_height:
            issues.append(f"formula_acima_{limits.max_width}x{limits.max_formula_height}")
    elif kind in {"native_image", "layout_visual"}:
        if height and height > limits.max_visual_height:
            issues.append(f"visual_acima_{limits.max_width}x{limits.max_visual_height}")
        if width >= 500 and height and height <= 90:
            issues.append("crop_faixa_texto_provavel")
        if width and height and width / max(height, 1) >= 9:
            issues.append("crop_muito_horizontal_revisar")
    return issues


def _question_issues(question: QuestionRecord, catalog: TaxonomyCatalog) -> list[str]:
    row = question_to_platform_row(question, DEFAULT_COLUMNS)
    issues: list[str] = []
    if question.status_validacao and not known_status(question.status_validacao):
        issues.append("status_validacao_desconhecido")
    if question.status_validacao and is_critical_status(question.status_validacao):
        issues.append(str(question.status_validacao))
    observations = question.observacoes or ""
    _confidence_match = re.search(r"ia_confianca=([\d.]+)", observations)
    if _confidence_match:
        try:
            if float(_confidence_match.group(1)) < 0.5:
                issues.append("ia_baixa_confianca_revisar")
        except ValueError:
            pass
    if "codigo_duplicado" in observations and "codigo_duplicado" not in issues:
        issues.append("codigo_duplicado")
    if "duplicata_ambigua_revisar" in observations:
        issues.append("duplicata_ambigua_revisar")
    if "revisao_obrigatoria" in observations or "rejeitada_csv" in observations:
        issues.append("questao_fora_template_revisar")
    if "alternativas_visuais_revisar" in observations:
        issues.append("alternativas_visuais_dependem_de_conferencia")
        if not question.imagem_url:
            issues.append("imagem_sem_asset_para_alternativas_visuais")
    if not row.get("enunciado", "").strip():
        issues.append("enunciado_vazio")
    alternatives = question.alternativas or {}
    missing = [letter for letter in ["A", "B", "C", "D"] if not str(alternatives.get(letter, "")).strip()]
    if missing:
        issues.append("alternativas_obrigatorias_incompletas_" + "".join(missing))
    if not question.resposta_correta.strip():
        issues.append("gabarito_ausente")
    if not question.resolucao_html.strip():
        issues.append("resolucao_ausente")
    if _missing_text_context(question):
        issues.append("texto_base_ausente_para_enunciado_dependente")
    if question.dificuldade.strip() not in {"Fácil", "Média", "Difícil"}:
        issues.append("dificuldade_invalida_ou_ausente")
    if not catalog.advisory_only:
        if not catalog.validate_subject(question.taxonomia_area, question.taxonomia_disciplina, question.taxonomia_assunto):
            issues.append("taxonomia_fora_do_catalogo")
        if not catalog.validate_skill(question.taxonomia_area, question.competencia, question.habilidade):
            issues.append("competencia_habilidade_fora_do_catalogo")
    if "imagem da pagina bloqueada" in (question.observacoes or ""):
        issues.append("pagina_tem_asset_bloqueado_sem_dono_seguro")
    return issues


def _review_status(issues: list[str]) -> str:
    if not issues:
        return "aprovada_pre_export"
    critical_prefixes = critical_issue_prefixes()
    if any(issue.startswith(critical_prefixes) for issue in issues):
        return "bloqueio_revisao"
    if any("crop" in issue or "visual_" in issue or "formula_" in issue for issue in issues):
        return "revisar_imagem"
    return "revisar_ia"


def _suggested_action(issues: list[str]) -> str:
    if not issues:
        return "pronto_para_exportacao"
    if any("questao_fora_template_revisar" in issue for issue in issues):
        return "conferir_se_questao_e_objetiva_ou_discursiva_antes_de_exportar"
    if any("codigo_duplicado" in issue for issue in issues):
        return "corrigir_codigo_duplicado_antes_de_exportar"
    if any("duplicata_ambigua_revisar" in issue for issue in issues):
        return "comparar_duplicatas_e_manter_apenas_a_questao_correta"
    if any("texto_base_ausente" in issue for issue in issues):
        return "recuperar_o_texto_base_ou_bloquear_a_questao_antes_de_enviar"
    if any("crop" in issue or "visual_" in issue or "formula_" in issue for issue in issues):
        return "conferir_recorte_na_pasta_da_questao_e_refazer_asset_se_necessario"
    if any("taxonomia" in issue or "competencia" in issue for issue in issues):
        return "revisor_ia_deve_corrigir_usando_somente_taxonomias_permitidas"
    if any("gabarito" in issue or "resolucao" in issue or "dificuldade" in issue for issue in issues):
        return "revisor_ia_deve_completar_gabarito_resolucao_e_dificuldade_com_contexto_da_questao"
    return "revisao_manual_obrigatoria"


def _review_question_sort_key(question: QuestionRecord) -> tuple[int, int, str]:
    match = re.search(r"Q(\d{1,4})\b", question.codigo_questao or "", re.IGNORECASE)
    code_number = int(match.group(1)) if match else 99999
    original_number = int(question.numero_original) if str(question.numero_original or "").isdigit() else code_number
    return (original_number, int(question.pagina or 0), question.codigo_questao or "")


def _asset_payload(asset: AssetRecord | None, review_path: str, issues: list[str]) -> dict[str, object]:
    if not asset:
        return {"issues": issues, "review_local_path": review_path}
    return {
        "asset_id": asset.asset_id,
        "kind": asset.kind,
        "page": asset.page,
        "local_path": asset.local_path,
        "review_local_path": review_path,
        "url": asset.url,
        "width": asset.width,
        "height": asset.height,
        "bbox": asset.bbox,
        "issues": issues,
    }


def _html_image_ref(image_ref: str, base_dir: Path) -> str:
    image_ref = str(image_ref or "").strip()
    if not image_ref:
        return ""
    path_ref = Path(image_ref)
    if not path_ref.exists():
        return image_ref.replace("\\", "/")
    try:
        return path_ref.relative_to(base_dir).as_posix()
    except ValueError:
        return Path(os.path.relpath(path_ref, start=base_dir)).as_posix()


def _write_html_index(path: Path, rows: list[dict[str, object]], summary: dict[str, object]) -> None:
    cards: list[str] = []
    for row in rows:
        image_ref = str(row.get("review_local_path") or row.get("asset_url") or "")
        image_html = ""
        if image_ref:
            image_ref = _html_image_ref(image_ref, path.parent)
            image_html = f'<img src="{html.escape(image_ref)}" alt="" loading="lazy">'
        issues = html.escape(str(row.get("issues") or ""))
        cards.append(
            "\n".join(
                [
                    '<article class="card">',
                    f'<h2>{html.escape(str(row.get("codigo_questao") or "asset_sem_questao"))}</h2>',
                    f'<p><strong>Status:</strong> {html.escape(str(row.get("review_status") or ""))}</p>',
                    f'<p><strong>Issues:</strong> {issues}</p>',
                    image_html,
                    f'<p class="small">{html.escape(str(row.get("suggested_action") or ""))}</p>',
                    "</article>",
                ]
            )
        )
    content = f"""<!doctype html>
<html lang="pt-BR">
  <head>
    <meta charset="utf-8">
    <title>Revisao pre-export</title>
    <style>
      body {{ margin: 0; padding: 24px; background: #0b1117; color: #f6f4f0; font-family: Arial, sans-serif; }}
      header {{ margin-bottom: 18px; }}
      h1 {{ margin: 0 0 8px; font-size: 24px; }}
      p {{ color: #b7c5c0; }}
      .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }}
      .card {{ border: 1px solid rgba(212, 175, 55, .34); border-radius: 8px; padding: 14px; background: #101a20; }}
      .card h2 {{ margin: 0 0 8px; font-size: 18px; }}
      img {{ display: block; max-width: 100%; max-height: 420px; margin: 10px 0; background: white; object-fit: contain; }}
      .small {{ font-size: 13px; }}
    </style>
  </head>
  <body>
    <header>
      <h1>Revisao pre-export</h1>
      <p>{html.escape(json.dumps(summary, ensure_ascii=False))}</p>
    </header>
    <main class="grid">
      {''.join(cards)}
    </main>
  </body>
</html>
"""
    path.write_text(content, encoding="utf-8")


def _zip_review_dir(review_dir: Path) -> Path:
    zip_path = review_dir.with_suffix(".zip")
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_path in sorted(review_dir.rglob("*")):
            if file_path.is_file():
                archive.write(file_path, file_path.relative_to(review_dir.parent))
    return zip_path


def _upload_public_id(asset: AssetRecord) -> str:
    stem = slug(Path(asset.source_pdf).stem or "prova")
    asset_name = slug(asset.asset_id.replace(":", "_") or Path(asset.local_path).stem or "asset")
    suffix = (asset.sha1 or "")[:10]
    return f"{stem}/{asset_name}_{suffix}" if suffix else f"{stem}/{asset_name}"


def publish_approved_assets(
    questions: list[QuestionRecord],
    assets: list[AssetRecord],
    upload_cloudinary: bool = True,
) -> dict[str, object]:
    """Sobe ao Cloudinary somente os assets ja associados as questoes revisadas."""
    asset_by_ref: dict[str, AssetRecord] = {}
    for asset in assets:
        for ref in [asset.url, asset.local_path]:
            if ref:
                asset_by_ref[ref] = asset

    referenced = []
    for question in questions:
        for ref in question.imagem_url:
            asset = asset_by_ref.get(ref)
            if asset and asset.kind != "page_raster":
                referenced.append(asset)
        for ref in (question.alternativas_imagem or {}).values():
            asset = asset_by_ref.get(ref)
            if asset and asset.kind != "page_raster":
                referenced.append(asset)

    unique_assets: dict[str, AssetRecord] = {}
    for asset in referenced:
        unique_assets[asset.asset_id or asset.local_path or asset.url] = asset

    ref_updates: dict[str, str] = {}
    uploaded = 0
    failed = 0
    skipped_public = 0
    for asset in unique_assets.values():
        old_refs = [ref for ref in [asset.url, asset.local_path] if ref]
        if asset.url.lower().startswith(("http://", "https://")):
            skipped_public += 1
            for ref in old_refs:
                ref_updates[ref] = asset.url
            continue
        if not upload_cloudinary:
            for ref in old_refs:
                ref_updates[ref] = asset.url or asset.local_path
            continue
        local_path = Path(asset.local_path or asset.url)
        if not local_path.exists() or not local_path.is_file():
            failed += 1
            asset.notes = "; ".join(part for part in [asset.notes, "publish_failed: arquivo local ausente"] if part)
            continue
        url, public_id, notes = maybe_upload_cloudinary(local_path, _upload_public_id(asset), True)
        if url.lower().startswith(("http://", "https://")):
            uploaded += 1
            asset.url = url
            asset.public_id = public_id
            asset.notes = "; ".join(part for part in [asset.notes, notes] if part)
            for ref in old_refs:
                ref_updates[ref] = url
        else:
            failed += 1
            asset.notes = "; ".join(part for part in [asset.notes, notes or "publish_failed"] if part)

    for question in questions:
        updated_urls = []
        for ref in question.imagem_url:
            updated_urls.append(ref_updates.get(ref, ref))
        question.imagem_url = _unique_refs(updated_urls)[:1]
        question.alternativas_imagem = {
            letter: ref_updates.get(ref, ref)
            for letter, ref in (question.alternativas_imagem or {}).items()
            if str(ref or "").strip()
        }
        question.tem_imagem = bool(question.imagem_url)

    return {
        "referenced_assets": len(unique_assets),
        "uploaded": uploaded,
        "skipped_public": skipped_public,
        "failed": failed,
        "cloudinary_enabled": upload_cloudinary,
    }


def write_pre_export_review(
    output_dir: Path,
    questions: list[QuestionRecord],
    assets: list[AssetRecord] | None = None,
    asset_association: dict[str, object] | None = None,
    taxonomy_dir: Path | None = None,
    stage: str = "final",
    limits: ReviewLimits | None = None,
    require_public_urls: bool = False,
) -> dict[str, object]:
    limits = limits or ReviewLimits()
    assets = assets or []
    catalog = TaxonomyCatalog.load(taxonomy_dir)
    real_catalog = TaxonomyCatalog.load_real()
    review_dir = output_dir / "revisao_pre_export"
    questions_dir = review_dir / "imagens_por_questao"
    orphan_dir = review_dir / "assets_sem_questao"
    review_dir.mkdir(parents=True, exist_ok=True)
    questions_dir.mkdir(parents=True, exist_ok=True)
    orphan_dir.mkdir(parents=True, exist_ok=True)

    by_ref = _asset_ref_map(assets)
    rows: list[dict[str, object]] = []
    payload_rows: list[dict[str, object]] = []
    copied_folders = 0
    image_issue_count = 0
    taxonomy_issue_count = 0
    critical_count = 0
    ignored_orphan_assets = 0

    for question in sorted(questions, key=_review_question_sort_key):
        folder_name = _safe_question_folder(question.codigo_questao, question.numero_original)
        question_dir = questions_dir / folder_name
        question_dir.mkdir(parents=True, exist_ok=True)
        copied_folders += 1
        _mark_real_taxonomy_divergence(question, real_catalog)
        (question_dir / "questao.json").write_text(
            json.dumps(question.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        question_issues = _question_issues(question, catalog)
        taxonomy_issue_count += sum(1 for issue in question_issues if "taxonomia" in issue or "competencia" in issue)
        image_payloads: list[dict[str, object]] = []
        image_urls = question.imagem_url or [""]
        for index, image_url in enumerate(image_urls, start=1):
            asset = by_ref.get(image_url) if image_url else None
            review_path = _copy_asset(asset, question_dir, index)
            asset_issues = _asset_issues(asset, limits, require_public_url=require_public_urls) if image_url else []
            all_issues = [*question_issues, *asset_issues]
            image_issue_count += len(asset_issues)
            status = _review_status(all_issues)
            if status == "bloqueio_revisao":
                critical_count += 1
            image_payloads.append(_asset_payload(asset, review_path, asset_issues))
            rows.append(
                {
                    "codigo_questao": question.codigo_questao,
                    "numero_original": question.numero_original,
                    "pagina": question.pagina,
                    "stage": stage,
                    "review_status": status,
                    "issues": " | ".join(all_issues),
                    "suggested_action": _suggested_action(all_issues),
                    "banca": question.banca,
                    "aplicacao": question.aplicacao,
                    "categoria": question.taxonomia_area,
                    "subcategoria": question.taxonomia_disciplina,
                    "assunto": question.taxonomia_assunto,
                    "competencia": question.competencia,
                    "habilidade": question.habilidade,
                    "dificuldade": question.dificuldade,
                    "tem_imagem": bool(question.imagem_url),
                    "imagem_url": image_url,
                    "asset_id": asset.asset_id if asset else "",
                    "asset_kind": asset.kind if asset else "",
                    "asset_local_path": asset.local_path if asset else "",
                    "review_local_path": review_path,
                    "asset_url": asset.url if asset else image_url,
                    "width": asset.width if asset else "",
                    "height": asset.height if asset else "",
                    "bbox": json.dumps(asset.bbox, ensure_ascii=False) if asset else "",
                    "observacoes": question.observacoes,
                }
            )

        payload_rows.append(
            {
                "codigo_questao": question.codigo_questao,
                "stage": stage,
                "review_issues": question_issues,
                "question": question.to_dict(),
                "platform_row": question_to_platform_row(question, DEFAULT_COLUMNS),
                "assets": image_payloads,
                "allowed_actions": [
                    "corrigir_taxonomia_apenas_usando_taxonomia_assuntos.csv",
                    "corrigir_competencia_habilidade_apenas_usando_competencias_habilidades.csv",
                    "marcar_imagem_para_recorte_manual_quando_o_asset_nao_corresponder_a_questao",
                    "nunca_usar_texto_ou_imagem_de_questao_vizinha",
                ],
            }
        )

    assigned_asset_ids = {
        str(row.get("asset_id"))
        for row in rows
        if str(row.get("asset_id") or "").strip()
    }
    for index, asset in enumerate(assets, start=1):
        if asset.kind == "page_raster" or asset.asset_id in assigned_asset_ids:
            continue
        if not (asset.url or asset.local_path):
            continue
        if not questions or should_ignore_unassigned_asset(asset):
            ignored_orphan_assets += 1
            continue
        review_path = _copy_asset(asset, orphan_dir, index)
        asset_issues = [
            "asset_sem_questao_segura",
            *_asset_issues(asset, limits, require_public_url=require_public_urls),
        ]
        image_issue_count += len(asset_issues)
        rows.append(
            {
                "codigo_questao": "",
                "numero_original": "",
                "pagina": asset.page,
                "stage": stage,
                "review_status": "revisar_imagem",
                "issues": " | ".join(asset_issues),
                "suggested_action": "vincular_manual_ou_descartar_asset_antes_de_importar",
                "banca": "",
                "aplicacao": "",
                "categoria": "",
                "subcategoria": "",
                "assunto": "",
                "competencia": "",
                "habilidade": "",
                "dificuldade": "",
                "tem_imagem": True,
                "imagem_url": asset.url,
                "asset_id": asset.asset_id,
                "asset_kind": asset.kind,
                "asset_local_path": asset.local_path,
                "review_local_path": review_path,
                "asset_url": asset.url,
                "width": asset.width,
                "height": asset.height,
                "bbox": json.dumps(asset.bbox, ensure_ascii=False),
                "observacoes": "asset extraido, mas nao associado com seguranca a uma questao",
            }
        )

    manifest_path = review_dir / "manifesto_revisao.csv"
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in REVIEW_COLUMNS})

    payload_path = review_dir / "ai_reviewer_payload.jsonl"
    with payload_path.open("w", encoding="utf-8", newline="\n") as f:
        for row in payload_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    json_manifest_path = review_dir / "manifesto_revisao.json"
    write_json(json_manifest_path, {"summary": {"stage": stage}, "rows": rows})

    prompt_path = review_dir / "prompt_revisor.md"
    prompt_path.write_text(
        "\n".join(
            [
                "# Revisor pre-export",
                "",
                "Use `ai_reviewer_payload.jsonl` linha a linha. Cada linha e uma questao isolada.",
                "Nao use imagem, texto, alternativa ou assunto de outra questao.",
                "Se a imagem nao pertence ao codigo da questao, marque `needs_manual_review` e peca novo recorte.",
                "Taxonomia, competencia e habilidade devem existir nas taxonomias carregadas pelo sistema.",
                "Questoes em ingles devem ficar em Linguagens / Ingles ou Espanhol / Ingles.",
                "Questoes em espanhol devem ficar em Linguagens / Ingles ou Espanhol / Espanhol.",
                "Se a questao depende de texto-base, o texto-base precisa aparecer no enunciado exportado.",
                "Se o enunciado cita texto, trecho, fragmento, paragrafo ou leitura e o texto-base esta ausente, marque bloqueio_revisao.",
                "Formulas/faixas devem caber preferencialmente em 1200x80; diagramas e tabelas usam limite visual 1200x800 para nao perder contexto.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    needs_review = sum(1 for row in rows if row.get("review_status") != "aprovada_pre_export")
    summary = {
        "schema": "provas_ai.pre_export_review.v1",
        "stage": stage,
        "total_questions": len(questions),
        "questions_with_images": sum(1 for question in questions if question.imagem_url),
        "question_folders": copied_folders,
        "review_rows": len(rows),
        "needs_review": needs_review,
        "image_issues": image_issue_count,
        "taxonomy_issues": taxonomy_issue_count,
        "critical_issues": critical_count,
        "ignored_orphan_assets": ignored_orphan_assets,
        "limits": {
            "max_width": limits.max_width,
            "max_formula_height": limits.max_formula_height,
            "max_visual_height": limits.max_visual_height,
        },
        "review_dir": str(review_dir),
        "manifest_csv": str(manifest_path),
        "manifest_json": str(json_manifest_path),
        "ai_payload": str(payload_path),
        "prompt": str(prompt_path),
        "asset_association_summary": (asset_association or {}).get("summary", {}) if isinstance(asset_association, dict) else {},
    }
    _write_html_index(review_dir / "index.html", rows, summary)
    zip_path = _zip_review_dir(review_dir)
    summary["review_zip"] = str(zip_path)
    write_json(output_dir / "pre_export_review.json", summary)
    write_json(review_dir / "resumo.json", summary)
    return summary
