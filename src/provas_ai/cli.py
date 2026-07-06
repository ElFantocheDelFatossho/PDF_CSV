from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

from .assets import extract_page_assets, layout_detection_rules, maybe_upload_cloudinary
from .audit import audit_questions
from .ai_enrich import enrich_questions_with_gemini
from .ai_extract import extract_questions_with_gemini, extrair_texto_por_ocr
from .banca_patterns import layout_adjustments_for_banca
from .csv_enrich import enrich_platform_csv
from .document_ai import DocumentAiUnavailable, document_ai_status, process_pdf_with_document_ai
from .exporter import (
    load_columns,
    mark_duplicate_question_codes,
    read_assets_manifest,
    read_questions_jsonl,
    write_assets_manifest,
    write_layout_manifest,
    write_platform_csv,
    write_questions_jsonl,
)
from .inventory import build_inventory
from .models import AssetRecord, QuestionRecord
from .parser import (
    PdfPageScan,
    PdfUnprocessableError,
    build_question_asset_map,
    open_pdf_document,
    parse_marked_text_questions,
    parse_pdf_questions,
    scan_pdf_pages,
)
from .review import normalize_question_images, publish_approved_assets, should_ignore_unassigned_asset, write_pre_export_review
from .secrets_check import check_secrets
from .taxonomy import TaxonomyCatalog, infer_banca_from_path
from .utils import file_sha1, slug, unique_path, write_json


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COLUMNS_PATH = ROOT / "config" / "csv_columns.json"
REQUIRED_ALTERNATIVES = {"A", "B", "C", "D"}
DOCUMENT_AI_PAGE_LIMIT = 30
DEFAULT_CLOUDINARY_UPLOAD_WORKERS = 8


def _fitz():
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise RuntimeError("PyMuPDF nao esta instalado. Rode: python -m pip install -e .") from exc
    return fitz


def cmd_inventory(args: argparse.Namespace) -> int:
    count = build_inventory(Path(args.root), Path(args.output), Path(args.taxonomy_dir) if args.taxonomy_dir else None)
    print(f"inventario criado: {args.output} ({count} PDFs)")
    return 0


def _plain_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    return "".join(char for char in normalized if not unicodedata.combining(char)).lower()


def _is_platform_multiple_choice(question: QuestionRecord) -> bool:
    alternatives = getattr(question, "alternativas", {}) or {}
    if not REQUIRED_ALTERNATIVES.issubset(alternatives):
        return False
    values = [str(alternatives.get(letter, "") or "").strip() for letter in sorted(REQUIRED_ALTERNATIVES)]
    if any(not value for value in values):
        return False
    joined = _plain_text(" ".join(values))
    open_markers = [
        "calcule",
        "justifique",
        "explique",
        "identifique",
        "determine",
        "demonstre",
        "apresente",
        "descreva",
        "transcreva",
        "redija",
        "responda",
        "elabore",
        "construa",
        "escreva sua resposta",
        "resolucao e resposta",
        "rascunho",
    ]
    return not any(marker in joined for marker in open_markers)


def _append_observation(question: QuestionRecord, note: str) -> None:
    existing = str(question.observacoes or "").strip()
    if note in existing:
        return
    question.observacoes = "; ".join(part for part in [existing, note] if part)


def _remove_observation(question: QuestionRecord, note: str) -> None:
    parts = [part.strip() for part in str(question.observacoes or "").split(";") if part.strip()]
    question.observacoes = "; ".join(part for part in parts if part != note)


def _filter_platform_questions(questions: list[QuestionRecord], enabled: bool) -> tuple[list[QuestionRecord], list[QuestionRecord]]:
    if not enabled:
        return questions, []
    accepted: list[QuestionRecord] = []
    rejected: list[QuestionRecord] = []
    for question in questions:
        if _is_platform_multiple_choice(question):
            accepted.append(question)
            continue
        question.status_validacao = "bloqueio_revisao"
        _append_observation(question, "rejeitada_csv: nao e multipla escolha A-D")
        _append_observation(question, "revisao_obrigatoria: possivel_discursiva_ou_alternativas_incompletas")
        rejected.append(question)
    return accepted, rejected


def _question_review_text(question: QuestionRecord) -> str:
    text = " ".join(
        part
        for part in [
            str(question.texto_complementar or ""),
            str(question.enunciado or ""),
            " ".join(str(value or "") for value in (question.alternativas or {}).values()),
        ]
        if part
    )
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = re.sub(r"\[ver imagem\]", " ", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def _has_rejected_question_content(question: QuestionRecord) -> bool:
    if question.status_validacao == "invalid":
        return False
    if question.imagem_url:
        return True
    alternatives = question.alternativas or {}
    filled_alternatives = sum(1 for value in alternatives.values() if str(value or "").strip())
    if filled_alternatives:
        return True
    text = _question_review_text(question)
    words = re.findall(r"[A-Za-zÀ-ÿ]{3,}", text)
    if len(words) >= 10:
        return True
    normalized = _plain_text(text)
    return "questao" in normalized or "texto para as questoes" in normalized


def _review_candidate_questions(
    accepted: list[QuestionRecord],
    rejected: list[QuestionRecord],
) -> tuple[list[QuestionRecord], list[QuestionRecord]]:
    first_accepted_page = min((int(question.pagina or 0) for question in accepted if int(question.pagina or 0) > 0), default=1)
    review_rejected: list[QuestionRecord] = []
    seen_rejected: set[tuple[str, int, str]] = set()
    for question in rejected:
        page = int(question.pagina or 0)
        if page and page < first_accepted_page:
            continue
        if not _has_rejected_question_content(question):
            continue
        key = (question.codigo_questao or "", page, _question_review_text(question)[:160])
        if key in seen_rejected:
            continue
        seen_rejected.add(key)
        question.status_validacao = "bloqueio_revisao"
        _append_observation(question, "revisao_obrigatoria: conferir se e objetiva ou discursiva antes do CSV")
        review_rejected.append(question)
    return sorted([*accepted, *review_rejected], key=_question_sort_key), review_rejected


def _count_ocr_question_markers(text: str) -> int:
    normalized = _plain_text(text)
    explicit = re.findall(r"\bquest(?:ao|oes)\s*(?:n[oº.]*)?\s*\d{1,3}\b", normalized)
    numbered = re.findall(r"(?m)^\s*\d{1,3}\s*[\).\-]\s+", text)
    return max(len(explicit), len(numbered))


def _count_ocr_alternative_markers(text: str) -> int:
    return len(re.findall(r"(?m)(?:^|\s)[A-Ea-e][\).]\s+", text))


def _write_ocr_audit(
    output_path: Path,
    page_images: dict[int, Path],
    all_questions: list[QuestionRecord],
    platform_questions: list[QuestionRecord],
    rejected_questions: list[QuestionRecord],
) -> dict[str, object]:
    pages: list[dict[str, object]] = []
    warnings: list[str] = []
    for page, image_path in sorted(page_images.items()):
        text = extrair_texto_por_ocr(image_path)
        pages.append(
            {
                "page": page,
                "image": str(image_path),
                "text_chars": len(text),
                "question_markers": _count_ocr_question_markers(text),
                "alternative_markers": _count_ocr_alternative_markers(text),
                "sample": text[:500],
            }
        )

    pages_checked = len(pages)
    pages_with_text = sum(1 for page in pages if int(page["text_chars"]) > 0)
    question_markers = sum(int(page["question_markers"]) for page in pages)
    alternative_markers = sum(int(page["alternative_markers"]) for page in pages)
    extracted_total = len(all_questions)
    accepted_total = len(platform_questions)
    rejected_total = len(rejected_questions)

    if not pages_checked:
        warnings.append("nenhuma pagina rasterizada para auditoria OCR")
    if pages_checked and not pages_with_text:
        warnings.append("tesseract nao retornou texto nas paginas rasterizadas")
    if question_markers > extracted_total:
        warnings.append(
            f"ocr indicou {question_markers} marcadores de questao contra {extracted_total} questoes extraidas"
        )
    if rejected_total:
        warnings.append("questoes fora do template foram registradas e itens com conteudo ficaram em revisao")

    data = {
        "summary": {
            "engine": "tesseract",
            "language": "por",
            "pages_checked": pages_checked,
            "pages_with_text": pages_with_text,
            "question_markers": question_markers,
            "alternative_markers": alternative_markers,
            "extracted_questions": extracted_total,
            "accepted_questions": accepted_total,
            "rejected_questions": rejected_total,
            "warnings": warnings,
        },
        "pages": pages,
    }
    write_json(output_path, data)
    print(
        "OCR auditoria: "
        f"tesseract verificou {pages_checked} paginas; texto em {pages_with_text}; "
        f"marcadores questao {question_markers}; extraidas {extracted_total}; "
        f"em revisao {accepted_total}; fora do template {rejected_total}",
        flush=True,
    )
    for warning in warnings:
        print(f"OCR auditoria: alerta - {warning}", flush=True)
    return data


def _write_asset_association_report(
    output_path: Path,
    assets: list[object],
    questions: list[QuestionRecord],
) -> dict[str, object]:
    question_by_url: dict[str, QuestionRecord] = {}
    for question in questions:
        for url in question.imagem_url:
            if url:
                question_by_url[url] = question
        for url in (question.alternativas_imagem or {}).values():
            if url:
                question_by_url[url] = question

    public_assets: list[object] = [
        asset
        for asset in assets
        if getattr(asset, "kind", "") != "page_raster"
        and (str(getattr(asset, "url", "")) or str(getattr(asset, "local_path", "")))
    ]
    rows: list[dict[str, object]] = []
    assigned = 0
    ignored = 0
    blocked = 0
    for asset in public_assets:
        url = str(getattr(asset, "url", "") or getattr(asset, "local_path", ""))
        local_path = str(getattr(asset, "local_path", ""))
        question = question_by_url.get(url) or question_by_url.get(local_path)
        if question:
            assigned += 1
            status = "assigned_to_question"
        elif should_ignore_unassigned_asset(asset):
            ignored += 1
            status = "ignored_non_question_asset"
        else:
            blocked += 1
            status = "blocked_no_safe_question_match"
        rows.append(
            {
                "asset_id": getattr(asset, "asset_id", ""),
                "page": getattr(asset, "page", 0),
                "kind": getattr(asset, "kind", ""),
                "url": url,
                "local_path": local_path,
                "bbox": getattr(asset, "bbox", []),
                "assigned": bool(question),
                "codigo_questao": question.codigo_questao if question else "",
                "numero_original": question.numero_original if question else "",
                "status": status,
            }
        )

    blocked_questions = [
        question
        for question in questions
        if "imagem da pagina bloqueada" in (question.observacoes or "")
    ]
    data = {
        "summary": {
            "public_assets": len(public_assets),
            "assigned_assets": assigned,
            "ignored_assets": ignored,
            "blocked_assets": blocked,
            "questions_with_images": sum(1 for question in questions if question.imagem_url),
            "questions_with_alternative_images": sum(1 for question in questions if question.alternativas_imagem),
            "questions_with_blocked_page_assets": len(blocked_questions),
        },
        "assets": rows,
        "blocked_questions": [
            {
                "codigo_questao": question.codigo_questao,
                "numero_original": question.numero_original,
                "page": question.pagina,
                "observacoes": question.observacoes,
            }
            for question in blocked_questions
        ],
    }
    write_json(output_path, data)
    return data


def _question_number_key(question: QuestionRecord) -> str:
    number = str(question.numero_original or "").strip()
    return str(int(number)) if number.isdigit() else number


def _question_sort_key(question: QuestionRecord) -> tuple[int, int, str]:
    number = _question_number_key(question)
    numeric = int(number) if number.isdigit() else 99999
    return (numeric, int(question.pagina or 0), question.codigo_questao)


def _normalize_question_images_for_csv(
    output_dir: Path,
    questions: list[QuestionRecord],
    assets: list[object],
) -> dict[str, object]:
    summary = normalize_question_images(output_dir, questions, assets)  # type: ignore[arg-type]
    write_json(output_dir / "question_image_normalization.json", summary)
    print(
        "Imagens por questao: "
        f"{summary.get('composed_questions', 0)} questao(oes) com imagem unica composta; "
        f"{summary.get('removed_non_question_assets', 0)} logo/cabecalho/rodape descartado(s); "
        f"{summary.get('unresolved_multiple_questions', 0)} reduzida(s) para uma referencia",
        flush=True,
    )
    return summary


def _question_similarity_text(question: QuestionRecord) -> str:
    text = " ".join(
        [
            str(question.texto_complementar or ""),
            str(question.enunciado or ""),
            " ".join(str(value or "") for value in (question.alternativas or {}).values()),
        ]
    )
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", text).strip().lower()


def _question_similarity(left: QuestionRecord, right: QuestionRecord) -> float:
    left_text = _question_similarity_text(left)
    right_text = _question_similarity_text(right)
    if not left_text or not right_text:
        return 0.0
    return SequenceMatcher(None, left_text, right_text).ratio()


def _same_question_candidate(left: QuestionRecord, right: QuestionRecord) -> bool:
    same_page = int(left.pagina or 0) == int(right.pagina or 0)
    if same_page:
        return True
    similarity = _question_similarity(left, right)
    return similarity >= 0.92


def _merge_missing_layout_metadata(primary: QuestionRecord, fallback: QuestionRecord) -> bool:
    changed = False
    copied_bbox = False
    copied_image = False

    if fallback.bbox and not primary.bbox:
        primary.bbox = [float(value) for value in fallback.bbox]
        changed = True
        copied_bbox = True
    if fallback.page_width and not primary.page_width:
        primary.page_width = float(fallback.page_width)
        changed = True
    if fallback.page_height and not primary.page_height:
        primary.page_height = float(fallback.page_height)
        changed = True
    fallback_column = int(fallback.layout_column) if fallback.layout_column is not None else -1
    primary_column = int(primary.layout_column) if primary.layout_column is not None else -1
    if fallback_column >= 0 and primary_column < 0:
        primary.layout_column = int(fallback.layout_column)
        changed = True

    fallback_images = [str(ref or "").strip() for ref in (fallback.imagem_url or []) if str(ref or "").strip()]
    if fallback_images:
        existing = {str(ref or "").strip() for ref in (primary.imagem_url or []) if str(ref or "").strip()}
        for ref in fallback_images:
            if ref not in existing:
                primary.imagem_url.append(ref)
                existing.add(ref)
                copied_image = True
        if copied_image:
            primary.tem_imagem = True
            changed = True

    if fallback.alternativas_imagem and not primary.alternativas_imagem:
        primary.alternativas_imagem = dict(fallback.alternativas_imagem)
        changed = True

    if copied_bbox:
        _append_observation(primary, "layout_bbox_recuperado_do_fallback_pymupdf")
    if copied_image:
        _remove_observation(primary, "imagem da pagina bloqueada: sem correspondencia segura")
        _append_observation(primary, "imagem associada por bbox do fallback PyMuPDF")
    return changed


def _credible_question_candidate(question: QuestionRecord) -> bool:
    text = _question_similarity_text(question)
    filled_alternatives = sum(1 for value in (question.alternativas or {}).values() if str(value or "").strip())
    if question.status_validacao == "auto_valid":
        return True
    if filled_alternatives >= 2 and len(text) >= 60:
        return True
    return len(text) >= 120


def _ambiguous_question_code(question: QuestionRecord, existing_codes: set[str], index: int) -> str:
    base = question.codigo_questao or f"Q{question.numero_original or index}"
    page = int(question.pagina or 0)
    suffix_base = f"{base}-P{page:03d}-AMB"
    candidate = suffix_base
    counter = 2
    while candidate in existing_codes:
        candidate = f"{suffix_base}{counter}"
        counter += 1
    return candidate


def _merge_fallback_questions(
    primary: list[QuestionRecord],
    fallback: list[QuestionRecord],
) -> tuple[list[QuestionRecord], int]:
    by_number: dict[str, list[QuestionRecord]] = {}
    existing_codes = {question.codigo_questao for question in primary if question.codigo_questao}
    for question in primary:
        number = _question_number_key(question)
        if number:
            by_number.setdefault(number, []).append(question)
    recovered: list[QuestionRecord] = []
    ambiguous_count = 0
    for question in fallback:
        number = _question_number_key(question)
        if not number or question.status_validacao == "invalid":
            continue
        existing_candidates = by_number.get(number, [])
        if existing_candidates:
            matched_candidate = next(
                (candidate for candidate in existing_candidates if _same_question_candidate(question, candidate)),
                None,
            )
            if matched_candidate:
                _merge_missing_layout_metadata(matched_candidate, question)
                continue
            strong_candidates = [candidate for candidate in existing_candidates if _credible_question_candidate(candidate)]
            if not strong_candidates:
                _append_observation(question, "questao recuperada substituindo candidato fraco do Document AI")
                recovered.append(question)
                by_number.setdefault(number, []).append(question)
                continue
            ambiguous_count += 1
            original_code = question.codigo_questao
            question.codigo_questao = _ambiguous_question_code(question, existing_codes, ambiguous_count)
            existing_codes.add(question.codigo_questao)
            question.status_validacao = "bloqueio_revisao"
            _append_observation(
                question,
                f"duplicata_ambigua_revisar: numero {number} tambem detectado em outra pagina/conteudo; codigo_original {original_code}",
            )
        else:
            existing_codes.add(question.codigo_questao)
        _append_observation(question, "questao recuperada pelo fallback PyMuPDF apos Document AI parcial")
        recovered.append(question)
        by_number.setdefault(number, []).append(question)
    if not recovered:
        return primary, 0
    return sorted([*primary, *recovered], key=_question_sort_key), len(recovered)


def _taxonomy_dir_arg(args: argparse.Namespace) -> Path | None:
    return Path(args.taxonomy_dir) if args.taxonomy_dir else None


def _resolve_layout_settings(args: argparse.Namespace, pdf_path: Path) -> tuple[float, float]:
    layout_merge_gap = float(args.layout_merge_gap)
    layout_padding = float(args.layout_padding)
    catalog_for_layout = TaxonomyCatalog.load(_taxonomy_dir_arg(args))
    banca_for_layout = infer_banca_from_path(pdf_path, catalog_for_layout)
    layout_memory = layout_adjustments_for_banca(banca_for_layout)
    if layout_memory:
        layout_merge_gap = max(layout_merge_gap, float(layout_memory.get("layout_merge_gap") or layout_merge_gap))
        layout_padding = max(layout_padding, float(layout_memory.get("layout_padding") or layout_padding))
        print(
            "Padrao de corte aprendido: "
            f"{banca_for_layout}; merge_gap {layout_merge_gap:.1f} pt; padding {layout_padding:.1f} pt",
            flush=True,
        )
    return layout_merge_gap, layout_padding


def _extract_page_assets_for_run(
    doc: object,
    pdf_path: Path,
    output_dir: Path,
    args: argparse.Namespace,
    layout_merge_gap: float,
    layout_padding: float,
) -> tuple[list[AssetRecord], dict[int, list[str]], dict[int, Path]]:
    assets: list[AssetRecord] = []
    page_assets: dict[int, list[str]] = {}
    page_images: dict[int, Path] = {}
    first_index = max(args.start_page - 1, 0)
    last_index = min(len(doc), first_index + args.limit_pages) if args.limit_pages else len(doc)
    for page_index in range(first_index, last_index):
        page_records = extract_page_assets(
            doc=doc,
            source_pdf=pdf_path,
            output_dir=output_dir,
            page_index=page_index,
            rasterize_page=args.rasterize_pages or args.extract_ai or args.ocr_audit,
            raster_dpi=args.raster_dpi,
            upload_cloudinary=args.upload_cloudinary,
            upload_page_raster=args.upload_cloudinary and (args.rasterize_pages or args.extract_ai),
            extract_layout_assets=args.extract_layout_assets,
            layout_min_area=args.layout_min_area,
            layout_merge_gap=layout_merge_gap,
            layout_padding=layout_padding,
        )
        assets.extend(page_records)
        if not page_records:
            continue
        page_assets[page_index + 1] = [
            asset.url or asset.local_path
            for asset in page_records
            if asset.kind != "page_raster" and (asset.url or asset.local_path)
        ]
        for asset in page_records:
            if asset.kind == "page_raster":
                page_images[page_index + 1] = Path(asset.local_path)
    return assets, page_assets, page_images


def _page_assets_from_records(assets: list[AssetRecord]) -> dict[int, list[str]]:
    page_assets: dict[int, list[str]] = {}
    for asset in assets:
        ref = asset.url or asset.local_path
        if asset.kind == "page_raster" or not ref:
            continue
        page_assets.setdefault(asset.page, []).append(ref)
    return page_assets


def _cloudinary_upload_workers() -> int:
    value = int(str(DEFAULT_CLOUDINARY_UPLOAD_WORKERS))
    return max(1, value)


def _should_upload_asset(asset: AssetRecord, include_page_rasters: bool) -> bool:
    if not asset.local_path:
        return False
    if asset.kind == "page_raster":
        return include_page_rasters
    return True


def _asset_public_id(asset: AssetRecord) -> str:
    if asset.asset_id:
        return slug(asset.asset_id, "asset")
    local_name = Path(asset.local_path or "asset").stem
    return slug(local_name, "asset")


def _upload_assets_for_run(
    assets: list[AssetRecord],
    *,
    upload_cloudinary: bool,
    include_page_rasters: bool,
) -> None:
    if not upload_cloudinary:
        return

    upload_targets = [asset for asset in assets if _should_upload_asset(asset, include_page_rasters)]
    if not upload_targets:
        return

    # A extracao escreve todos os recortes primeiro; o upload roda depois em um
    # pool limitado para reduzir latencia sem estourar rate limits do Cloudinary.
    def _upload_one(asset: AssetRecord) -> tuple[AssetRecord, str, str, str]:
        local_path = Path(asset.local_path)
        url, public_id, notes = maybe_upload_cloudinary(local_path, _asset_public_id(asset), True)
        return asset, url, public_id, notes

    with ThreadPoolExecutor(max_workers=min(len(upload_targets), _cloudinary_upload_workers())) as executor:
        futures = [executor.submit(_upload_one, asset) for asset in upload_targets]
        for future in as_completed(futures):
            asset, url, public_id, notes = future.result()
            if url:
                asset.url = url
                asset.public_id = public_id
            if notes:
                asset.notes = "; ".join(part for part in [asset.notes, notes] if part)


def _run_document_ai_stage(
    args: argparse.Namespace,
    pdf_path: Path,
    output_dir: Path,
    page_scan: PdfPageScan,
    page_assets: dict[int, list[str]],
    question_assets: dict[int, dict[str, list[str]]],
) -> tuple[list[QuestionRecord], dict[str, object] | None]:
    status = document_ai_status()
    if not status.get("configured"):
        missing = ", ".join(str(item) for item in status.get("missing", []))
        print(f"Document AI: nao configurado; faltam {missing}; usando fallback PyMuPDF", flush=True)
        return [], None

    try:
        if len(page_scan.processed_page_numbers) > DOCUMENT_AI_PAGE_LIMIT:
            print(
                "Document AI: "
                f"PDF com {len(page_scan.processed_page_numbers)} paginas excede o limite de {DOCUMENT_AI_PAGE_LIMIT}; "
                "usando fallback PyMuPDF",
                flush=True,
            )
            return [], None

        print(f"Document AI: processando PDF com {status.get('resource_name')}", flush=True)
        result = process_pdf_with_document_ai(
            pdf_path=pdf_path,
            output_dir=output_dir,
            page_numbers=page_scan.processed_page_numbers if args.start_page > 1 or args.limit_pages else None,
        )
        questions = parse_marked_text_questions(
            source_path=pdf_path,
            marked_text=result.marked_text,
            taxonomy_dir=_taxonomy_dir_arg(args),
            page_assets=page_assets,
            question_assets=question_assets,
        )
        print(
            "Document AI: "
            f"texto {result.summary.get('text_chars', 0)} chars; "
            f"paginas {result.summary.get('pages', 0)}; "
            f"questoes parseadas {len(questions)}",
            flush=True,
        )
        if not questions:
            print("Document AI: nenhuma questao detectada; usando fallback PyMuPDF", flush=True)
            return [], result.summary

        fallback_questions = parse_pdf_questions(
            pdf_path=pdf_path,
            limit_pages=args.limit_pages,
            start_page=args.start_page,
            taxonomy_dir=_taxonomy_dir_arg(args),
            page_assets=page_assets,
            question_assets=question_assets,
            page_scan=page_scan,
        )
        questions, recovered_count = _merge_fallback_questions(questions, fallback_questions)
        if recovered_count:
            print(
                "Document AI: "
                f"{recovered_count} questao(oes) recuperada(s) pelo fallback PyMuPDF",
                flush=True,
            )
        return questions, result.summary
    except DocumentAiUnavailable as exc:
        print(f"Document AI: {exc}; usando fallback PyMuPDF", flush=True)
        return [], None
    except Exception as exc:
        compact = str(exc).splitlines()[0]
        print(f"Document AI: falhou ({compact}); usando fallback PyMuPDF", flush=True)
        return [], None


def _run_fallback_stage(
    args: argparse.Namespace,
    pdf_path: Path,
    page_scan: PdfPageScan,
    page_assets: dict[int, list[str]],
    question_assets: dict[int, dict[str, list[str]]],
) -> list[QuestionRecord]:
    return parse_pdf_questions(
        pdf_path=pdf_path,
        limit_pages=args.limit_pages,
        start_page=args.start_page,
        taxonomy_dir=_taxonomy_dir_arg(args),
        page_assets=page_assets,
        question_assets=question_assets,
        page_scan=page_scan,
    )


def _extract_questions_for_run(
    args: argparse.Namespace,
    pdf_path: Path,
    output_dir: Path,
    page_images: dict[int, Path],
    page_scan: PdfPageScan,
    page_assets: dict[int, list[str]],
    question_assets: dict[int, dict[str, list[str]]],
) -> tuple[list[QuestionRecord], dict[str, object] | None]:
    if args.extract_ai:
        questions = extract_questions_with_gemini(
            pdf_path=pdf_path,
            page_images=page_images,
            page_assets=page_assets,
            question_assets=question_assets,
            taxonomy_dir=_taxonomy_dir_arg(args),
            model=args.ai_model or None,
            provider=args.ai_provider or None,
        )
        print("questoes extraidas com IA visual")
        return questions, None

    questions: list[QuestionRecord] = []
    document_ai_summary: dict[str, object] | None = None
    if args.document_ai:
        questions, document_ai_summary = _run_document_ai_stage(
            args,
            pdf_path,
            output_dir,
            page_scan,
            page_assets,
            question_assets,
        )
    if not questions:
        questions = _run_fallback_stage(args, pdf_path, page_scan, page_assets, question_assets)
    return questions, document_ai_summary


def _print_duplicate_code_summary(count: int, suffix: str = "") -> None:
    if not count:
        return
    suffix_text = f" {suffix}" if suffix else ""
    print(
        "CSV: "
        f"{count} questao(oes) bloqueada(s) por codigo_questao duplicado{suffix_text}",
        flush=True,
    )


def _write_rejected_question_outputs(
    output_dir: Path,
    rejected_questions: list[QuestionRecord],
    review_rejected_questions: list[QuestionRecord],
) -> None:
    if not rejected_questions:
        return
    write_questions_jsonl(output_dir / "questions_rejeitadas.jsonl", rejected_questions)
    print(
        "CSV: "
        f"{len(rejected_questions)} questoes fora do template A-D; "
        f"{len(review_rejected_questions)} mantidas para revisao manual",
        flush=True,
    )
    for question in rejected_questions[:10]:
        print(
            f"CSV: questao {question.numero_original or question.codigo_questao} marcada para auditoria fora do template",
            flush=True,
        )


def _write_base_extraction_artifacts(
    args: argparse.Namespace,
    output_dir: Path,
    questions: list[QuestionRecord],
    review_questions: list[QuestionRecord],
    rejected_questions: list[QuestionRecord],
    review_rejected_questions: list[QuestionRecord],
    columns: list[str],
    assets: list[AssetRecord],
    layout_merge_gap: float,
    layout_padding: float,
) -> tuple[dict[str, object], dict[str, object]]:
    write_questions_jsonl(output_dir / "questions.jsonl", questions)
    write_questions_jsonl(output_dir / "questions_platform.jsonl", review_questions)
    _write_rejected_question_outputs(output_dir, rejected_questions, review_rejected_questions)
    write_platform_csv(output_dir / "questions.csv", review_questions, columns)
    write_platform_csv(output_dir / "questoes_para_banco.csv", review_questions, columns)
    write_platform_csv(output_dir / "questoes_para_banco_bruto.csv", review_questions, columns)
    write_assets_manifest(output_dir / "assets_manifest.csv", assets)
    asset_association_data = _write_asset_association_report(
        output_dir / "asset_question_map.json",
        assets,
        review_questions,
    )
    asset_summary = asset_association_data.get("summary", {})
    print(
        "Assets: "
        f"{asset_summary.get('assigned_assets', 0)} associados, "
        f"{asset_summary.get('ignored_assets', 0)} ignorados por nao serem questao, "
        f"{asset_summary.get('blocked_assets', 0)} bloqueados sem dono seguro, "
        f"{asset_summary.get('questions_with_blocked_page_assets', 0)} questoes com asset de pagina bloqueado",
        flush=True,
    )
    write_layout_manifest(
        output_dir / "layout_manifest.json",
        assets,
        layout_detection_rules(
            min_area=args.layout_min_area,
            merge_gap=layout_merge_gap,
            padding=layout_padding,
        ),
    )
    return asset_association_data, asset_summary if isinstance(asset_summary, dict) else {}


def _run_enrichment_stage(
    args: argparse.Namespace,
    output_dir: Path,
    platform_questions: list[QuestionRecord],
    review_rejected_questions: list[QuestionRecord],
    columns: list[str],
    assets: list[AssetRecord],
) -> tuple[list[QuestionRecord], dict[str, object], dict[str, object], dict[str, object]]:
    enriched_platform_questions = enrich_questions_with_gemini(
        platform_questions,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        model=args.ai_model or None,
        batch_size=args.ai_batch_size,
        limit=args.ai_limit,
        force=args.ai_force,
        workers=args.ai_workers,
        provider=args.ai_provider or None,
        openai_model=args.openai_model or None,
    )
    questions = sorted([*enriched_platform_questions, *review_rejected_questions], key=_question_sort_key)
    image_normalization = _normalize_question_images_for_csv(output_dir, questions, assets)
    duplicate_code_blocks = mark_duplicate_question_codes(questions)
    _print_duplicate_code_summary(duplicate_code_blocks, "apos IA")
    write_assets_manifest(output_dir / "assets_manifest.csv", assets)
    asset_association_data = _write_asset_association_report(
        output_dir / "asset_question_map.json",
        assets,
        questions,
    )
    asset_summary = asset_association_data.get("summary", {})
    write_questions_jsonl(output_dir / "questions_enriched.jsonl", questions)
    write_platform_csv(output_dir / "questoes_para_banco_completo.csv", questions, columns)
    write_platform_csv(output_dir / "questoes_para_banco.csv", questions, columns)
    if platform_questions:
        print("campos completados com IA: questoes_para_banco.csv atualizado")
    else:
        print("CSV: sem questoes objetivas aceitas para enriquecer")
    return (
        questions,
        image_normalization,
        asset_association_data,
        asset_summary if isinstance(asset_summary, dict) else {},
    )


def _write_review_and_audit(
    args: argparse.Namespace,
    output_dir: Path,
    review_questions: list[QuestionRecord],
    assets: list[AssetRecord],
    asset_association_data: dict[str, object],
    asset_summary: dict[str, object],
    image_normalization: dict[str, object],
    ocr_audit_data: dict[str, object] | None,
    document_ai_summary: dict[str, object] | None,
    raw_question_count: int,
    platform_question_count: int,
) -> None:
    pre_export_review = write_pre_export_review(
        output_dir=output_dir,
        questions=review_questions,
        assets=assets,
        asset_association=asset_association_data,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        stage="pre_cloudinary",
        require_public_urls=False,
    )
    print(
        "Revisao pre-export: "
        f"{pre_export_review.get('review_rows', 0)} linhas; "
        f"{pre_export_review.get('needs_review', 0)} pendencias; "
        f"pasta {pre_export_review.get('review_dir')}",
        flush=True,
    )
    audit_input = output_dir / "questions_enriched.jsonl" if args.enrich_ai else output_dir / "questions_platform.jsonl"
    audit_data = audit_questions(audit_input, output_dir / "audit.json", Path(args.taxonomy_dir) if args.taxonomy_dir else None)
    if ocr_audit_data:
        audit_data["ocr_audit"] = ocr_audit_data.get("summary", {})
    if document_ai_summary:
        audit_data["document_ai"] = document_ai_summary
    audit_data["image_association"] = asset_summary
    audit_data["question_image_normalization"] = image_normalization
    audit_data["pre_export_review"] = pre_export_review
    if ocr_audit_data or document_ai_summary or asset_summary or image_normalization:
        write_json(output_dir / "audit.json", audit_data)
    print(f"questoes extraidas: {raw_question_count}")
    if args.require_multiple_choice:
        print(f"questoes aceitas no CSV: {platform_question_count}")
    print(f"saida: {output_dir}")


def cmd_extract(args: argparse.Namespace) -> int:
    if load_dotenv:
        load_dotenv(override=True)
    pdf_path = Path(args.input)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    layout_merge_gap, layout_padding = _resolve_layout_settings(args, pdf_path)
    with open_pdf_document(pdf_path) as doc:
        page_scan = scan_pdf_pages(doc, start_page=args.start_page, limit_pages=args.limit_pages or None)
        assets, page_assets, page_images = _extract_page_assets_for_run(
            doc,
            pdf_path,
            output_dir,
            args,
            layout_merge_gap,
            layout_padding,
        )
    _upload_assets_for_run(
        assets,
        upload_cloudinary=args.upload_cloudinary,
        include_page_rasters=bool(args.rasterize_pages or args.extract_ai),
    )
    page_assets = _page_assets_from_records(assets)
    question_assets = build_question_asset_map(
        pdf_path,
        assets,
        question_regions_by_page=page_scan.question_regions_by_page,
    )
    if question_assets:
        total_mapped_assets = sum(len(urls) for page in question_assets.values() for urls in page.values())
        print(f"Assets: {total_mapped_assets} recortes associados por bbox de questao", flush=True)

    questions, document_ai_summary = _extract_questions_for_run(
        args,
        pdf_path,
        output_dir,
        page_images,
        page_scan,
        page_assets,
        question_assets,
    )
    raw_question_count = len(questions)
    columns = load_columns(Path(args.columns) if args.columns else DEFAULT_COLUMNS_PATH)
    platform_questions, rejected_questions = _filter_platform_questions(questions, args.require_multiple_choice)
    review_questions, review_rejected_questions = _review_candidate_questions(platform_questions, rejected_questions)
    image_normalization = _normalize_question_images_for_csv(output_dir, review_questions, assets)
    duplicate_code_blocks = mark_duplicate_question_codes(review_questions)
    _print_duplicate_code_summary(duplicate_code_blocks)
    ocr_audit_data: dict[str, object] | None = None
    if args.ocr_audit:
        ocr_audit_data = _write_ocr_audit(
            output_dir / "ocr_audit.json",
            page_images,
            questions,
            review_questions,
            rejected_questions,
        )
    asset_association_data, asset_summary = _write_base_extraction_artifacts(
        args,
        output_dir,
        questions,
        review_questions,
        rejected_questions,
        review_rejected_questions,
        columns,
        assets,
        layout_merge_gap,
        layout_padding,
    )
    if args.enrich_ai:
        questions, image_normalization, asset_association_data, asset_summary = _run_enrichment_stage(
            args,
            output_dir,
            platform_questions,
            review_rejected_questions,
            columns,
            assets,
        )
    review_questions = questions if args.enrich_ai else review_questions
    _write_review_and_audit(
        args,
        output_dir,
        review_questions,
        assets,
        asset_association_data,
        asset_summary,
        image_normalization,
        ocr_audit_data,
        document_ai_summary,
        raw_question_count,
        len(platform_questions),
    )
    return 0


def cmd_publish_review(args: argparse.Namespace) -> int:
    if load_dotenv:
        load_dotenv(override=True)
    output_dir = Path(args.output_dir)
    questions_path = output_dir / "questions_enriched.jsonl"
    if not questions_path.exists():
        questions_path = output_dir / "questions_platform.jsonl"
    if not questions_path.exists():
        raise FileNotFoundError("Nao encontrei questions_enriched.jsonl nem questions_platform.jsonl na pasta da execucao.")

    questions = read_questions_jsonl(questions_path)
    assets = read_assets_manifest(output_dir / "assets_manifest.csv")
    columns = load_columns(Path(args.columns) if args.columns else DEFAULT_COLUMNS_PATH)
    image_normalization = _normalize_question_images_for_csv(output_dir, questions, assets)
    duplicate_code_blocks = mark_duplicate_question_codes(questions)
    if duplicate_code_blocks:
        print(
            "Publicacao bloqueavel: "
            f"{duplicate_code_blocks} questao(oes) com codigo_questao duplicado",
            flush=True,
        )
    write_questions_jsonl(questions_path, questions)
    write_assets_manifest(output_dir / "assets_manifest.csv", assets)
    pre_publish_association = _write_asset_association_report(
        output_dir / "asset_question_map.json",
        assets,
        questions,
    )
    pre_publish_review = write_pre_export_review(
        output_dir=output_dir,
        questions=questions,
        assets=assets,
        asset_association=pre_publish_association,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        stage="pre_publish_gate",
        require_public_urls=False,
    )
    critical_issues = int(pre_publish_review.get("critical_issues") or 0)
    if critical_issues:
        raise RuntimeError(
            "Publicacao bloqueada: "
            f"{critical_issues} pendencia(s) critica(s) na revisao pre-envio. "
            f"Abra {pre_publish_review.get('manifest_csv')} e corrija antes de subir."
        )
    publish_summary = publish_approved_assets(
        questions,
        assets,
        upload_cloudinary=not args.no_cloudinary,
    )
    write_questions_jsonl(output_dir / "questions_published.jsonl", questions)
    write_platform_csv(output_dir / "questoes_para_banco_publicado.csv", questions, columns)
    write_platform_csv(output_dir / "questoes_para_banco.csv", questions, columns)
    write_assets_manifest(output_dir / "assets_manifest.csv", assets)
    asset_association_data = _write_asset_association_report(
        output_dir / "asset_question_map.json",
        assets,
        questions,
    )
    write_layout_manifest(
        output_dir / "layout_manifest.json",
        assets,
        layout_detection_rules(),
    )
    review_summary = write_pre_export_review(
        output_dir=output_dir,
        questions=questions,
        assets=assets,
        asset_association=asset_association_data,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        stage="published_cloudinary",
        require_public_urls=not args.no_cloudinary,
    )
    audit_data = audit_questions(output_dir / "questions_published.jsonl", output_dir / "audit.json", Path(args.taxonomy_dir) if args.taxonomy_dir else None)
    audit_data["image_association"] = asset_association_data.get("summary", {})
    audit_data["question_image_normalization"] = image_normalization
    audit_data["pre_export_review"] = review_summary
    audit_data["cloudinary_publish"] = publish_summary
    write_json(output_dir / "audit.json", audit_data)
    write_json(output_dir / "cloudinary_publish.json", publish_summary)
    print(
        "Cloudinary publish: "
        f"{publish_summary.get('uploaded', 0)} uploads; "
        f"{publish_summary.get('failed', 0)} falhas; "
        f"CSV final {output_dir / 'questoes_para_banco.csv'}",
        flush=True,
    )
    print(
        "Revisao final: "
        f"{review_summary.get('needs_review', 0)} pendencias; "
        f"pasta {review_summary.get('review_dir')}",
        flush=True,
    )
    return 0


def cmd_recrop_asset(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir)
    assets_path = output_dir / "assets_manifest.csv"
    assets = read_assets_manifest(assets_path)
    asset = next((item for item in assets if item.asset_id == args.asset_id), None)
    if not asset:
        raise FileNotFoundError(f"asset_id nao encontrado: {args.asset_id}")
    if len(asset.bbox) != 4:
        raise ValueError("asset sem bbox valido para recorte")
    source_pdf = Path(asset.source_pdf)
    if not source_pdf.exists():
        raise FileNotFoundError(f"PDF de origem nao encontrado: {source_pdf}")

    fitz = _fitz()
    manual_bbox: list[float] | None = None
    if args.bbox:
        parts = [part.strip() for part in str(args.bbox).split(",") if part.strip()]
        if len(parts) != 4:
            raise ValueError("--bbox deve conter x0,y0,x1,y1")
        manual_bbox = [float(part) for part in parts]
    with open_pdf_document(source_pdf) as doc:
        page_index = max(0, int(asset.page or 1) - 1)
        if page_index >= len(doc):
            raise ValueError("pagina do asset fora do PDF")
        page = doc[page_index]
        padding = 0.0 if manual_bbox else float(args.padding)
        rect = fitz.Rect(manual_bbox or asset.bbox)
        clip = fitz.Rect(
            max(float(page.rect.x0), float(rect.x0) - padding),
            max(float(page.rect.y0), float(rect.y0) - padding),
            min(float(page.rect.x1), float(rect.x1) + padding),
            min(float(page.rect.y1), float(rect.y1) + padding),
        )
        pix = page.get_pixmap(dpi=args.raster_dpi, clip=clip, alpha=False)
        asset_dir = Path(asset.local_path).parent if asset.local_path else output_dir / "assets" / "recortes_ajustados"
        asset_dir.mkdir(parents=True, exist_ok=True)
        out = unique_path(asset_dir / f"{Path(asset.local_path or asset.asset_id).stem}_recrop.png")
        pix.save(str(out))
        width = int(pix.width)
        height = int(pix.height)
        pix = None

    old_refs = {ref for ref in [asset.url, asset.local_path] if ref}
    asset.local_path = str(out)
    asset.url = str(out)
    asset.width = width
    asset.height = height
    asset.bbox = [round(float(value), 2) for value in [clip.x0, clip.y0, clip.x1, clip.y1]]
    asset.sha1 = file_sha1(out)
    note = "recrop_manual_bbox" if manual_bbox else f"recrop_manual_padding_{args.padding}"
    asset.notes = "; ".join(part for part in [asset.notes, note] if part)
    write_assets_manifest(assets_path, assets)

    updated_questions: list[QuestionRecord] = []
    for questions_path in [
        output_dir / "questions_enriched.jsonl",
        output_dir / "questions_platform.jsonl",
        output_dir / "questions.jsonl",
    ]:
        if not questions_path.exists():
            continue
        questions = read_questions_jsonl(questions_path)
        changed = False
        for question in questions:
            new_refs = []
            for ref in question.imagem_url:
                if ref in old_refs:
                    new_refs.append(str(out))
                    changed = True
                else:
                    new_refs.append(ref)
            question.imagem_url = new_refs
            question.tem_imagem = bool(new_refs)
        if changed:
            write_questions_jsonl(questions_path, questions)
        if questions_path.name in {"questions_enriched.jsonl", "questions_platform.jsonl"} and questions:
            updated_questions = questions
            if questions_path.name == "questions_enriched.jsonl":
                break

    if not updated_questions:
        updated_questions = read_questions_jsonl(output_dir / "questions.jsonl")
    asset_association_data = _write_asset_association_report(output_dir / "asset_question_map.json", assets, updated_questions)
    review_summary = write_pre_export_review(
        output_dir=output_dir,
        questions=updated_questions,
        assets=assets,
        asset_association=asset_association_data,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        stage="pre_cloudinary_recrop",
        require_public_urls=False,
    )
    write_json(output_dir / "recrop_last.json", {"asset_id": args.asset_id, "new_path": str(out), "review": review_summary})
    print(f"Recorte ajustado: {args.asset_id} -> {out}", flush=True)
    print(f"Revisao atualizada: {review_summary.get('review_dir')}", flush=True)
    return 0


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


def _remove_asset_refs_from_file(path: Path, refs: set[str], code: str) -> tuple[list[QuestionRecord], int]:
    if not path.exists():
        return [], 0
    questions = read_questions_jsonl(path)
    changed = 0
    for question in questions:
        if code and str(question.codigo_questao or "").strip() != code:
            continue
        current_refs = list(question.imagem_url or [])
        kept = [ref for ref in current_refs if not (_ref_keys(ref) & refs)]
        if len(kept) != len(current_refs):
            question.imagem_url = kept
            question.tem_imagem = bool(kept)
            changed += 1
    if changed:
        write_questions_jsonl(path, questions)
    return questions, changed


def _preferred_questions(output_dir: Path) -> list[QuestionRecord]:
    for questions_path in [
        output_dir / "questions_enriched.jsonl",
        output_dir / "questions_platform.jsonl",
        output_dir / "questions_published.jsonl",
        output_dir / "questions.jsonl",
    ]:
        if questions_path.exists():
            return read_questions_jsonl(questions_path)
    return []


def _parse_bbox_arg(value: str) -> list[float]:
    parts = [part.strip() for part in str(value or "").split(",") if part.strip()]
    if len(parts) != 4:
        raise ValueError("--bbox deve conter x0,y0,x1,y1")
    bbox = [float(part) for part in parts]
    if bbox[2] <= bbox[0] or bbox[3] <= bbox[1]:
        raise ValueError("--bbox invalido: x1/y1 precisam ser maiores que x0/y0")
    return bbox


def _append_manual_image_to_file(path: Path, code: str, image_ref: str) -> tuple[list[QuestionRecord], int]:
    if not path.exists():
        return [], 0
    questions = read_questions_jsonl(path)
    changed = 0
    for question in questions:
        if str(question.codigo_questao or "").strip() != code:
            continue
        refs = [ref for ref in list(question.imagem_url or []) if str(ref or "").strip()]
        if image_ref not in refs:
            refs.append(image_ref)
            question.imagem_url = refs
            question.tem_imagem = True
            _append_observation(question, "imagem adicionada manualmente na revisao")
            changed += 1
    if changed:
        write_questions_jsonl(path, questions)
    return questions, changed


def cmd_add_image_asset(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir)
    code = str(args.codigo_questao or "").strip()
    if not code:
        raise ValueError("--codigo-questao obrigatorio")
    page_number = int(args.page or 0)
    if page_number <= 0:
        raise ValueError("--page obrigatorio")
    bbox = _parse_bbox_arg(args.bbox)

    assets_path = output_dir / "assets_manifest.csv"
    assets = read_assets_manifest(assets_path)
    page_asset = next(
        (
            asset
            for asset in assets
            if int(asset.page or 0) == page_number and asset.kind == "page_raster" and asset.source_pdf
        ),
        None,
    ) or next((asset for asset in assets if int(asset.page or 0) == page_number and asset.source_pdf), None)
    if not page_asset:
        raise FileNotFoundError(f"nao encontrei raster ou PDF de origem para a pagina {page_number}")

    source_pdf = Path(page_asset.source_pdf)
    if not source_pdf.exists():
        raise FileNotFoundError(f"PDF de origem nao encontrado: {source_pdf}")

    fitz = _fitz()
    with open_pdf_document(source_pdf) as doc:
        page_index = page_number - 1
        if page_index < 0 or page_index >= len(doc):
            raise ValueError("pagina fora do PDF")
        page = doc[page_index]
        rect = fitz.Rect(bbox)
        clip = fitz.Rect(
            max(float(page.rect.x0), float(rect.x0)),
            max(float(page.rect.y0), float(rect.y0)),
            min(float(page.rect.x1), float(rect.x1)),
            min(float(page.rect.y1), float(rect.y1)),
        )
        if clip.width <= 0 or clip.height <= 0:
            raise ValueError("bbox fora dos limites da pagina")
        pix = page.get_pixmap(dpi=args.raster_dpi, clip=clip, alpha=False)
        page_width = round(float(page.rect.width), 2)
        page_height = round(float(page.rect.height), 2)
        asset_dir = output_dir / "assets" / "recortes_manuais"
        asset_dir.mkdir(parents=True, exist_ok=True)
        safe_code = slug(code, "questao")
        out = unique_path(asset_dir / f"{safe_code}_p{page_number}_manual.png")
        pix.save(str(out))
        width = int(pix.width)
        height = int(pix.height)
        pix = None

    existing_ids = {str(asset.asset_id or "") for asset in assets}
    base_asset_id = f"manual:{safe_code}:p{page_number}:imagem"
    asset_id = base_asset_id
    suffix = 2
    while asset_id in existing_ids:
        asset_id = f"{base_asset_id}{suffix}"
        suffix += 1

    new_asset = AssetRecord(
        asset_id=asset_id,
        source_pdf=str(source_pdf),
        page=page_number,
        kind="manual_question_image",
        local_path=str(out),
        url=str(out),
        sha1=file_sha1(out),
        public_id="",
        width=width,
        height=height,
        bbox=[round(float(value), 2) for value in [clip.x0, clip.y0, clip.x1, clip.y1]],
        page_width=float(page_asset.page_width or 0) or page_width,
        page_height=float(page_asset.page_height or 0) or page_height,
        detector="manual_review_crop",
        role_hint="imagem_cloudinary",
        notes=f"manual_image_added: {code}",
    )
    assets.append(new_asset)
    write_assets_manifest(assets_path, assets)

    changed_questions = 0
    candidate_questions: list[QuestionRecord] = []
    for questions_path in [
        output_dir / "questions_enriched.jsonl",
        output_dir / "questions_platform.jsonl",
        output_dir / "questions_published.jsonl",
        output_dir / "questions.jsonl",
    ]:
        questions, changed = _append_manual_image_to_file(questions_path, code, str(out))
        changed_questions += changed
        if questions and questions_path.name == "questions_enriched.jsonl":
            candidate_questions = questions
        elif questions and not candidate_questions and questions_path.name in {"questions_platform.jsonl", "questions_published.jsonl"}:
            candidate_questions = questions

    if not changed_questions:
        raise FileNotFoundError(f"questao nao encontrada para adicionar imagem: {code}")
    if not candidate_questions:
        candidate_questions = _preferred_questions(output_dir)

    image_normalization = _normalize_question_images_for_csv(output_dir, candidate_questions, assets)
    for preferred_path in [
        output_dir / "questions_enriched.jsonl",
        output_dir / "questions_platform.jsonl",
        output_dir / "questions_published.jsonl",
        output_dir / "questions.jsonl",
    ]:
        if preferred_path.exists():
            write_questions_jsonl(preferred_path, candidate_questions)
            break
    write_assets_manifest(assets_path, assets)

    columns = load_columns(DEFAULT_COLUMNS_PATH)
    for csv_name in [
        "questions.csv",
        "questoes_para_banco.csv",
        "questoes_para_banco_bruto.csv",
        "questoes_para_banco_completo.csv",
        "questoes_para_banco_publicado.csv",
    ]:
        csv_path = output_dir / csv_name
        if csv_path.exists():
            write_platform_csv(csv_path, candidate_questions, columns)

    asset_association_data = _write_asset_association_report(output_dir / "asset_question_map.json", assets, candidate_questions)
    review_summary = write_pre_export_review(
        output_dir=output_dir,
        questions=candidate_questions,
        assets=assets,
        asset_association=asset_association_data,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        stage="pre_cloudinary_manual_image",
        require_public_urls=False,
    )
    audit_input = output_dir / "questions_enriched.jsonl"
    if not audit_input.exists():
        audit_input = output_dir / "questions_platform.jsonl"
    if audit_input.exists():
        audit_data = audit_questions(audit_input, output_dir / "audit.json", Path(args.taxonomy_dir) if args.taxonomy_dir else None)
        audit_data["image_association"] = asset_association_data.get("summary", {})
        audit_data["pre_export_review"] = review_summary
        write_json(output_dir / "audit.json", audit_data)

    write_json(
        output_dir / "add_image_last.json",
        {
            "asset_id": asset_id,
            "codigo_questao": code,
            "page": page_number,
            "new_path": str(out),
            "image_normalization": image_normalization,
            "review": review_summary,
        },
    )
    print(f"Imagem adicionada: {code}; {asset_id} -> {out}", flush=True)
    print(f"CSV atualizado: {output_dir / 'questoes_para_banco.csv'}", flush=True)
    print(f"Revisao atualizada: {review_summary.get('review_dir')}", flush=True)
    return 0


def cmd_remove_image_asset(args: argparse.Namespace) -> int:
    output_dir = Path(args.output_dir)
    asset_id = str(args.asset_id or "").strip()
    code = str(args.codigo_questao or "").strip()
    if not asset_id:
        raise ValueError("--asset-id obrigatorio")

    assets_path = output_dir / "assets_manifest.csv"
    assets = read_assets_manifest(assets_path)
    asset = next((item for item in assets if str(item.asset_id or "").strip() == asset_id), None)
    if not asset:
        raise FileNotFoundError(f"asset nao encontrado: {asset_id}")

    refs = _ref_keys(asset.url, asset.local_path)
    note = "manual_image_removed"
    if code:
        note = f"{note}: {code}"
    existing_notes = [part.strip() for part in str(asset.notes or "").split(";") if part.strip()]
    if not any(part.startswith("manual_image_removed") for part in existing_notes):
        existing_notes.append(note)
    asset.notes = "; ".join(existing_notes)
    write_assets_manifest(assets_path, assets)

    changed_questions = 0
    candidate_questions: list[QuestionRecord] = []
    for questions_path in [
        output_dir / "questions_enriched.jsonl",
        output_dir / "questions_platform.jsonl",
        output_dir / "questions_published.jsonl",
        output_dir / "questions.jsonl",
    ]:
        questions, changed = _remove_asset_refs_from_file(questions_path, refs, code)
        changed_questions += changed
        if questions and questions_path.name == "questions_enriched.jsonl":
            candidate_questions = questions
        elif questions and not candidate_questions and questions_path.name in {"questions_platform.jsonl", "questions_published.jsonl"}:
            candidate_questions = questions

    if not candidate_questions:
        candidate_questions = _preferred_questions(output_dir)
    if not candidate_questions:
        raise FileNotFoundError("nao encontrei questoes para atualizar")

    columns = load_columns(DEFAULT_COLUMNS_PATH)
    for csv_name in [
        "questions.csv",
        "questoes_para_banco.csv",
        "questoes_para_banco_bruto.csv",
        "questoes_para_banco_completo.csv",
        "questoes_para_banco_publicado.csv",
    ]:
        csv_path = output_dir / csv_name
        if csv_path.exists():
            write_platform_csv(csv_path, candidate_questions, columns)

    asset_association_data = _write_asset_association_report(output_dir / "asset_question_map.json", assets, candidate_questions)
    review_summary = write_pre_export_review(
        output_dir=output_dir,
        questions=candidate_questions,
        assets=assets,
        asset_association=asset_association_data,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        stage="pre_cloudinary_remove_image",
        require_public_urls=False,
    )
    audit_input = output_dir / "questions_enriched.jsonl"
    if not audit_input.exists():
        audit_input = output_dir / "questions_platform.jsonl"
    if audit_input.exists():
        audit_data = audit_questions(audit_input, output_dir / "audit.json", Path(args.taxonomy_dir) if args.taxonomy_dir else None)
        audit_data["image_association"] = asset_association_data.get("summary", {})
        audit_data["pre_export_review"] = review_summary
        write_json(output_dir / "audit.json", audit_data)

    write_json(
        output_dir / "remove_image_last.json",
        {"asset_id": asset_id, "codigo_questao": code, "changed_questions": changed_questions, "review": review_summary},
    )
    print(f"Imagem removida do CSV: {asset_id}", flush=True)
    if code:
        print(f"Questao mantida: {code}", flush=True)
    print(f"CSV atualizado: {output_dir / 'questoes_para_banco.csv'}", flush=True)
    print(f"Revisao atualizada: {review_summary.get('review_dir')}", flush=True)
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    data = audit_questions(
        Path(args.input),
        Path(args.output),
        Path(args.taxonomy_dir) if args.taxonomy_dir else None,
    )
    print(data)
    return 0


def cmd_enrich(args: argparse.Namespace) -> int:
    if load_dotenv:
        load_dotenv(override=True)
    input_path = Path(args.input)
    output_dir = Path(args.output_dir) if args.output_dir else input_path.parent
    output_dir.mkdir(parents=True, exist_ok=True)
    questions = read_questions_jsonl(input_path)
    columns = load_columns(Path(args.columns) if args.columns else DEFAULT_COLUMNS_PATH)
    write_platform_csv(output_dir / "questoes_para_banco_bruto.csv", questions, columns)
    enriched = enrich_questions_with_gemini(
        questions,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        model=args.ai_model or None,
        batch_size=args.ai_batch_size,
        limit=args.ai_limit,
        force=args.ai_force,
        workers=args.ai_workers,
        provider=args.ai_provider or None,
        openai_model=args.openai_model or None,
    )
    write_questions_jsonl(output_dir / "questions_enriched.jsonl", enriched)
    write_platform_csv(output_dir / "questoes_para_banco_completo.csv", enriched, columns)
    write_platform_csv(output_dir / "questoes_para_banco.csv", enriched, columns)
    audit_questions(output_dir / "questions_enriched.jsonl", output_dir / "audit.json", Path(args.taxonomy_dir) if args.taxonomy_dir else None)
    print(f"questoes enriquecidas: {len(enriched)}")
    print(f"csv para upload: {output_dir / 'questoes_para_banco.csv'}")
    return 0


def cmd_enrich_csv(args: argparse.Namespace) -> int:
    if load_dotenv:
        load_dotenv(override=True)
    input_path = Path(args.input)
    output_path = Path(args.output) if args.output else input_path.with_name(f"{input_path.stem}_gemini.csv")
    questions = enrich_platform_csv(
        input_path=input_path,
        output_path=output_path,
        taxonomy_dir=Path(args.taxonomy_dir) if args.taxonomy_dir else None,
        model=args.ai_model or None,
        batch_size=args.ai_batch_size,
        limit=args.ai_limit,
        force=args.ai_force,
        workers=args.ai_workers,
        provider=args.ai_provider or None,
        openai_model=args.openai_model or None,
    )
    print(f"CSV enriquecido com Gemini: {output_path}")
    print(f"questoes enriquecidas: {len(questions)}")
    return 0


def cmd_check_secrets(args: argparse.Namespace) -> int:
    if load_dotenv:
        load_dotenv(override=True)
    data = check_secrets()
    print(json.dumps(data, ensure_ascii=False, indent=2))
    missing = [
        name
        for name, details in data.items()
        if args.strict and isinstance(details, dict) and not details.get("optional") and not details.get("configured")
    ]
    if missing:
        print(f"segredos ausentes: {', '.join(missing)}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="provas-ai", description="Pipeline MVP de Document AI para provas em PDF.")
    sub = parser.add_subparsers(dest="command", required=True)

    inv = sub.add_parser("inventory", help="Inventaria PDFs e infere banca/aplicacao.")
    inv.add_argument("--root", required=True)
    inv.add_argument("--output", required=True)
    inv.add_argument("--taxonomy-dir", default="")
    inv.set_defaults(func=cmd_inventory)

    ext = sub.add_parser("extract", help="Extrai questoes de multipla escolha de um PDF.")
    ext.add_argument("--input", required=True)
    ext.add_argument("--output-dir", required=True)
    ext.add_argument("--columns", default="")
    ext.add_argument("--taxonomy-dir", default="")
    ext.add_argument("--start-page", type=int, default=1)
    ext.add_argument("--limit-pages", type=int, default=0)
    ext.add_argument("--rasterize-pages", action="store_true")
    ext.add_argument("--ocr-audit", action="store_true", help="Usa Tesseract nas paginas rasterizadas para conferir a cobertura da extracao.")
    ext.add_argument("--raster-dpi", type=int, default=180)
    ext.add_argument("--upload-cloudinary", action="store_true")
    ext.add_argument("--require-multiple-choice", action="store_true", help="Gera CSV apenas com questoes A-D/A-E; abertas ficam em questions_rejeitadas.jsonl.")
    ext.add_argument("--fail-on-discursive", action="store_true", help="Mantido por compatibilidade; questoes discursivas agora sao puladas sem abortar.")
    ext.add_argument("--document-ai", action="store_true", help="Usa Google Document AI como fonte primaria de texto/layout quando configurado.")
    ext.add_argument("--extract-layout-assets", action="store_true", help="Recorta diagramas/desenhos e regioes nao textuais como imagens.")
    ext.add_argument("--layout-min-area", type=float, default=900.0, help="Area minima em pontos para considerar um bloco visual.")
    ext.add_argument("--layout-merge-gap", type=float, default=10.0, help="Distancia em pontos para agrupar desenhos proximos.")
    ext.add_argument("--layout-padding", type=float, default=6.0, help="Margem em pontos aplicada ao crop de layout.")
    ext.add_argument("--extract-ai", action="store_true", help="Extrai questoes por Gemini analisando a imagem da pagina.")
    ext.add_argument("--enrich-ai", action="store_true", help="Completa campos do CSV com Gemini.")
    ext.add_argument("--ai-provider", choices=["auto", "gemini", "openai"], default="", help="Provedor de IA para extracao visual/enriquecimento; auto usa Gemini e OpenAI quando configurados.")
    ext.add_argument("--ai-model", default="")
    ext.add_argument("--openai-model", default="")
    ext.add_argument("--ai-batch-size", type=int, default=4)
    ext.add_argument("--ai-limit", type=int, default=0, help="Limita quantas questoes serao enriquecidas; 0 processa todas.")
    ext.add_argument("--ai-workers", type=int, default=0, help="Workers paralelos para Gemini; 0 usa GEMINI_WORKERS.")
    ext.add_argument("--ai-force", action="store_true", help="Sobrescreve campos ja preenchidos.")
    ext.set_defaults(func=cmd_extract)

    enrich = sub.add_parser("enrich", help="Completa campos de questions.jsonl com Gemini e gera CSV de upload.")
    enrich.add_argument("--input", required=True)
    enrich.add_argument("--output-dir", default="")
    enrich.add_argument("--columns", default="")
    enrich.add_argument("--taxonomy-dir", default="")
    enrich.add_argument("--ai-model", default="")
    enrich.add_argument("--openai-model", default="")
    enrich.add_argument("--ai-provider", choices=["auto", "gemini", "openai"], default="auto")
    enrich.add_argument("--ai-batch-size", type=int, default=4)
    enrich.add_argument("--ai-limit", type=int, default=0)
    enrich.add_argument("--ai-workers", type=int, default=0)
    enrich.add_argument("--ai-force", action="store_true")
    enrich.set_defaults(func=cmd_enrich)

    enrich_csv = sub.add_parser("enrich-csv", help="Completa um CSV final da plataforma com Gemini e taxonomias.")
    enrich_csv.add_argument("--input", required=True)
    enrich_csv.add_argument("--output", default="")
    enrich_csv.add_argument("--taxonomy-dir", default="")
    enrich_csv.add_argument("--ai-model", default="")
    enrich_csv.add_argument("--openai-model", default="")
    enrich_csv.add_argument("--ai-provider", choices=["auto", "gemini", "openai"], default="auto")
    enrich_csv.add_argument("--ai-batch-size", type=int, default=4)
    enrich_csv.add_argument("--ai-limit", type=int, default=0)
    enrich_csv.add_argument("--ai-workers", type=int, default=0)
    enrich_csv.add_argument("--ai-force", action="store_true", default=True)
    enrich_csv.set_defaults(func=cmd_enrich_csv)

    publish = sub.add_parser("publish-review", help="Depois da revisao, sobe assets aprovados ao Cloudinary e gera CSV final.")
    publish.add_argument("--output-dir", required=True)
    publish.add_argument("--columns", default="")
    publish.add_argument("--taxonomy-dir", default="")
    publish.add_argument("--no-cloudinary", action="store_true", help="Regera o pacote sem publicar no Cloudinary.")
    publish.set_defaults(func=cmd_publish_review)

    recrop = sub.add_parser("recrop-asset", help="Refaz um crop local antes de publicar no Cloudinary.")
    recrop.add_argument("--output-dir", required=True)
    recrop.add_argument("--asset-id", required=True)
    recrop.add_argument("--padding", type=float, default=12.0)
    recrop.add_argument("--bbox", default="", help="BBox em pontos do PDF: x0,y0,x1,y1.")
    recrop.add_argument("--raster-dpi", type=int, default=180)
    recrop.add_argument("--taxonomy-dir", default="")
    recrop.set_defaults(func=cmd_recrop_asset)

    add_image = sub.add_parser("add-image-asset", help="Adiciona manualmente uma imagem recortada a uma questao.")
    add_image.add_argument("--output-dir", required=True)
    add_image.add_argument("--codigo-questao", required=True)
    add_image.add_argument("--page", type=int, required=True)
    add_image.add_argument("--bbox", required=True, help="BBox em pontos do PDF: x0,y0,x1,y1.")
    add_image.add_argument("--raster-dpi", type=int, default=180)
    add_image.add_argument("--taxonomy-dir", default="")
    add_image.set_defaults(func=cmd_add_image_asset)

    remove_image = sub.add_parser("remove-image-asset", help="Remove so a imagem associada a uma questao e refaz a revisao.")
    remove_image.add_argument("--output-dir", required=True)
    remove_image.add_argument("--asset-id", required=True)
    remove_image.add_argument("--codigo-questao", default="")
    remove_image.add_argument("--taxonomy-dir", default="")
    remove_image.set_defaults(func=cmd_remove_image_asset)

    audit = sub.add_parser("audit", help="Gera metricas de qualidade de questions.jsonl.")
    audit.add_argument("--input", required=True)
    audit.add_argument("--output", required=True)
    audit.add_argument("--taxonomy-dir", default="")
    audit.set_defaults(func=cmd_audit)

    secrets = sub.add_parser("check-secrets", help="Confere variaveis de Gemini/Cloudinary sem imprimir segredos.")
    secrets.add_argument("--strict", action="store_true", help="Retorna erro se Gemini ou Cloudinary nao estiverem configurados.")
    secrets.set_defaults(func=cmd_check_secrets)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        code = args.func(args)
    except PdfUnprocessableError as exc:
        print(f"PdfUnprocessableError: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc
    except Exception as exc:
        print(f"erro: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    raise SystemExit(code)


if __name__ == "__main__":
    main()
