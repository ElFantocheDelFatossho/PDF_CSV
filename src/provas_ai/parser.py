from __future__ import annotations

from dataclasses import dataclass
import re
from pathlib import Path

from .codes import standard_question_code
from .models import AssetRecord, QuestionRecord
from .taxonomy import TaxonomyCatalog, infer_application_from_path, infer_banca_from_path
from .utils import normalize_spaces, text_sha1


QUESTION_RE = re.compile(
    r"(?im)(?:^|\n)?\s*(?:quest(?:a|\u00e3|\u00c3\u00a3)o|questao|question|pregunta)\s*"
    r"(?:n[\u00ba\u00c2\u00baºo]\s*)?(\d{1,3})\b(?:\s*[\).:\-–]\s*)?"
)
PAGE_MARK_RE = re.compile(r"(?m)^@@PAGE:(\d+)@@$")

ALT_RE = re.compile(
    r"(?im)(?:^|\n)\s*(?:\(?([A-Ea-e])\)?[\)\.\-:]|([A-Ea-e])\s{2,})(?:\s+|\n)"
)
# Override the base patterns for booklets that use "37)" instead of
# "Questao 37" and alternatives such as "A => texto".
QUESTION_RE = re.compile(
    r"(?im)(?:^|\n)\s*(?:"
    r"(?:quest(?:a|\u00e3|\u00c3\u00a3)o|questao|question|pregunta)\s*(?:n[\u00ba\u00c2\u00bao]\s*)?"
    r"|[A-Z]\.\s*"
    r"|[\{\[]\s*"
    r"|(?=\d{1,3}\s*\))"
    r")"
    r"(\d{1,3})\b(?:\s*[\}\]])?(?:\s*[\).:\-\u2013]\s*|(?=\s*$))"
)
ALT_RE = re.compile(
    r"(?im)(?:^|\n)\s*(?:"
    r"\(?([A-Ea-e])\)?[\)\.\-:]"
    r"|([A-Ea-e])(?:\s{2,}|\s*(?:\uf0de|\u21d2|\u21d4|\u2192|=>)\s*)"
    r")(?:\s+|\n)"
)
INLINE_ALT_LABEL_RE = re.compile(r"(?<![A-Za-z0-9])([A-E])(?:[\)\.\-:]|\s+)(?=\S)")
INSTRUCTION_PREAMBLE_RE = re.compile(
    r"(?i)\b("
    r"caderno\s+de\s+quest(?:oes|[oõ]es)|folha\s+de\s+rascunho|cart[aã]o\s+resposta|"
    r"instru[cç][oõ]es|aten[cç][aã]o|prova\s+de\s+ci[eê]ncias|prova\s+de\s+matem[aá]tica"
    r")\b"
)
SHARED_CONTEXT_RE = re.compile(
    r"(?is)(?:"
    r"\btexto\s+para\s+as\s+quest.{1,8}?\s+(?:de\s+)?0*(\d{1,3})\s+(?:a|e|-)\s+0*(\d{1,3})\b.*"
    r"|"
    r"\bpara\s+responder\s+.{0,24}?quest.{1,8}?\s+de\s+0*(\d{1,3})\s+a\s+0*(\d{1,3})\b.*"
    r"|"
    r"\bread\s+the\s+(?:text|passage|excerpt)\s+to\s+answer\s+the\s+questions?\s+(?:from\s+)?0*(\d{1,3})\s+(?:to|through|-|and)\s+0*(\d{1,3})\b.*"
    r"|"
    r"\b(?:lea|lee)\s+el\s+(?:texto|fragmento)\s+para\s+responder\s+(?:a\s+)?las\s+preguntas?\s+(?:de|desde)\s+0*(\d{1,3})\s+(?:a|hasta|-)\s+0*(\d{1,3})\b.*"
    r")"
)
VISUAL_FORMAT_HINT_RE = re.compile(r"(?i)\b(sublinhad[ao]s?|destacad[ao]s?|negrito|it[aá]lico)\b")
PUBLIC_URL_RE = re.compile(r"(?i)^https?://")
VISUAL_REFERENCE_RE = re.compile(
    r"(?i)\b("
    r"figura|gr[aá]fico|mapa|tabelas?|diagrama|tirinha|charge|cartum|fotografia|"
    r"ilustra[cç][aã]o|esquema|regi[aã]o\s+hachurada|como\s+mostra\s+a\s+figura|"
    r"imagem\s+(?:abaixo|a\s+seguir|anexa)|"
    r"figures?|graphs?|charts?|maps?|tables?|diagrams?|cartoons?|pictures?|images?|"
    r"imagenes?|imagens?|graficos?|graficas?|tablas?|vinetas?|vi[nñ]etas?|"
    r"caricaturas?|fotografias?|esquemas?|ilustraciones?"
    r")\b"
)
EXPLICIT_QUESTION_RE = re.compile(
    r"(?im)(?:^|\n)\s*(?:"
    r"(?:quest(?:a|\u00e3|\u00c3\u00a3)o|questao|question|pregunta)\s*(?:n[\u00ba\u00c2\u00bao]\s*)?"
    r"|[A-Z]\.\s*"
    r"|[\{\[]\s*"
    r"|(?=\d{1,3}\s*\))"
    r")"
    r"(\d{1,3})\b(?:\s*[\}\]])?(?:\s*[\).:\-\u2013]\s*|(?=\s*$))"
)

COMMAND_HINT_RE = re.compile(
    r"(?i)\b("
    r"assinale|considere|considerando|com base|a partir|de acordo|infere-se|conclui-se|"
    r"considerando-se|comparando-se|reestruturando-se|reestruturando|tendo em vista|"
    r"ha, no texto|há, no texto|no texto|uma das caracteristicas|uma das características|o prefixo|as aspas|"
    r"as imagens representam|a imagem representa|a figura representa|o grafico representa|o gráfico representa|"
    r"e correto|é correto|qual|quais|pode-se|o objetivo|a finalidade|"
    r"a alternativa|sao apresentadas|são apresentadas|"
    r"according to|based on|read the|the text|the passage|the excerpt|"
    r"which|what|why|in the text|in the passage|in the excerpt|"
    r"segun|seg[uú]n|de acuerdo con|a partir de|en el texto|en el fragmento|"
    r"la frase|senala|se[nñ]ala|cual|cu[aá]l|que|qu[eé]"
    r")\b"
)
PDF_TRAILER_START_RE = re.compile(
    r"(?is)(?:^|\s)(?:\d{1,3}\s+)?(?:"
    r"FE[A-Z0-9]{3,}\s*\|"
    r"|Confidencial\s+at[eé]\s+o\s+momento\s+da\s+aplica[cç][aã]o"
    r"|FUNDA[CÇ][AÃ]O\s+vunesp"
    r")"
)
NEXT_QUESTION_LEAK_RE = re.compile(
    r"(?is)\s+(?:"
    r"\((?:https?://|www\.)[^)]{0,240}?(?:adaptad[oa]\.)?\)"
    r"|(?:https?://|www\.)\S{4,240}"
    r")\s*(?=(?:considere|considerando|a partir|de acordo|com base|analise|observe|em determinad[ao]|na figura|o texto)\b)"
)
NEXT_QUESTION_COMMAND_LEAK_RE = re.compile(
    r"(?is)(?<=\.)\s+(?=(?:considere|considerando|a partir|de acordo|com base|analise|observe|em determinad[ao]|na figura|o texto)\b)"
)


def _public_url(value: str) -> bool:
    return bool(PUBLIC_URL_RE.match((value or "").strip()))


def _asset_ref(asset: AssetRecord) -> str:
    return (asset.url or asset.local_path or "").strip()


def _normalize_number(value: str) -> str:
    value = str(value or "").strip()
    if value.isdigit():
        return str(int(value))
    return value


def _strip_pdf_trailer(value: str) -> str:
    match = PDF_TRAILER_START_RE.search(value or "")
    if match:
        return value[: match.start()].strip()
    return (value or "").strip()


def _strip_next_question_leak(value: str) -> str:
    text = (value or "").strip()
    for pattern in [NEXT_QUESTION_LEAK_RE, NEXT_QUESTION_COMMAND_LEAK_RE]:
        match = pattern.search(text)
        if not match:
            continue
        prefix = text[: match.start()].strip()
        if 0 < len(prefix) <= 140:
            return re.sub(r"\.{2,}$", ".", prefix).strip()
    return text


def _rect_area(rect: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = rect
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def _union_rects(rects: list[tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
    return (
        min(rect[0] for rect in rects),
        min(rect[1] for rect in rects),
        max(rect[2] for rect in rects),
        max(rect[3] for rect in rects),
    )


def _overlap_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    return _rect_area((x0, y0, x1, y1))


def _center_inside(
    inner: tuple[float, float, float, float],
    outer: tuple[float, float, float, float],
    margin: float = 6.0,
) -> bool:
    cx = (inner[0] + inner[2]) / 2
    cy = (inner[1] + inner[3]) / 2
    return outer[0] - margin <= cx <= outer[2] + margin and outer[1] - margin <= cy <= outer[3] + margin


def _fitz():
    try:
        import fitz  # type: ignore
    except ImportError as exc:
        raise RuntimeError("PyMuPDF nao esta instalado. Rode: python -m pip install -e .") from exc
    return fitz


class PdfUnprocessableError(RuntimeError):
    """PDF invalido, vazio, corrompido ou protegido por senha."""


@dataclass
class LayoutTextBlock:
    page: int
    column: int
    bbox: tuple[float, float, float, float]
    text: str
    page_width: float
    page_height: float


@dataclass
class QuestionChunk:
    page: int
    number: str
    text: str
    bbox: list[float]
    page_width: float = 0.0
    page_height: float = 0.0
    layout_column: int = -1


@dataclass
class PdfPageScan:
    marked_text: str
    layout_blocks: list[LayoutTextBlock]
    question_regions_by_page: dict[int, dict[str, tuple[float, float, float, float]]]
    processed_page_numbers: list[int]


def open_pdf_document(pdf_path: Path) -> object:
    fitz = _fitz()
    try:
        doc = fitz.open(pdf_path)
    except Exception as exc:
        raise PdfUnprocessableError(
            f"Nao foi possivel abrir o PDF '{pdf_path.name}': arquivo corrompido, invalido ou nao suportado."
        ) from exc

    try:
        if bool(getattr(doc, "is_encrypted", False)) and not doc.authenticate(""):
            raise PdfUnprocessableError(
                f"O PDF '{pdf_path.name}' esta protegido por senha. Remova a senha antes de enviar."
            )
        if len(doc) <= 0:
            raise PdfUnprocessableError(f"O PDF '{pdf_path.name}' nao contem paginas.")
    except Exception:
        doc.close()
        raise
    return doc


def _clean_pdf_text(value: str) -> str:
    return str(value or "").replace("\u00ac", " ")


def _page_text_blocks(page: object) -> tuple[list[tuple[float, float, float, float, str]], float, float]:
    blocks: list[tuple[float, float, float, float, str]] = []
    page_width = float(page.rect.width)
    page_height = float(page.rect.height)
    for block in page.get_text("blocks"):
        text = _clean_pdf_text(str(block[4])).strip()
        if not text:
            continue
        blocks.append((float(block[0]), float(block[1]), float(block[2]), float(block[3]), text))
    return blocks, page_width, page_height


def _sort_text_blocks(
    blocks: list[tuple[float, float, float, float, str]],
    page_width: float,
) -> list[tuple[float, float, float, float, str]]:
    if not blocks:
        return []
    mid = page_width / 2
    left_blocks = [block for block in blocks if ((block[0] + block[2]) / 2) < mid]
    right_blocks = [block for block in blocks if ((block[0] + block[2]) / 2) >= mid]

    # Vestibulares brasileiros frequentemente usam duas colunas. A leitura por
    # y global intercala colunas; ordenar coluna-esquerda inteira e depois
    # coluna-direita preserva melhor o fluxo do caderno.
    has_two_columns = len(left_blocks) >= 3 and len(right_blocks) >= 3

    def block_key(block: tuple[float, float, float, float, str]) -> tuple[int, float, float]:
        x0, y0, x1 = block[0], block[1], block[2]
        col = 0 if ((x0 + x1) / 2) < mid else 1
        return (col if has_two_columns else 0, y0, x0)

    return sorted(blocks, key=block_key)


def extract_page_text(page: object) -> str:
    raw_blocks, page_width, _page_height = _page_text_blocks(page)
    fallback_text = normalize_spaces(_clean_pdf_text(page.get_text("text", sort=True)))
    return extract_page_text_from_blocks(raw_blocks, page_width, fallback_text=fallback_text)


def extract_page_text_from_blocks(
    blocks: list[tuple[float, float, float, float, str]],
    page_width: float,
    fallback_text: str = "",
) -> str:
    if not blocks:
        return fallback_text
    text = "\n".join(block[4] for block in _sort_text_blocks(blocks, page_width))
    return normalize_spaces(text)


def _is_footer_block(rect: tuple[float, float, float, float], text: str, page_height: float) -> bool:
    x0, y0, x1, _ = rect
    normalized = normalize_spaces(text).lower()
    if y0 >= page_height - 35 and re.fullmatch(r"\d{1,3}", normalized):
        return True
    if y0 >= page_height - 45 and any(marker in normalized for marker in ["prova", "confidencial", "feae"]):
        return True
    return y0 >= page_height - 25 and (x1 - x0) > 250


def _cluster_column_boundary(
    blocks: list[tuple[float, float, float, float, str]],
    page_width: float,
) -> float | None:
    candidate_blocks = sorted(
        [block for block in blocks if (block[2] - block[0]) >= 55 or EXPLICIT_QUESTION_RE.search(block[4]) or SHARED_CONTEXT_RE.search(block[4])],
        key=lambda block: block[0],
    )
    candidates = [block[0] for block in candidate_blocks]
    if len(candidates) < 4:
        return None
    gaps = [(candidates[index + 1] - candidates[index], index) for index in range(len(candidates) - 1)]
    if not gaps:
        return None
    gap, index = max(gaps, key=lambda item: item[0])
    left_count = index + 1
    right_count = len(candidates) - left_count
    if gap < page_width * 0.22 or left_count < 2 or right_count < 2:
        return None
    left_edge = max(
        block[2]
        for block in candidate_blocks[:left_count]
    )
    right_edge = min(
        block[0]
        for block in candidate_blocks[left_count:]
    )
    if right_edge <= left_edge:
        return (candidates[index] + candidates[index + 1]) / 2
    return (left_edge + right_edge) / 2


def _layout_text_blocks_from_raw_blocks(
    raw_blocks: list[tuple[float, float, float, float, str]],
    page_number: int,
    page_width: float,
    page_height: float,
) -> list[LayoutTextBlock]:
    filtered_blocks = [
        block for block in raw_blocks if not _is_footer_block((block[0], block[1], block[2], block[3]), block[4], page_height)
    ]
    if not filtered_blocks:
        return []

    boundary = _cluster_column_boundary(filtered_blocks, page_width)
    blocks: list[LayoutTextBlock] = []
    for x0, y0, x1, y1, text in filtered_blocks:
        center = (x0 + x1) / 2
        column = 0 if boundary is None or center < boundary else 1
        blocks.append(
            LayoutTextBlock(
                page=page_number,
                column=column,
                bbox=(x0, y0, x1, y1),
                text=text,
                page_width=page_width,
                page_height=page_height,
            )
        )
    return sorted(blocks, key=lambda block: (block.column, block.bbox[1], block.bbox[0]))


def _layout_text_blocks_for_page(page: object, page_number: int) -> list[LayoutTextBlock]:
    raw_blocks, page_width, page_height = _page_text_blocks(page)
    return _layout_text_blocks_from_raw_blocks(raw_blocks, page_number, page_width, page_height)


def _block_union(blocks: list[LayoutTextBlock], page: int | None = None) -> list[float]:
    rects = [block.bbox for block in blocks if page is None or block.page == page]
    if not rects:
        return []
    return [round(value, 2) for value in _union_rects(rects)]


def _context_tail(text: str) -> str:
    match = SHARED_CONTEXT_RE.search(text or "")
    return text[match.start() :].strip() if match else text.strip()


def _layout_question_chunks(blocks: list[LayoutTextBlock]) -> list[QuestionChunk]:
    chunks: list[QuestionChunk] = []
    current_number = ""
    current_page = 0
    current_column = -1
    current_page_width = 0.0
    current_page_height = 0.0
    current_parts: list[str] = []
    current_blocks: list[LayoutTextBlock] = []
    pending_context_parts: list[str] = []
    pending_context_blocks: list[LayoutTextBlock] = []

    def flush() -> None:
        nonlocal current_number, current_page, current_column, current_page_width, current_page_height
        nonlocal current_parts, current_blocks
        if current_number and current_parts:
            chunks.append(
                QuestionChunk(
                    page=current_page,
                    number=current_number,
                    text="\n".join(part for part in current_parts if part.strip()).strip(),
                    bbox=_block_union(current_blocks, current_page),
                    page_width=current_page_width,
                    page_height=current_page_height,
                    layout_column=current_column,
                )
            )
        current_number = ""
        current_page = 0
        current_column = -1
        current_page_width = 0.0
        current_page_height = 0.0
        current_parts = []
        current_blocks = []

    for block in blocks:
        explicit_match = EXPLICIT_QUESTION_RE.search(block.text)
        if explicit_match:
            flush()
            current_number = explicit_match.group(1)
            current_page = block.page
            current_column = block.column
            current_page_width = block.page_width
            current_page_height = block.page_height
            current_parts = [*pending_context_parts, block.text]
            current_blocks = [*pending_context_blocks, block]
            pending_context_parts = []
            pending_context_blocks = []
            continue

        if current_number:
            current_parts.append(block.text)
            current_blocks.append(block)
            continue

        if pending_context_parts:
            pending_context_parts.append(block.text)
            pending_context_blocks.append(block)
            continue

        if SHARED_CONTEXT_RE.search(block.text):
            pending_context_parts = [_context_tail(block.text)]
            pending_context_blocks = [block]

    flush()
    return chunks


def _question_regions_from_layout_blocks(
    blocks: list[LayoutTextBlock],
) -> dict[str, tuple[float, float, float, float]]:
    regions: dict[str, tuple[float, float, float, float]] = {}
    chunks = _layout_question_chunks(blocks)
    for chunk in chunks:
        if len(chunk.bbox) == 4:
            regions[_normalize_number(chunk.number)] = tuple(chunk.bbox)  # type: ignore[assignment]
    return regions


def _question_regions_for_page(page: object, page_number: int) -> dict[str, tuple[float, float, float, float]]:
    return _question_regions_from_layout_blocks(_layout_text_blocks_for_page(page, page_number))


def scan_pdf_pages(
    doc: object,
    *,
    start_page: int = 1,
    limit_pages: int | None = None,
) -> PdfPageScan:
    max_page = len(doc)
    first_index = max(start_page - 1, 0)
    last_index = min(max_page, first_index + limit_pages) if limit_pages else max_page
    marked_parts: list[str] = []
    layout_blocks: list[LayoutTextBlock] = []
    question_regions_by_page: dict[int, dict[str, tuple[float, float, float, float]]] = {}
    processed_page_numbers: list[int] = []

    for page_index in range(first_index, last_index):
        page_number = page_index + 1
        page = doc[page_index]
        raw_blocks, page_width, page_height = _page_text_blocks(page)
        fallback_text = normalize_spaces(_clean_pdf_text(page.get_text("text", sort=True)))
        marked_parts.append(
            f"@@PAGE:{page_number}@@\n{extract_page_text_from_blocks(raw_blocks, page_width, fallback_text=fallback_text)}"
        )
        page_layout_blocks = _layout_text_blocks_from_raw_blocks(raw_blocks, page_number, page_width, page_height)
        layout_blocks.extend(page_layout_blocks)
        question_regions_by_page[page_number] = _question_regions_from_layout_blocks(page_layout_blocks)
        processed_page_numbers.append(page_number)

    return PdfPageScan(
        marked_text="\n\n".join(marked_parts),
        layout_blocks=layout_blocks,
        question_regions_by_page=question_regions_by_page,
        processed_page_numbers=processed_page_numbers,
    )

def build_question_asset_map(
    pdf_path: Path,
    assets: list[AssetRecord],
    question_regions_by_page: dict[int, dict[str, tuple[float, float, float, float]]] | None = None,
) -> dict[int, dict[str, list[str]]]:
    """Mapeia assets locais ou publicos para a questao cujo bloco fisico contem o recorte."""
    page_assets: dict[int, list[AssetRecord]] = {}
    for asset in assets:
        if asset.kind == "page_raster" or not _asset_ref(asset) or len(asset.bbox) != 4:
            continue
        page_assets.setdefault(asset.page, []).append(asset)

    if not page_assets:
        return {}

    question_assets: dict[int, dict[str, list[str]]] = {}
    if question_regions_by_page is not None:
        for page_number, page_asset_records in page_assets.items():
            regions = question_regions_by_page.get(page_number) or {}
            if not regions:
                continue
            _assign_assets_to_regions(question_assets, page_number, page_asset_records, regions)
        return question_assets

    with open_pdf_document(pdf_path) as doc:
        for page_number, page_asset_records in page_assets.items():
            if page_number < 1 or page_number > len(doc):
                continue
            regions = _question_regions_for_page(doc[page_number - 1], page_number)
            if not regions:
                continue
            _assign_assets_to_regions(question_assets, page_number, page_asset_records, regions)
    return question_assets


def _assign_assets_to_regions(
    question_assets: dict[int, dict[str, list[str]]],
    page_number: int,
    page_asset_records: list[AssetRecord],
    regions: dict[str, tuple[float, float, float, float]],
) -> None:
    for asset in page_asset_records:
        asset_rect = tuple(float(value) for value in asset.bbox[:4])
        asset_area = _rect_area(asset_rect)
        if not asset_area:
            continue
        best_number = ""
        best_score = 0.0
        for number, region in regions.items():
            overlap = _overlap_area(asset_rect, region)
            center_bonus = 1.0 if _center_inside(asset_rect, region) else 0.0
            score = (overlap / asset_area) + center_bonus
            if score > best_score:
                best_number = number
                best_score = score
        if not best_number or best_score < 0.18:
            continue
        question_assets.setdefault(page_number, {}).setdefault(best_number, []).append(_asset_ref(asset))


def _question_asset_urls(
    question_assets: dict[int, dict[str, list[str]]] | None,
    page_number: int,
    number: str,
) -> list[str]:
    if not question_assets:
        return []
    page_map = question_assets.get(page_number) or {}
    refs = page_map.get(_normalize_number(number), [])
    return [ref for ref in refs if ref]


def _page_asset_urls(page_assets: dict[int, list[str]], page_number: int, question_text: str) -> list[str]:
    urls = [url for url in page_assets.get(page_number, []) if url]
    if len(urls) == 1 and VISUAL_REFERENCE_RE.search(question_text):
        return urls
    return []


def split_question_chunks(text: str) -> list[tuple[str, str]]:
    matches = list(QUESTION_RE.finditer(text))
    if not matches:
        return []
    chunks: list[tuple[str, str]] = []
    for idx, match in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        chunks.append((match.group(1), text[match.start() : end].strip()))
    return chunks


def split_question_chunks_with_pages(text: str) -> list[tuple[int, str, str]]:
    matches = list(QUESTION_RE.finditer(text))
    if not matches:
        return []
    chunks: list[tuple[int, str, str]] = []
    for idx, match in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        page = 1
        for page_match in PAGE_MARK_RE.finditer(text[: match.start()]):
            page = int(page_match.group(1))
        previous_boundary = matches[idx - 1].end() if idx > 0 else 0
        preamble = PAGE_MARK_RE.sub("", text[previous_boundary : match.start()]).strip()
        current = PAGE_MARK_RE.sub("", text[match.start() : end]).strip()
        should_attach_preamble = False
        if preamble:
            shared_match = SHARED_CONTEXT_RE.search(preamble)
            if shared_match:
                preamble = preamble[shared_match.start() :].strip()
                should_attach_preamble = True
        if should_attach_preamble:
            chunk = f"{preamble}\n{current}".strip()
        else:
            chunk = current
        chunks.append((page, match.group(1), chunk))
    return chunks


def _normalize_alternative_value(value: str) -> str:
    value = _strip_next_question_leak(_strip_pdf_trailer(value))
    return re.sub(r"\s+", " ", value).strip()


def _parse_inline_alternatives(chunk: str) -> tuple[str, dict[str, str]]:
    candidates = [
        {"letter": match.group(1).upper(), "start": match.start(), "end": match.end()}
        for match in INLINE_ALT_LABEL_RE.finditer(chunk)
    ]
    best: tuple[int, list[dict[str, object]]] | None = None

    for index, candidate in enumerate(candidates):
        if candidate["letter"] != "A":
            continue
        sequence = [candidate]
        next_index = index + 1
        for expected in ["B", "C", "D", "E"]:
            found = None
            while next_index < len(candidates):
                item = candidates[next_index]
                next_index += 1
                if item["letter"] == expected:
                    found = item
                    break
            if found is None:
                if expected == "E":
                    break
                sequence = []
                break
            sequence.append(found)
        if len(sequence) < 4:
            continue

        tail_length = len(chunk) - int(sequence[0]["start"])
        if tail_length > 5000:
            continue
        score = len(sequence) * 10000 - tail_length
        if best is None or score > best[0]:
            best = (score, sequence)

    if not best:
        return chunk.strip(), {}

    sequence = best[1]
    alternatives: dict[str, str] = {}
    for index, item in enumerate(sequence):
        letter = str(item["letter"])
        start = int(item["end"])
        end = int(sequence[index + 1]["start"]) if index + 1 < len(sequence) else len(chunk)
        value = _normalize_alternative_value(chunk[start:end])
        if value:
            alternatives[letter] = value

    if not {"A", "B", "C", "D"}.issubset(alternatives):
        return chunk.strip(), {}
    stem = chunk[: int(sequence[0]["start"])].strip()
    return stem, alternatives


def parse_alternatives(chunk: str) -> tuple[str, dict[str, str]]:
    matches = list(ALT_RE.finditer(chunk))
    if not matches:
        return _parse_inline_alternatives(chunk)

    alternatives: dict[str, str] = {}
    stem = chunk[: matches[0].start()].strip()
    for idx, match in enumerate(matches):
        letter = (match.group(1) or match.group(2) or "").upper()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(chunk)
        value = _normalize_alternative_value(chunk[match.end() : end])
        if letter and value and letter not in alternatives:
            alternatives[letter] = value
    if not {"A", "B", "C", "D"}.issubset(alternatives):
        inline_stem, inline_alternatives = _parse_inline_alternatives(chunk)
        if {"A", "B", "C", "D"}.issubset(inline_alternatives):
            return inline_stem, inline_alternatives
    return stem, alternatives


def _shared_context_range(value: str) -> tuple[int, int] | None:
    match = SHARED_CONTEXT_RE.search(value or "")
    if not match:
        return None
    groups = [group for group in match.groups() if group]
    if len(groups) < 2:
        return None
    return int(groups[-2]), int(groups[-1])


def extract_shared_context(alternatives: dict[str, str]) -> tuple[int, int, str] | None:
    for letter in sorted(alternatives):
        value = alternatives[letter]
        match = SHARED_CONTEXT_RE.search(value)
        if not match:
            continue
        before = value[: match.start()].strip()
        context = normalize_spaces(value[match.start() :])
        alternatives[letter] = before
        range_value = _shared_context_range(value)
        if not range_value:
            continue
        start, end = range_value
        return start, end, context
    return None


def context_for_question(number: str, active_contexts: list[tuple[int, int, str]]) -> str:
    if not number.isdigit():
        return ""
    item_number = int(number)
    for start, end, context in reversed(active_contexts):
        if start <= item_number <= end:
            return context
    return ""


def shared_assets_for_question(
    number: str,
    active_context_assets: list[tuple[int, int, list[str]]],
    question_text: str,
) -> list[str]:
    if not number.isdigit() or not VISUAL_REFERENCE_RE.search(question_text):
        return []
    item_number = int(number)
    urls: list[str] = []
    for start, end, asset_urls in active_context_assets:
        if start <= item_number <= end:
            urls.extend(asset_urls)
    return urls


def merge_context(context: str, complement: str) -> str:
    parts = [part.strip() for part in [context, complement] if part and part.strip()]
    return "\n\n".join(parts)


def clean_question_stem(stem: str, numero: str) -> str:
    stem = QUESTION_RE.sub("", stem, count=1)
    stem = re.sub(r"(?im)^\s*(?:quest(?:a|ã)o|questao)\s*", "", stem)
    stem = re.sub(rf"(?m)^\s*{re.escape(numero)}\s*[\.\)-]?\s*", "", stem)
    return normalize_spaces(stem)


def split_complement_and_prompt(stem: str) -> tuple[str, str]:
    lines = [line.strip() for line in stem.splitlines() if line.strip()]
    if len(lines) < 2:
        return "", stem

    best_index = -1
    best_match_start = -1
    for idx, line in enumerate(lines):
        if idx == 0:
            continue
        match = COMMAND_HINT_RE.search(line)
        if match:
            best_index = idx
            best_match_start = match.start()
    if best_index > 0:
        prompt_start = best_index
        while prompt_start > 0:
            previous = lines[prompt_start - 1]
            current = lines[prompt_start]
            if previous.endswith("-") or (current[:1].islower() and not current.startswith("(")):
                prompt_start -= 1
                continue
            break
        prefix = ""
        suffix = ""
        if prompt_start == best_index and best_match_start > 24:
            current = lines[best_index]
            prefix = current[:best_match_start].strip()
            suffix = current[best_match_start:].strip()
        complement_lines = lines[:prompt_start]
        prompt_lines = lines[prompt_start:]
        if prefix and suffix:
            complement_lines = [*complement_lines, prefix]
            prompt_lines = [suffix, *lines[best_index + 1 :]]
        complement = "\n".join(complement_lines).strip()
        prompt = "\n".join(prompt_lines).strip()
        return complement, prompt
    return "", stem


def validation_status(enunciado: str, alternativas: dict[str, str]) -> str:
    required = {"A", "B", "C", "D"}
    if len(enunciado.strip()) >= 20 and required.issubset(alternativas):
        return "auto_valid"
    if enunciado.strip() or alternativas:
        return "needs_review"
    return "invalid"


def _word_count_without_roman(value: str) -> int:
    count = 0
    for word in re.findall(r"[A-Za-zÀ-ÿ]{3,}", value or ""):
        if re.fullmatch(r"[IVXLCDM]+", word.upper()):
            continue
        count += 1
    return count


def _alternatives_look_visual_only(enunciado: str, alternativas: dict[str, str]) -> bool:
    required = {"A", "B", "C", "D"}
    if not required.issubset(alternativas):
        return False
    if not VISUAL_REFERENCE_RE.search(enunciado or ""):
        return False
    values = [str(alternativas.get(letter, "") or "") for letter in sorted(required)]
    if not values or not all(re.search(r"\d", value) for value in values):
        return False
    return all(_word_count_without_roman(value) <= 2 for value in values)


def _alternative_image_urls(
    alternatives: dict[str, str],
    asset_urls: list[str],
    visual_only_alternatives: bool,
) -> dict[str, str]:
    if not visual_only_alternatives or not asset_urls:
        return {}
    letters = [letter for letter in ["A", "B", "C", "D", "E"] if str(alternatives.get(letter, "")).strip()]
    if len(asset_urls) < len(letters):
        return {}
    return {letter: asset_urls[index] for index, letter in enumerate(letters)}


def _records_from_question_chunks(
    source_path: Path,
    chunks: list[QuestionChunk],
    taxonomy_dir: Path | None = None,
    page_assets: dict[int, list[str]] | None = None,
    question_assets: dict[int, dict[str, list[str]]] | None = None,
) -> list[QuestionRecord]:
    catalog = TaxonomyCatalog.load(taxonomy_dir)
    banca = infer_banca_from_path(source_path, catalog)
    aplicacao = infer_application_from_path(source_path)
    page_assets = page_assets or {}
    questions: list[QuestionRecord] = []
    active_contexts: list[tuple[int, int, str]] = []
    active_context_assets: list[tuple[int, int, list[str]]] = []

    for chunk_item in chunks:
        page_number = chunk_item.page
        number = chunk_item.number
        chunk = chunk_item.text
        raw_stem, alternatives = parse_alternatives(chunk)
        shared_context = extract_shared_context(alternatives)
        if shared_context:
            active_contexts.append(shared_context)
        stem = clean_question_stem(raw_stem, number)
        stem_shared_range = _shared_context_range(stem)
        texto_complementar, enunciado = split_complement_and_prompt(stem)
        if stem_shared_range and texto_complementar:
            active_contexts.append((stem_shared_range[0], stem_shared_range[1], texto_complementar))
        inherited_context = context_for_question(number, active_contexts)
        if inherited_context and inherited_context.strip() != texto_complementar.strip():
            texto_complementar = merge_context(inherited_context, texto_complementar)
        hash_origem = text_sha1(f"{source_path}|{page_number}|{number}|{chunk}")
        codigo = standard_question_code(number, banca, aplicacao, source=source_path)
        status = validation_status(enunciado, alternatives)
        visual_only_alternatives = _alternatives_look_visual_only(enunciado, alternatives)
        if visual_only_alternatives and status == "auto_valid":
            status = "needs_review"
        obs: list[str] = []
        if not catalog.has_banca_application(banca, aplicacao):
            obs.append("banca/aplicacao fora da lista administrativa")
        if chunk_item.bbox:
            bbox_text = ",".join(str(value) for value in chunk_item.bbox)
            obs.append(f"layout_bbox_detectado: {bbox_text}")
            if chunk_item.layout_column >= 0:
                obs.append(f"layout_coluna: {chunk_item.layout_column}")
        if visual_only_alternatives:
            obs.append("alternativas_visuais_revisar: alternativas parecem depender de grafico/figura")
        asset_urls = _question_asset_urls(question_assets, page_number, number)
        question_text = "\n".join([texto_complementar, enunciado, " ".join(alternatives.values())])
        if shared_context and asset_urls:
            active_context_assets.append((shared_context[0], shared_context[1], asset_urls))
            asset_urls = []
            obs.append("imagem movida para texto-base compartilhado")
        shared_asset_urls = shared_assets_for_question(number, active_context_assets, question_text)
        from_shared_assets = bool(shared_asset_urls)
        if shared_asset_urls:
            asset_urls = [*asset_urls, *shared_asset_urls]
            obs.append("imagem associada por texto-base compartilhado")
        if asset_urls and not from_shared_assets:
            obs.append("imagem associada por bbox da questao")
        elif not asset_urls:
            asset_urls = _page_asset_urls(page_assets, page_number, question_text)
            if asset_urls:
                obs.append("imagem associada por pagina unica")
            elif page_assets.get(page_number):
                obs.append("imagem da pagina bloqueada: sem correspondencia segura")
        if context_for_question(number, active_contexts):
            obs.append("texto-base compartilhado aplicado")
        if VISUAL_FORMAT_HINT_RE.search(enunciado):
            obs.append("requer conferencia de formatacao visual")
        alternativas_imagem = _alternative_image_urls(alternatives, asset_urls, visual_only_alternatives)
        if alternativas_imagem:
            obs.append(f"alternativas_imagem_detectadas: {','.join(sorted(alternativas_imagem))}")
        questions.append(
            QuestionRecord(
                codigo_questao=codigo,
                banca=banca,
                aplicacao=aplicacao,
                arquivo_origem=str(source_path),
                pagina=page_number,
                numero_original=number,
                texto_complementar=texto_complementar,
                enunciado=enunciado,
                alternativas=alternatives,
                tem_imagem=bool(asset_urls),
                imagem_url=asset_urls,
                alternativas_imagem=alternativas_imagem,
                hash_origem=hash_origem,
                status_validacao=status,
                observacoes="; ".join(obs),
                bbox=chunk_item.bbox,
                page_width=round(float(chunk_item.page_width or 0), 2),
                page_height=round(float(chunk_item.page_height or 0), 2),
                layout_column=chunk_item.layout_column,
            )
        )

    return questions


def _parse_pdf_questions_text_order(
    pdf_path: Path,
    page_scan: PdfPageScan,
    taxonomy_dir: Path | None = None,
    page_assets: dict[int, list[str]] | None = None,
    question_assets: dict[int, dict[str, list[str]]] | None = None,
) -> list[QuestionRecord]:
    return parse_marked_text_questions(
        pdf_path,
        page_scan.marked_text,
        taxonomy_dir=taxonomy_dir,
        page_assets=page_assets,
        question_assets=question_assets,
    )


def _parse_pdf_questions_layout_order(
    pdf_path: Path,
    page_scan: PdfPageScan,
    taxonomy_dir: Path | None = None,
    page_assets: dict[int, list[str]] | None = None,
    question_assets: dict[int, dict[str, list[str]]] | None = None,
) -> list[QuestionRecord]:
    chunks = _layout_question_chunks(page_scan.layout_blocks)
    return _records_from_question_chunks(
        pdf_path,
        chunks,
        taxonomy_dir=taxonomy_dir,
        page_assets=page_assets,
        question_assets=question_assets,
    )


def _use_layout_questions(layout_questions: list[QuestionRecord], fallback_questions: list[QuestionRecord]) -> bool:
    if not layout_questions:
        return False
    if not fallback_questions:
        return True
    layout_validish = sum(1 for question in layout_questions if question.status_validacao != "invalid")
    fallback_validish = sum(1 for question in fallback_questions if question.status_validacao != "invalid")
    layout_invalid_rate = 1 - (layout_validish / max(len(layout_questions), 1))
    fallback_invalid_rate = 1 - (fallback_validish / max(len(fallback_questions), 1))
    if len(layout_questions) >= max(1, int(fallback_validish * 0.75)):
        return True
    return len(fallback_questions) > len(layout_questions) * 1.5 and layout_invalid_rate <= fallback_invalid_rate


def parse_pdf_questions(
    pdf_path: Path,
    limit_pages: int | None = None,
    start_page: int = 1,
    taxonomy_dir: Path | None = None,
    page_assets: dict[int, list[str]] | None = None,
    question_assets: dict[int, dict[str, list[str]]] | None = None,
    page_scan: PdfPageScan | None = None,
) -> list[QuestionRecord]:
    if page_scan is None:
        with open_pdf_document(pdf_path) as doc:
            page_scan = scan_pdf_pages(doc, start_page=start_page, limit_pages=limit_pages)
    fallback_questions = _parse_pdf_questions_text_order(
        pdf_path=pdf_path,
        page_scan=page_scan,
        taxonomy_dir=taxonomy_dir,
        page_assets=page_assets,
        question_assets=question_assets,
    )
    try:
        layout_questions = _parse_pdf_questions_layout_order(
            pdf_path=pdf_path,
            page_scan=page_scan,
            taxonomy_dir=taxonomy_dir,
            page_assets=page_assets,
            question_assets=question_assets,
        )
    except Exception:
        return fallback_questions
    if _use_layout_questions(layout_questions, fallback_questions):
        return layout_questions
    return fallback_questions


def parse_marked_text_questions(
    source_path: Path,
    marked_text: str,
    taxonomy_dir: Path | None = None,
    page_assets: dict[int, list[str]] | None = None,
    question_assets: dict[int, dict[str, list[str]]] | None = None,
) -> list[QuestionRecord]:
    chunks = [
        QuestionChunk(page=page_number, number=number, text=chunk, bbox=[])
        for page_number, number, chunk in split_question_chunks_with_pages(marked_text)
    ]
    return _records_from_question_chunks(
        source_path,
        chunks,
        taxonomy_dir=taxonomy_dir,
        page_assets=page_assets,
        question_assets=question_assets,
    )
