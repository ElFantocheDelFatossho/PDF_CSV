from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = ROOT / "tests" / "fixtures" / "regression_baseline.json"


def load_baseline() -> dict[str, Any]:
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))


def jsonl_count(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def issue_counts(review_manifest: dict[str, Any]) -> Counter[str]:
    counts: Counter[str] = Counter()
    rows = review_manifest.get("rows") or []
    if not isinstance(rows, list):
        return counts
    for row in rows:
        if not isinstance(row, dict):
            continue
        for issue in str(row.get("issues") or "").split("|"):
            issue = issue.strip()
            if issue:
                counts[issue] += 1
    return counts


def run_metrics(run_dir: Path) -> dict[str, int]:
    pre_export = load_json(run_dir / "pre_export_review.json")
    asset_summary = pre_export.get("asset_association_summary")
    if not isinstance(asset_summary, dict):
        asset_summary = {}
    review_manifest = load_json(run_dir / "revisao_pre_export" / "manifesto_revisao.json")
    issues = issue_counts(review_manifest)
    incomplete_alternatives = int(issues.get("alternativas_obrigatorias_incompletas_ABCD") or 0)
    return {
        "extracted_blocks": jsonl_count(run_dir / "questions.jsonl"),
        "review_questions": jsonl_count(run_dir / "questions_platform.jsonl"),
        "rejected_questions": jsonl_count(run_dir / "questions_rejeitadas.jsonl"),
        "needs_review": int(pre_export.get("needs_review") or 0),
        "critical_blocks": int(pre_export.get("critical_issues") or 0),
        "out_of_template": int(issues.get("questao_fora_template_revisar") or 0),
        "missing_answer": int(issues.get("gabarito_ausente") or 0),
        "missing_difficulty": int(issues.get("dificuldade_invalida_ou_ausente") or 0),
        "incomplete_alternatives": int(incomplete_alternatives),
        "with_image": int(pre_export.get("questions_with_images") or 0),
        "blocked_assets": int(
            asset_summary.get("questions_with_blocked_page_assets")
            or asset_summary.get("blocked_assets")
            or 0
        ),
    }


def assert_no_regression(actual: dict[str, int], expected: dict[str, Any]) -> None:
    failures: list[str] = []
    for metric, config in expected.items():
        baseline = int(config["value"])
        direction = str(config["direction"])
        value = int(actual.get(metric, 0))
        if direction == "min" and value < baseline:
            failures.append(f"{metric}: {value} < baseline {baseline}")
        elif direction == "max" and value > baseline:
            failures.append(f"{metric}: {value} > baseline {baseline}")
    assert not failures, "; ".join(failures)
