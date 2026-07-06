from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATTERNS_DIR = ROOT / "config" / "banca_patterns"


def _key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "_", ascii_text.lower()).strip("_")


def _pattern_files(patterns_dir: Path | None = None) -> list[Path]:
    root = patterns_dir or DEFAULT_PATTERNS_DIR
    if not root.exists():
        return []
    return sorted(root.glob("*.json"))


def load_banca_pattern(banca: str, patterns_dir: Path | None = None) -> dict[str, Any]:
    wanted = _key(banca)
    if not wanted:
        return {}

    for path in _pattern_files(patterns_dir):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        names = [str(data.get("banca") or ""), *[str(item) for item in data.get("aliases") or []], path.stem]
        if wanted in {_key(name) for name in names}:
            return data if isinstance(data, dict) else {}
    return {}


def format_banca_pattern_prompt(banca: str, patterns_dir: Path | None = None) -> str:
    data = load_banca_pattern(banca, patterns_dir=patterns_dir)
    if not data:
        return format_known_banca_patterns_prompt(patterns_dir=patterns_dir)

    sections = [
        ("Marcadores de questao", data.get("questionMarkers")),
        ("Marcadores de alternativa", data.get("alternativeMarkers")),
        ("Texto-base", data.get("textBaseRules")),
        ("Enunciado", data.get("statementRules")),
        ("Imagem", data.get("imageRules")),
        ("Layout", data.get("layoutRules")),
        ("Exemplos", data.get("examples")),
    ]
    lines = [
        "",
        "Padrao conhecido desta banca:",
        f"- Banca treinada: {data.get('banca') or banca}",
    ]
    for title, values in sections:
        items = [str(item).strip() for item in (values or []) if str(item).strip()]
        if not items:
            continue
        lines.append(f"- {title}:")
        lines.extend(f"  - {item}" for item in items[:8])
    visual_examples = data.get("visualExamples") or []
    if isinstance(visual_examples, list):
        items = [item for item in visual_examples if isinstance(item, dict)]
        if items:
            lines.append("- Exemplos visuais salvos:")
            for item in items[:12]:
                role = str(item.get("role") or "exemplo_visual").strip()
                label = str(item.get("label") or "sem nome").strip()
                notes = str(item.get("notes") or "").strip()
                detail = f"{role}: {label}"
                if notes:
                    detail = f"{detail} - {notes}"
                lines.append(f"  - {detail}")
    crop_summary = crop_learning_summary(data)
    if crop_summary:
        lines.append("- Aprendizados de corte manual:")
        lines.extend(f"  - {item}" for item in crop_summary[:6])
    return "\n".join(lines)


def _float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return number if number == number else default


def crop_learning_summary(data: dict[str, Any]) -> list[str]:
    learnings = data.get("cropLearnings") or []
    if not isinstance(learnings, list):
        return []
    lines: list[str] = []
    for item in learnings[-12:]:
        if not isinstance(item, dict):
            continue
        code = str(item.get("codigoQuestao") or item.get("assetId") or "asset").strip()
        h = _float(item.get("horizontalPadding"))
        v = _float(item.get("verticalPadding"))
        rule = str(item.get("layoutRule") or "").strip()
        if rule:
            lines.append(rule)
        elif h or v:
            lines.append(f"{code}: expandir crop em ate {h:.1f} pt na horizontal e {v:.1f} pt na vertical.")
    return lines


def layout_adjustments_for_banca(banca: str, patterns_dir: Path | None = None) -> dict[str, float]:
    data = load_banca_pattern(banca, patterns_dir=patterns_dir)
    learnings = data.get("cropLearnings") if data else []
    if not isinstance(learnings, list) or not learnings:
        return {}

    horizontal = 0.0
    vertical = 0.0
    for item in learnings[-80:]:
        if not isinstance(item, dict):
            continue
        horizontal = max(
            horizontal,
            _float(item.get("horizontalPadding")),
            _float(item.get("deltaLeft")),
            _float(item.get("deltaRight")),
        )
        vertical = max(
            vertical,
            _float(item.get("verticalPadding")),
            _float(item.get("deltaTop")),
            _float(item.get("deltaBottom")),
        )
    if horizontal < 1 and vertical < 1:
        return {}

    return {
        "layout_padding": round(min(48.0, max(6.0, vertical, horizontal / 3.0)), 2),
        "layout_merge_gap": round(min(140.0, max(8.0, horizontal * 1.25)), 2),
    }


def format_known_banca_patterns_prompt(patterns_dir: Path | None = None) -> str:
    patterns: list[dict[str, Any]] = []
    for path in _pattern_files(patterns_dir):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            patterns.append(data)
    if not patterns:
        return ""

    lines = [
        "",
        "Padroes de bancas ja treinados para comparacao:",
        "- Se a pagina corresponder claramente a um destes modelos, use as regras dele. Se nao corresponder, extraia de forma generica.",
    ]
    for data in patterns[:8]:
        banca = str(data.get("banca") or "").strip() or "BANCA"
        aliases = [str(item).strip() for item in (data.get("aliases") or []) if str(item).strip()]
        suffix = f" (nomes: {', '.join(aliases[:5])})" if aliases else ""
        lines.append(f"- {banca}{suffix}:")
        for title, field in [
            ("numero", "questionMarkers"),
            ("alternativas", "alternativeMarkers"),
            ("texto-base", "textBaseRules"),
            ("imagem", "imageRules"),
        ]:
            items = [str(item).strip() for item in (data.get(field) or []) if str(item).strip()]
            if items:
                lines.append(f"  - {title}: {'; '.join(items[:2])}")
        visual_examples = [item for item in (data.get("visualExamples") or []) if isinstance(item, dict)]
        if visual_examples:
            visual = []
            for item in visual_examples[:3]:
                role = str(item.get("role") or "visual").strip()
                label = str(item.get("label") or "").strip()
                notes = str(item.get("notes") or "").strip()
                visual.append(" - ".join(part for part in [role, label, notes] if part))
            lines.append(f"  - exemplos visuais: {'; '.join(visual)}")
        crop_summary = crop_learning_summary(data)
        if crop_summary:
            lines.append(f"  - cortes aprendidos: {'; '.join(crop_summary[:2])}")
    return "\n".join(lines)
