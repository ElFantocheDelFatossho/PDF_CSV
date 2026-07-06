from __future__ import annotations

import os
import re
from pathlib import Path

from .models import AssetRecord
from .utils import ensure_dir, file_sha1, slug, unique_path


DEFAULT_LAYOUT_MIN_AREA = 900.0
DEFAULT_LAYOUT_MERGE_GAP = 10.0
DEFAULT_LAYOUT_PADDING = 6.0
DEFAULT_LAYOUT_MAX_PAGE_RATIO = 0.75
FORMULA_MIN_AREA = 48.0
FORMULA_MARKER_RE = re.compile(
    r"[\u2264\u2265\u2260\u2248\u00b1\u00d7\u00f7\u221a\u2211\u222b"
    r"\u03c0\u0394\u03b8\u03bb\u03bc\u03a9\u2192\u2190\u2194\u221e"
    r"\u221d\u2208\u2209\u222a\u2229\u2227\u2228\u00ac]|"
    r"[\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079"
    r"\u207a\u207b\u207c\u2080\u2081\u2082\u2083\u2084\u2085\u2086"
    r"\u2087\u2088\u2089\u208a\u208b\u208c]"
)
FORMULA_EXPR_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:sen|cos|tg|tan|log|ln|lim)\s*(?:[_\d({]|\w)|"
    r"\b(?:mol|mmol|m/s|kg|n/m|j/mol)\b|"
    r"\b[A-Z][a-z]?\d{1,3}(?:[A-Z][a-z]?\d{0,3})+\b|"
    r"(?:\b[A-Za-z]\b|\d|[)\]])\s*(?:=|<|>|\+|/|\*|\^)\s*(?:\b[A-Za-z]\b|\d|[(\[])"
    r")"
)
MATH_FONT_RE = re.compile(r"(?i)(?:cambria\s+math|math|symbol|stix|latinmodern|cmsy|cmmi|cmex)")
MATH_OPERATOR_RE = re.compile(
    r"(?:=|<|>|\+|\*|/|\^|[\u2264\u2265\u2260\u2248\u00b1\u00d7\u00f7"
    r"\u221a\u2211\u222b\u2192\u2190\u2194\u21d2\u27f6\u221e]|"
    r"(?<=[\d)\]\u2080-\u2089])-(?=[\d(\[\u2080-\u2089]))"
)
CHEMICAL_FORMULA_RE = re.compile(r"\b(?:[A-Z][a-z]?\d*){2,}(?:[+\-])?\b")
MATH_FUNCTION_RE = re.compile(r"(?i)\b(?:sen|cos|tg|tan|log|ln|lim)\s*(?:[_\d({]|\w)")
PROSE_WORD_RE = re.compile(r"[A-Za-z\u00c0-\u024f]{3,}")
HYPHENATED_WORD_RE = re.compile(r"[A-Za-z\u00c0-\u024f]+(?:-[A-Za-z\u00c0-\u024f]+)+")
ALT_LABEL_RE = re.compile(r"^\s*\(?[A-Ea-e]\)?[\)\.\-:]")
MATH_WORD_ALLOWLIST = {
    "cos",
    "j/mol",
    "kg",
    "lim",
    "ln",
    "log",
    "m/s",
    "mmol",
    "mol",
    "sen",
    "tan",
    "tg",
}
ASCII_CHEM_TRANSLATION = str.maketrans(
    {
        "\u2192": "->",
        "\u2190": "<-",
        "\u2194": "<->",
        "\u21d2": "->",
        "\u27f6": "->",
        "\u00b9": "1",
        "\u00b2": "2",
        "\u00b3": "3",
        "\u2074": "4",
        "\u2075": "5",
        "\u2076": "6",
        "\u2077": "7",
        "\u2078": "8",
        "\u2079": "9",
        "\u2070": "0",
        "\u207a": "+",
        "\u207b": "-",
        "\u2081": "1",
        "\u2082": "2",
        "\u2083": "3",
        "\u2084": "4",
        "\u2085": "5",
        "\u2086": "6",
        "\u2087": "7",
        "\u2088": "8",
        "\u2089": "9",
        "\u2080": "0",
        "\u208a": "+",
        "\u208b": "-",
    }
)
CHEMISTRY_STAGE_RE = re.compile(r"(?i)^\s*(?:etapa|reacao|rea[cç][aã]o|global|equacao|equa[cç][aã]o)[\w\s:.-]*")


def _fitz():
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise RuntimeError("PyMuPDF nao esta instalado. Rode: python -m pip install -e .") from exc
    return fitz


def maybe_upload_cloudinary(path: Path, public_id: str, enabled: bool) -> tuple[str, str, str]:
    if not enabled:
        return str(path), "", ""
    try:
        import cloudinary  # type: ignore
        import cloudinary.uploader  # type: ignore
    except ImportError as exc:
        raise RuntimeError("cloudinary nao esta instalado. Rode: python -m pip install -e .[cloud]") from exc

    cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME", "")
    api_key = os.getenv("CLOUDINARY_API_KEY", "")
    api_secret = os.getenv("CLOUDINARY_API_SECRET", "")
    if cloud_name and api_key and api_secret:
        cloudinary.config(cloud_name=cloud_name, api_key=api_key, api_secret=api_secret, secure=True)

    folder = os.getenv("CLOUDINARY_FOLDER", "provas-ai").strip("/")
    try:
        response = cloudinary.uploader.upload(
            str(path),
            public_id=f"{folder}/{public_id}" if folder else public_id,
            overwrite=True,
            resource_type="image",
        )
    except Exception as exc:
        return str(path), "", f"cloudinary_upload_failed: {exc}"
    return response.get("secure_url", ""), response.get("public_id", ""), ""


def layout_detection_rules(
    min_area: float = DEFAULT_LAYOUT_MIN_AREA,
    merge_gap: float = DEFAULT_LAYOUT_MERGE_GAP,
    padding: float = DEFAULT_LAYOUT_PADDING,
    max_page_ratio: float = DEFAULT_LAYOUT_MAX_PAGE_RATIO,
) -> dict[str, object]:
    return {
        "version": 1,
        "detectors": ["page.get_images", "page.get_image_rects", "page.get_drawings", "page.get_text(dict)"],
        "native_images": {
            "extract_original_embedded_file": True,
            "min_bytes": 1024,
        },
        "vector_layout_crops": {
            "enabled": True,
            "min_area_points": min_area,
            "merge_gap_points": merge_gap,
            "crop_padding_points": padding,
            "max_page_area_ratio": max_page_ratio,
        },
        "formula_text_crops": {
            "enabled": True,
            "math_symbols_as_images": True,
            "plain_chemical_equations_as_text": True,
            "crop_padding_points": padding,
        },
        "csv_mapping": {
            "column": "imagem_url",
            "multi_value_separator": " | ",
        },
    }


def _bbox(rect: object) -> list[float]:
    return [
        round(float(rect.x0), 2),
        round(float(rect.y0), 2),
        round(float(rect.x1), 2),
        round(float(rect.y1), 2),
    ]


def _clip_rect(fitz: object, page_rect: object, rect: object) -> object:
    return fitz.Rect(
        max(float(page_rect.x0), float(rect.x0)),
        max(float(page_rect.y0), float(rect.y0)),
        min(float(page_rect.x1), float(rect.x1)),
        min(float(page_rect.y1), float(rect.y1)),
    )


def _expand_rect(fitz: object, rect: object, amount: float) -> object:
    return fitz.Rect(
        float(rect.x0) - amount,
        float(rect.y0) - amount,
        float(rect.x1) + amount,
        float(rect.y1) + amount,
    )


def _expand_rect_xy(fitz: object, rect: object, x_amount: float, y_amount: float) -> object:
    return fitz.Rect(
        float(rect.x0) - x_amount,
        float(rect.y0) - y_amount,
        float(rect.x1) + x_amount,
        float(rect.y1) + y_amount,
    )


def _rect_area(rect: object) -> float:
    return max(0.0, float(rect.x1) - float(rect.x0)) * max(0.0, float(rect.y1) - float(rect.y0))


def _rect_intersects(a: object, b: object) -> bool:
    return not (
        float(a.x1) < float(b.x0)
        or float(b.x1) < float(a.x0)
        or float(a.y1) < float(b.y0)
        or float(b.y1) < float(a.y0)
    )


def _union_rect(fitz: object, a: object, b: object) -> object:
    return fitz.Rect(
        min(float(a.x0), float(b.x0)),
        min(float(a.y0), float(b.y0)),
        max(float(a.x1), float(b.x1)),
        max(float(a.y1), float(b.y1)),
    )


def _is_visual_candidate(rect: object, page_rect: object, min_area: float, max_page_ratio: float) -> bool:
    width = max(0.0, float(rect.x1) - float(rect.x0))
    height = max(0.0, float(rect.y1) - float(rect.y0))
    area = width * height
    page_area = _rect_area(page_rect)
    if width < 18 or height < 18:
        return False
    if area < min_area:
        return False
    if page_area and area / page_area > max_page_ratio:
        return False
    return True


def _cluster_rects(fitz: object, rects: list[object], page_rect: object, merge_gap: float) -> list[object]:
    clusters: list[object] = []
    for rect in sorted(rects, key=lambda item: (float(item.y0), float(item.x0))):
        clipped = _clip_rect(fitz, page_rect, rect)
        merged = False
        for idx, cluster in enumerate(clusters):
            if _rect_intersects(_expand_rect(fitz, cluster, merge_gap), clipped):
                clusters[idx] = _union_rect(fitz, cluster, clipped)
                merged = True
                break
        if not merged:
            clusters.append(clipped)

    changed = True
    while changed:
        changed = False
        merged_clusters: list[object] = []
        for rect in clusters:
            for idx, cluster in enumerate(merged_clusters):
                if _rect_intersects(_expand_rect(fitz, cluster, merge_gap), rect):
                    merged_clusters[idx] = _union_rect(fitz, cluster, rect)
                    changed = True
                    break
            else:
                merged_clusters.append(rect)
        clusters = merged_clusters
    return clusters


def _drawing_rects(page: object, fitz: object, min_area: float, max_page_ratio: float) -> list[object]:
    rects: list[object] = []
    for drawing in page.get_drawings():
        raw_rect = drawing.get("rect")
        if not raw_rect:
            continue
        rect = fitz.Rect(raw_rect)
        if _is_visual_candidate(rect, page.rect, min_area, max_page_ratio):
            rects.append(rect)
    return rects


def _text_of_line(line: dict[str, object]) -> str:
    spans = line.get("spans") or []
    return "".join(str(span.get("text", "")) for span in spans if isinstance(span, dict)).strip()


def _math_operator_count(text: str) -> int:
    return len(MATH_OPERATOR_RE.findall(text))


def _prose_words(text: str) -> list[str]:
    words: list[str] = []
    for word in PROSE_WORD_RE.findall(text):
        normalized = word.lower()
        if normalized in MATH_WORD_ALLOWLIST:
            continue
        words.append(word)
    return words


def _looks_like_plain_prose(text: str) -> bool:
    words = _prose_words(text)
    if len(words) >= 5:
        return True
    if len(words) >= 3 and HYPHENATED_WORD_RE.search(text):
        return True
    return False


def _is_plain_chemical_notation(text: str) -> bool:
    """Equacoes quimicas simples ficam como texto ASCII, nao como imagem."""
    normalized = text.translate(ASCII_CHEM_TRANSLATION)
    if not CHEMICAL_FORMULA_RE.search(normalized):
        return False
    if any(symbol in normalized for symbol in ["sqrt", "∫", "∑", "≤", "≥"]):
        return False
    if MATH_FUNCTION_RE.search(normalized):
        return False
    without_labels = CHEMISTRY_STAGE_RE.sub("", normalized)
    tokens_only = re.sub(
        r"(?i)(?:[A-Z][a-z]?\d*){1,6}(?:[+\-])?|->|<-|<->|\+|=|\(|\)|\.|,|:|;|\s|\d+|[aqslg]",
        "",
        without_labels,
    )
    return not tokens_only.strip()


def _line_has_formula(line: dict[str, object]) -> bool:
    text = _text_of_line(line)
    if not text or len(text) > 180:
        return False
    if ALT_LABEL_RE.match(text):
        return False
    spans = [span for span in (line.get("spans") or []) if isinstance(span, dict)]
    fonts = " ".join(str(span.get("font", "")) for span in spans)

    operator_count = _math_operator_count(text)
    prose_count = len(_prose_words(text))
    has_formula_marker = bool(FORMULA_MARKER_RE.search(text))
    has_formula_expr = bool(FORMULA_EXPR_RE.search(text))
    has_chemical_formula = bool(CHEMICAL_FORMULA_RE.search(text))
    has_math_function = bool(MATH_FUNCTION_RE.search(text))
    looks_like_prose = _looks_like_plain_prose(text)

    if _is_plain_chemical_notation(text):
        return False
    if prose_count >= 2:
        return False
    if looks_like_prose and not (has_formula_marker or has_chemical_formula or has_math_function):
        return False
    if HYPHENATED_WORD_RE.search(text) and not (has_formula_marker or has_chemical_formula or has_math_function):
        return False
    if MATH_FONT_RE.search(fonts) and (has_formula_marker or has_formula_expr or operator_count >= 2):
        return True
    if has_formula_marker and not (looks_like_prose and operator_count == 0):
        return True
    if has_chemical_formula and operator_count >= 1:
        return True
    if operator_count >= 2 and has_formula_expr:
        return True
    return bool(has_formula_expr and len(text) <= 90 and operator_count >= 1)


def _formula_rects(page: object, fitz: object, max_page_ratio: float) -> list[object]:
    rects: list[object] = []
    try:
        text_dict = page.get_text("dict")
    except Exception:
        return rects
    for block in text_dict.get("blocks", []):
        if not isinstance(block, dict):
            continue
        for line in block.get("lines", []) or []:
            if not isinstance(line, dict) or not _line_has_formula(line):
                continue
            bbox = line.get("bbox")
            if not bbox:
                continue
            rect = fitz.Rect(bbox)
            area = _rect_area(rect)
            page_area = _rect_area(page.rect)
            if area < FORMULA_MIN_AREA:
                continue
            if page_area and area / page_area > max_page_ratio:
                continue
            if float(rect.width) < 8 or float(rect.height) < 5:
                continue
            rects.append(rect)
    return rects


def extract_layout_visual_assets(
    doc: object,
    source_pdf: Path,
    output_dir: Path,
    page_index: int,
    raster_dpi: int = 180,
    upload_cloudinary: bool = False,
    min_area: float = DEFAULT_LAYOUT_MIN_AREA,
    merge_gap: float = DEFAULT_LAYOUT_MERGE_GAP,
    padding: float = DEFAULT_LAYOUT_PADDING,
    max_page_ratio: float = DEFAULT_LAYOUT_MAX_PAGE_RATIO,
) -> list[AssetRecord]:
    fitz = _fitz()
    page = doc[page_index]
    page_number = page_index + 1
    pdf_slug = slug(source_pdf.stem)
    assets_dir = ensure_dir(output_dir / "assets" / pdf_slug)
    drawing_rects = _drawing_rects(page, fitz, min_area, max_page_ratio)
    clusters = [
        rect
        for rect in _cluster_rects(fitz, drawing_rects, page.rect, merge_gap)
        if _is_visual_candidate(rect, page.rect, min_area, max_page_ratio)
    ]
    records: list[AssetRecord] = []

    for idx, rect in enumerate(clusters, start=1):
        clip = _clip_rect(fitz, page.rect, _expand_rect(fitz, rect, padding))
        pix = page.get_pixmap(dpi=raster_dpi, clip=clip, alpha=False)
        if int(pix.width) < 16 or int(pix.height) < 16:
            pix = None
            continue
        out = unique_path(assets_dir / f"p{page_number:03d}_layout{idx:02d}.png")
        pix.save(str(out))
        width = int(pix.width)
        height = int(pix.height)
        pix = None
        sha1 = file_sha1(out)
        records.append(
            AssetRecord(
                asset_id=f"{pdf_slug}:p{page_number}:layout{idx}",
                source_pdf=str(source_pdf),
                page=page_number,
                kind="layout_visual",
                local_path=str(out),
                url="",
                sha1=sha1,
                public_id="",
                width=width,
                height=height,
                bbox=_bbox(clip),
                page_width=round(float(page.rect.width), 2),
                page_height=round(float(page.rect.height), 2),
                detector="page.get_drawings",
                role_hint="diagram_or_non_text_layout",
                notes="",
            )
        )

    return records


def extract_formula_text_assets(
    doc: object,
    source_pdf: Path,
    output_dir: Path,
    page_index: int,
    raster_dpi: int = 180,
    upload_cloudinary: bool = False,
    merge_gap: float = DEFAULT_LAYOUT_MERGE_GAP,
    padding: float = DEFAULT_LAYOUT_PADDING,
    max_page_ratio: float = DEFAULT_LAYOUT_MAX_PAGE_RATIO,
) -> list[AssetRecord]:
    fitz = _fitz()
    page = doc[page_index]
    page_number = page_index + 1
    pdf_slug = slug(source_pdf.stem)
    assets_dir = ensure_dir(output_dir / "assets" / pdf_slug)
    formula_rects = _formula_rects(page, fitz, max_page_ratio)
    clusters = _cluster_rects(fitz, formula_rects, page.rect, max(4.0, merge_gap / 2))
    records: list[AssetRecord] = []

    for idx, rect in enumerate(clusters, start=1):
        formula_x_padding = min(12.0, max(4.0, padding * 2))
        formula_y_padding = min(1.5, max(0.75, padding / 6))
        clip = _clip_rect(fitz, page.rect, _expand_rect_xy(fitz, rect, formula_x_padding, formula_y_padding))
        pix = page.get_pixmap(dpi=raster_dpi, clip=clip, alpha=False)
        if int(pix.width) < 16 or int(pix.height) < 10:
            pix = None
            continue
        out = unique_path(assets_dir / f"p{page_number:03d}_formula{idx:02d}.png")
        pix.save(str(out))
        width = int(pix.width)
        height = int(pix.height)
        pix = None
        sha1 = file_sha1(out)
        records.append(
            AssetRecord(
                asset_id=f"{pdf_slug}:p{page_number}:formula{idx}",
                source_pdf=str(source_pdf),
                page=page_number,
                kind="formula_text",
                local_path=str(out),
                url="",
                sha1=sha1,
                public_id="",
                width=width,
                height=height,
                bbox=_bbox(clip),
                page_width=round(float(page.rect.width), 2),
                page_height=round(float(page.rect.height), 2),
                detector="page.get_text(dict)",
                role_hint="formula_or_special_notation",
                notes="",
            )
        )

    return records


def extract_page_assets(
    doc: object,
    source_pdf: Path,
    output_dir: Path,
    page_index: int,
    rasterize_page: bool = False,
    raster_dpi: int = 180,
    upload_cloudinary: bool = False,
    upload_page_raster: bool | None = None,
    extract_layout_assets: bool = False,
    layout_min_area: float = DEFAULT_LAYOUT_MIN_AREA,
    layout_merge_gap: float = DEFAULT_LAYOUT_MERGE_GAP,
    layout_padding: float = DEFAULT_LAYOUT_PADDING,
) -> list[AssetRecord]:
    fitz = _fitz()
    page = doc[page_index]
    page_number = page_index + 1
    pdf_slug = slug(source_pdf.stem)
    assets_dir = ensure_dir(output_dir / "assets" / pdf_slug)
    records: list[AssetRecord] = []

    for idx, image in enumerate(page.get_images(full=True), start=1):
        xref = image[0]
        try:
            extracted = doc.extract_image(xref)
        except Exception:
            continue
        data = extracted.get("image", b"")
        if len(data) < 1024:
            continue
        rects = page.get_image_rects(xref)
        bbox = _bbox(rects[0]) if rects else []
        ext = extracted.get("ext", "png")
        out = unique_path(assets_dir / f"p{page_number:03d}_img{idx:02d}.{ext}")
        out.write_bytes(data)
        sha1 = file_sha1(out)
        records.append(
            AssetRecord(
                asset_id=f"{pdf_slug}:p{page_number}:img{idx}",
                source_pdf=str(source_pdf),
                page=page_number,
                kind="native_image",
                local_path=str(out),
                url="",
                sha1=sha1,
                public_id="",
                width=int(extracted.get("width") or 0),
                height=int(extracted.get("height") or 0),
                bbox=bbox,
                page_width=round(float(page.rect.width), 2),
                page_height=round(float(page.rect.height), 2),
                detector="page.get_images",
                role_hint="native_image",
                notes="",
            )
        )

    if extract_layout_assets:
        records.extend(
            extract_layout_visual_assets(
                doc=doc,
                source_pdf=source_pdf,
                output_dir=output_dir,
                page_index=page_index,
                raster_dpi=raster_dpi,
                upload_cloudinary=upload_cloudinary,
                min_area=layout_min_area,
                merge_gap=layout_merge_gap,
                padding=layout_padding,
            )
        )
        records.extend(
            extract_formula_text_assets(
                doc=doc,
                source_pdf=source_pdf,
                output_dir=output_dir,
                page_index=page_index,
                raster_dpi=raster_dpi,
                upload_cloudinary=upload_cloudinary,
                merge_gap=layout_merge_gap,
                padding=layout_padding,
            )
        )

    if rasterize_page:
        pix = page.get_pixmap(dpi=raster_dpi, alpha=False)
        out = unique_path(assets_dir / f"p{page_number:03d}_page.png")
        pix.save(str(out))
        width = int(pix.width)
        height = int(pix.height)
        pix = None
        sha1 = file_sha1(out)
        records.append(
            AssetRecord(
                asset_id=f"{pdf_slug}:p{page_number}:page",
                source_pdf=str(source_pdf),
                page=page_number,
                kind="page_raster",
                local_path=str(out),
                url="",
                sha1=sha1,
                public_id="",
                width=width,
                height=height,
                bbox=_bbox(page.rect),
                page_width=round(float(page.rect.width), 2),
                page_height=round(float(page.rect.height), 2),
                detector="page.get_pixmap",
                role_hint="full_page_raster",
                notes="",
            )
        )

    return records
