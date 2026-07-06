from __future__ import annotations

import csv
import json
import re
import unicodedata
from pathlib import Path

from .models import AssetRecord, QuestionRecord
from .utils import html_paragraphs, load_json, write_json


DEFAULT_COLUMNS = [
    "codigo_questao",
    "banca",
    "aplicacao",
    "categoria",
    "subcategoria",
    "assunto",
    "competencia",
    "habilidade",
    "dificuldade",
    "enunciado",
    "texto_complementar_html",
    "resolucao_html",
    "imagem_url",
    "alternativa_a",
    "alternativa_b",
    "alternativa_c",
    "alternativa_d",
    "alternativa_e",
    "alternativa_correta",
]


DUPLICATE_CODE_STATUS = "codigo_duplicado"


MATH_TRANSLATION = str.maketrans(
    {
        "\u2264": "<=",
        "\u2265": ">=",
        "\u2260": "!=",
        "\u2248": "~=",
        "\u00b1": "+/-",
        "\u00d7": "x",
        "\u00f7": "/",
        "\u2212": "-",
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u221a": "sqrt",
        "\u2113": "l",
        "\u03c0": "pi",
        "\u2206": "Delta",
        "\u0394": "Delta",
        "\u03b8": "theta",
        "\u03bb": "lambda",
        "\u03bc": "mu",
        "\u03a9": "Ohm",
        "\u2192": "->",
        "\u2190": "<-",
        "\u2194": "<->",
        "\u21d2": "->",
        "\u27f6": "->",
        "\u27f5": "<-",
        "\u27f7": "<->",
        "\u221e": "infinito",
        "\u03b1": "alpha",
        "\u03b2": "beta",
        "\u03b3": "gamma",
        "\u03b4": "delta",
        "\u03b5": "epsilon",
        "\u03b7": "eta",
        "\u03c1": "rho",
        "\u03c3": "sigma",
        "\u03c4": "tau",
        "\u03c6": "phi",
        "\u03c9": "omega",
        "\u0391": "Alpha",
        "\u0392": "Beta",
        "\u0393": "Gamma",
        "\u03a3": "Sigma",
        "\u03a6": "Phi",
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
UNSAFE_MATH_RE = re.compile(r"[\u0370-\u03ff\u2211\u222b\u2202\u2207\u2208\u2209\u222a\u2229\u2227\u2228\u00ac\u221d]")
TEXT_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201a": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u201e": '"',
        "\u2026": "...",
        "\u00a0": " ",
        "\uf0de": "=>",
        "\uf0e0": "->",
        "\uf02d": "-",
        "\uf03d": "=",
        "\uf044": "Delta",
        "\uf0d7": "x",
        "\u00ac": " ",
    }
)
MOJIBAKE_MARKERS = ("\u00c3", "\u00c2", "\u00e2\u20ac", "\ufffd")
MOJIBAKE_FRAGMENT_RE = re.compile(r"(?:\u00c3.|\u00c2.)+")
SAFE_LATIN = set(
    "\u00e1\u00e0\u00e2\u00e3\u00e4\u00e9\u00e8\u00ea\u00eb\u00ed\u00ec\u00ee\u00ef"
    "\u00f3\u00f2\u00f4\u00f5\u00f6\u00fa\u00f9\u00fb\u00fc\u00e7\u00f1"
    "\u00c1\u00c0\u00c2\u00c3\u00c4\u00c9\u00c8\u00ca\u00cb\u00cd\u00cc\u00ce\u00cf"
    "\u00d3\u00d2\u00d4\u00d5\u00d6\u00da\u00d9\u00db\u00dc\u00c7\u00d1"
    "\u00ba\u00aa\u00b0"
)


def _mojibake_score(value: str) -> int:
    return sum(value.count(marker) for marker in MOJIBAKE_MARKERS) + value.count("\ufffd") * 3


def _repair_mojibake_fragment(match: re.Match[str]) -> str:
    fragment = match.group(0)
    for encoding in ("cp1252", "latin-1"):
        try:
            return fragment.encode(encoding).decode("utf-8")
        except UnicodeError:
            continue
    return fragment


def repair_text_encoding(value: str) -> str:
    text = str(value or "")
    if not any(marker in text for marker in MOJIBAKE_MARKERS):
        return text
    best = text
    best_score = _mojibake_score(text)
    for encoding in ("cp1252", "latin-1"):
        try:
            candidate = text.encode(encoding).decode("utf-8")
        except UnicodeError:
            continue
        score = _mojibake_score(candidate)
        if score < best_score:
            best = candidate
            best_score = score
    return MOJIBAKE_FRAGMENT_RE.sub(_repair_mojibake_fragment, best)


def _strip_unsupported_chars(value: str) -> str:
    cleaned: list[str] = []
    for char in value:
        if char in "\n\t":
            cleaned.append(char)
            continue
        if char in "\r\f\v\x00":
            cleaned.append(" ")
            continue
        if ord(char) < 128 or char in SAFE_LATIN:
            cleaned.append(char)
            continue
        category = unicodedata.category(char)
        if category.startswith(("C", "M")):
            cleaned.append(" ")
            continue
        if category.startswith("L"):
            decomposed = unicodedata.normalize("NFKD", char)
            ascii_base = "".join(item for item in decomposed if ord(item) < 128 and item.isalnum())
            cleaned.append(ascii_base or " ")
            continue
        cleaned.append(" ")
    text = "".join(cleaned)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()


def load_columns(path: Path | None = None) -> list[str]:
    if path and path.exists():
        value = load_json(path)
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return list(value)
    return DEFAULT_COLUMNS


def html_field(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    lowered = value.lower()
    if any(tag in lowered for tag in ["<p", "<br", "<ul", "<ol", "<table", "<div"]):
        return value
    return html_paragraphs(value)


def platform_safe_text(value: str) -> str:
    value = repair_text_encoding(str(value or "")).translate(TEXT_TRANSLATION).translate(MATH_TRANSLATION)
    value = UNSAFE_MATH_RE.sub("[ver imagem]", value)
    return _strip_unsupported_chars(value)


def _public_image_urls(urls: list[str]) -> str:
    public_urls = [url.strip() for url in urls if url.strip().lower().startswith(("http://", "https://"))]
    return public_urls[0] if public_urls else ""


def _public_image_url(value: str) -> str:
    value = str(value or "").strip()
    return value if value.lower().startswith(("http://", "https://")) else ""


def _append_question_observation(question: QuestionRecord, message: str) -> None:
    parts = [part.strip() for part in str(question.observacoes or "").split(";") if part.strip()]
    if message not in parts:
        parts.append(message)
    question.observacoes = "; ".join(parts)


def _duplicate_code_candidate(code: str, used_codes: set[str], index: int) -> str:
    base = re.sub(r"\s+", "", str(code or "").strip()) or "CODIGO_VAZIO"
    candidate = f"{base}-DUP{index:02d}"
    suffix = 2
    while candidate in used_codes:
        candidate = f"{base}-DUP{index:02d}-{suffix}"
        suffix += 1
    used_codes.add(candidate)
    return candidate


def mark_duplicate_question_codes(questions: list[QuestionRecord]) -> int:
    groups: dict[str, list[QuestionRecord]] = {}
    for question in questions:
        code = str(question.codigo_questao or "").strip()
        if code:
            groups.setdefault(code, []).append(question)

    duplicate_groups = {code: items for code, items in groups.items() if len(items) > 1}
    if not duplicate_groups:
        return 0

    used_codes = {code for code, items in groups.items() if len(items) == 1}
    changed = 0
    for original_code, items in sorted(duplicate_groups.items()):
        total = len(items)
        for index, question in enumerate(items, start=1):
            next_code = _duplicate_code_candidate(original_code, used_codes, index)
            question.codigo_questao = next_code
            question.status_validacao = DUPLICATE_CODE_STATUS
            _append_question_observation(
                question,
                f"codigo_duplicado: codigo_original {original_code} apareceu {total} vezes; codigo temporario {next_code}",
            )
            changed += 1
    return changed


def _strip_html(value: str) -> str:
    value = re.sub(r"(?i)<br\s*/?>", "\n", value or "")
    value = re.sub(r"(?is)</p\s*>", "\n\n", value)
    value = re.sub(r"(?is)<[^>]+>", "", value)
    return re.sub(r"\n{3,}", "\n\n", value).strip()


def _enunciado_with_context(question: QuestionRecord) -> str:
    enunciado = (question.enunciado or "").strip()
    context = _strip_html(question.texto_complementar or "")
    if not context:
        return enunciado
    if context and context[:120] in enunciado:
        return enunciado
    if not enunciado:
        return context
    return f"{context}\n\n{enunciado}"


def _question_sort_key(question: QuestionRecord) -> tuple[str, str, int, int, str]:
    match = re.search(r"Q(\d{1,4})\b", question.codigo_questao or "", re.IGNORECASE)
    code_number = int(match.group(1)) if match else 99999
    original_number = int(question.numero_original) if str(question.numero_original or "").isdigit() else code_number
    return (question.banca or "", question.aplicacao or "", original_number, code_number, question.codigo_questao or "")


def _json_safe_value(value: object) -> object:
    if isinstance(value, str):
        return platform_safe_text(value)
    if isinstance(value, list):
        return [_json_safe_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_safe_value(item) for key, item in value.items()}
    return value


def question_to_platform_row(question: QuestionRecord, columns: list[str]) -> dict[str, str]:
    alternative_images = question.alternativas_imagem or {}
    row = {
        "codigo_questao": question.codigo_questao,
        "banca": question.banca,
        "aplicacao": question.aplicacao,
        "categoria": question.taxonomia_area,
        "subcategoria": question.taxonomia_disciplina,
        "assunto": question.taxonomia_assunto,
        "competencia": question.competencia,
        "habilidade": question.habilidade,
        "dificuldade": question.dificuldade,
        "enunciado": platform_safe_text(_enunciado_with_context(question)),
        "texto_complementar_html": platform_safe_text(html_field(question.texto_complementar)),
        "resolucao_html": platform_safe_text(question.resolucao_html),
        "imagem_url": _public_image_urls(question.imagem_url),
        "alternativa_a": platform_safe_text(question.alternativas.get("A", "")),
        "alternativa_b": platform_safe_text(question.alternativas.get("B", "")),
        "alternativa_c": platform_safe_text(question.alternativas.get("C", "")),
        "alternativa_d": platform_safe_text(question.alternativas.get("D", "")),
        "alternativa_e": platform_safe_text(question.alternativas.get("E", "")),
        "alternativa_a_imagem_url": _public_image_url(alternative_images.get("A", "")),
        "alternativa_b_imagem_url": _public_image_url(alternative_images.get("B", "")),
        "alternativa_c_imagem_url": _public_image_url(alternative_images.get("C", "")),
        "alternativa_d_imagem_url": _public_image_url(alternative_images.get("D", "")),
        "alternativa_e_imagem_url": _public_image_url(alternative_images.get("E", "")),
        "alternativa_correta": question.resposta_correta,
    }
    image_columns = {
        "imagem_url",
        "alternativa_a_imagem_url",
        "alternativa_b_imagem_url",
        "alternativa_c_imagem_url",
        "alternativa_d_imagem_url",
        "alternativa_e_imagem_url",
    }
    return {column: (row.get(column, "") if column in image_columns else platform_safe_text(row.get(column, ""))) for column in columns}


def write_questions_jsonl(path: Path, questions: list[QuestionRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for question in questions:
            f.write(json.dumps(_json_safe_value(question.to_dict()), ensure_ascii=False) + "\n")


def read_questions_jsonl(path: Path) -> list[QuestionRecord]:
    questions: list[QuestionRecord] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            data = json.loads(line)
            questions.append(QuestionRecord(**data))
    return questions


def write_platform_csv(path: Path, questions: list[QuestionRecord], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mark_duplicate_question_codes(questions)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, delimiter=";")
        writer.writeheader()
        for question in sorted(questions, key=_question_sort_key):
            writer.writerow(question_to_platform_row(question, columns))


def write_assets_manifest(path: Path, assets: list[AssetRecord]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "asset_id",
        "source_pdf",
        "page",
        "kind",
        "local_path",
        "url",
        "sha1",
        "public_id",
        "width",
        "height",
        "bbox",
        "page_width",
        "page_height",
        "detector",
        "role_hint",
        "notes",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, delimiter=";")
        writer.writeheader()
        for asset in assets:
            row = asset.to_dict()
            row["bbox"] = json.dumps(row.get("bbox", []), ensure_ascii=False)
            writer.writerow({column: row.get(column, "") for column in columns})


def read_assets_manifest(path: Path) -> list[AssetRecord]:
    assets: list[AssetRecord] = []
    if not path.exists():
        return assets
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            bbox_raw = row.get("bbox", "") or "[]"
            try:
                bbox = json.loads(bbox_raw)
            except json.JSONDecodeError:
                bbox = []
            assets.append(
                AssetRecord(
                    asset_id=row.get("asset_id", ""),
                    source_pdf=row.get("source_pdf", ""),
                    page=int(row.get("page") or 0),
                    kind=row.get("kind", ""),
                    local_path=row.get("local_path", ""),
                    url=row.get("url", ""),
                    sha1=row.get("sha1", ""),
                    public_id=row.get("public_id", ""),
                    width=int(row.get("width") or 0),
                    height=int(row.get("height") or 0),
                    bbox=[float(value) for value in bbox] if isinstance(bbox, list) else [],
                    page_width=float(row.get("page_width") or 0),
                    page_height=float(row.get("page_height") or 0),
                    detector=row.get("detector", ""),
                    role_hint=row.get("role_hint", ""),
                    notes=row.get("notes", ""),
                )
            )
    return assets


def write_layout_manifest(path: Path, assets: list[AssetRecord], rules: dict[str, object]) -> None:
    layout_assets = [
        asset
        for asset in assets
        if asset.kind in {"native_image", "layout_visual", "formula_text", "page_raster", "question_composite"} and (asset.url or asset.local_path)
    ]
    data = {
        "schema": "provas_ai.layout_manifest.v1",
        "purpose": "Mapear imagens, diagramas e regioes nao textuais extraidas da prova para uso no CSV e em revisao de layout.",
        "rules": rules,
        "summary": {
            "total_assets": len(layout_assets),
            "by_kind": {
                kind: sum(1 for asset in layout_assets if asset.kind == kind)
                for kind in sorted({asset.kind for asset in layout_assets})
            },
            "cloudinary_uploaded": sum(1 for asset in layout_assets if asset.url.startswith("http")),
            "upload_failed": sum(1 for asset in layout_assets if "cloudinary_upload_failed" in asset.notes),
        },
        "assets": [asset.to_dict() for asset in layout_assets],
    }
    write_json(path, data)
