from __future__ import annotations

import json
import re
import unicodedata
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .banca_patterns import _key, load_banca_pattern

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATTERNS_PATH = ROOT / "config" / "banca_patterns_v1.json"
DEFAULT_LEGACY_DIR = ROOT / "config" / "banca_patterns"

CONFIDENCE_AUTOMATIC = 90
CONFIDENCE_HUMAN_REVIEW = 75
CONFIDENCE_ABSTAIN = 60
AUDIT_LOG_LIMIT = 500
DEFAULT_UNKNOWN_STATUS = "needs_review"


def _normalize_text(value: Any) -> str:
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    ascii_text = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", ascii_text).strip().lower()


def _clamp_score(value: float) -> int:
    return max(0, min(100, int(round(value))))


def _contains(text: str, marker: str) -> bool:
    return _normalize_text(marker) in text


def _coerce_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


@dataclass(frozen=True)
class LayoutPrediction:
    predicted_layout: str
    typical_columns: int
    layout_column_advised: int | None
    split_position_hint: float | None
    confidence_score: int
    reasoning: str
    banca: str
    matched_signature_id: str | None
    matched_markers: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AlternativeImagePrediction:
    has_image_alternatives: bool
    confidence_score: int
    reasoning: str
    banca: str
    matched_indicators: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DuplicateRiskPrediction:
    has_duplicate_risk: bool
    risk_score: int
    reasoning: str
    banca: str
    matched_keywords: list[str]
    suggested_status: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StatusPrediction:
    predicted_status: str
    confidence_score: int
    reasoning: str
    banca: str
    automation_recommendation: str
    decision_log: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BancaLearnModel:
    """
    Advisory banca rules engine.

    Coexistence contract:
    - Legacy `banca_patterns.py` remains the source for prompt/crop helpers (v0).
    - This module adds explicit confidence-based advisory decisions (v1).
    - No parser/exporter behavior changes happen here; callers opt in later.
    """

    schema_version = "banca_rules_v1"

    def __init__(
        self,
        patterns_path: str | Path = DEFAULT_PATTERNS_PATH,
        legacy_patterns_dir: str | Path = DEFAULT_LEGACY_DIR,
    ) -> None:
        self.patterns_path = Path(patterns_path)
        self.legacy_patterns_dir = Path(legacy_patterns_dir)
        data = self._load_patterns()
        self.dataset_version = str(data["dataset_version"])
        self.metadata = data["metadata"]
        self.patterns = data["banca_patterns"]
        self.confidence_cutoffs = self.metadata["advisory_cutoffs"]
        self._aliases = self._build_alias_map()
        self._audit_log: deque[dict[str, Any]] = deque(maxlen=AUDIT_LOG_LIMIT)

    def _load_patterns(self) -> dict[str, Any]:
        if not self.patterns_path.exists():
            raise FileNotFoundError(f"banca patterns v1 not found: {self.patterns_path}")
        data = json.loads(self.patterns_path.read_text(encoding="utf-8"))
        self._validate_patterns(data)
        return data

    def _validate_patterns(self, data: Any) -> None:
        if not isinstance(data, dict):
            raise ValueError("banca_patterns_v1.json must be a JSON object")
        required_top_level = {
            "schema_version",
            "dataset_version",
            "confidence_scale",
            "metadata",
            "banca_patterns",
        }
        missing = sorted(required_top_level - set(data))
        if missing:
            raise ValueError(f"banca_patterns_v1.json missing top-level keys: {', '.join(missing)}")
        if data["schema_version"] != "banca_patterns_v1":
            raise ValueError(f"unexpected schema_version: {data['schema_version']}")
        if data["confidence_scale"] != "0-100":
            raise ValueError("confidence_scale must be '0-100'")
        metadata = data["metadata"]
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be an object")
        cutoffs = metadata.get("advisory_cutoffs")
        if not isinstance(cutoffs, dict):
            raise ValueError("metadata.advisory_cutoffs must be an object")
        for key in ("automatic_candidate", "human_review_default", "abstain_below"):
            self._validate_confidence(cutoffs.get(key), f"metadata.advisory_cutoffs.{key}")
        banca_patterns = data["banca_patterns"]
        if not isinstance(banca_patterns, dict) or not banca_patterns:
            raise ValueError("banca_patterns must contain at least one banca")
        for banca_name, pattern in banca_patterns.items():
            self._validate_banca_pattern(banca_name, pattern)

    def _validate_banca_pattern(self, banca_name: str, pattern: Any) -> None:
        if not isinstance(pattern, dict):
            raise ValueError(f"{banca_name}: banca pattern must be an object")
        required = {
            "aliases",
            "legacy_source",
            "coverage",
            "layout_signatures",
            "alternative_profiles",
            "duplicate_keywords",
            "status_patterns",
            "crop_learning_summary",
        }
        missing = sorted(required - set(pattern))
        if missing:
            raise ValueError(f"{banca_name}: missing keys {', '.join(missing)}")
        if not isinstance(pattern["aliases"], list):
            raise ValueError(f"{banca_name}: aliases must be a list")
        if not isinstance(pattern["layout_signatures"], list) or not pattern["layout_signatures"]:
            raise ValueError(f"{banca_name}: layout_signatures must be a non-empty list")
        if not isinstance(pattern["alternative_profiles"], list) or not pattern["alternative_profiles"]:
            raise ValueError(f"{banca_name}: alternative_profiles must be a non-empty list")
        if not isinstance(pattern["duplicate_keywords"], list):
            raise ValueError(f"{banca_name}: duplicate_keywords must be a list")
        if not isinstance(pattern["status_patterns"], list) or not pattern["status_patterns"]:
            raise ValueError(f"{banca_name}: status_patterns must be a non-empty list")
        for signature in pattern["layout_signatures"]:
            self._validate_signature(banca_name, signature)
        for profile in pattern["alternative_profiles"]:
            self._validate_profile(banca_name, profile)
        for status_pattern in pattern["status_patterns"]:
            self._validate_status_pattern(banca_name, status_pattern)

    def _validate_signature(self, banca_name: str, signature: Any) -> None:
        if not isinstance(signature, dict):
            raise ValueError(f"{banca_name}: layout signature must be an object")
        for key in ("id", "predicted_layout", "typical_columns", "markers", "minimum_matches", "confidence_baseline"):
            if key not in signature:
                raise ValueError(f"{banca_name}: layout signature missing {key}")
        self._validate_confidence(signature["confidence_baseline"], f"{banca_name}.layout_signatures.{signature['id']}.confidence_baseline")

    def _validate_profile(self, banca_name: str, profile: Any) -> None:
        if not isinstance(profile, dict):
            raise ValueError(f"{banca_name}: alternative profile must be an object")
        for key in ("id", "markers", "minimum_matches", "expected_count", "confidence_baseline"):
            if key not in profile:
                raise ValueError(f"{banca_name}: alternative profile missing {key}")
        self._validate_confidence(profile["confidence_baseline"], f"{banca_name}.alternative_profiles.{profile['id']}.confidence_baseline")

    def _validate_status_pattern(self, banca_name: str, status_pattern: Any) -> None:
        if not isinstance(status_pattern, dict):
            raise ValueError(f"{banca_name}: status pattern must be an object")
        for key in ("id", "predicted_status", "indicators", "minimum_matches", "confidence_baseline"):
            if key not in status_pattern:
                raise ValueError(f"{banca_name}: status pattern missing {key}")
        self._validate_confidence(status_pattern["confidence_baseline"], f"{banca_name}.status_patterns.{status_pattern['id']}.confidence_baseline")

    def _validate_confidence(self, value: Any, label: str) -> None:
        if not isinstance(value, (int, float)):
            raise ValueError(f"{label} must be numeric")
        if value < 0 or value > 100:
            raise ValueError(f"{label} must be in 0-100 range")

    def _build_alias_map(self) -> dict[str, str]:
        aliases: dict[str, str] = {}
        for banca_name, pattern in self.patterns.items():
            names = [banca_name, *[str(item) for item in pattern.get("aliases", [])]]
            legacy_source = pattern.get("legacy_source") or {}
            if isinstance(legacy_source, dict):
                stem = Path(str(legacy_source.get("path") or "")).stem
                if stem:
                    names.append(stem)
            for name in names:
                key = _key(name)
                if key:
                    aliases[key] = banca_name
        return aliases

    def resolve_banca(self, banca_hint: str | None) -> str | None:
        key = _key(banca_hint or "")
        if not key:
            return None
        return self._aliases.get(key)

    def predict_layout(
        self,
        question_data: Mapping[str, Any] | Any,
        banca_hint: str | None = None,
    ) -> LayoutPrediction:
        question = self._question_payload(question_data, banca_hint=banca_hint)
        banca = question["resolved_banca"]
        if not banca:
            return LayoutPrediction(
                predicted_layout="unknown_layout",
                typical_columns=0,
                layout_column_advised=None,
                split_position_hint=None,
                confidence_score=CONFIDENCE_ABSTAIN,
                reasoning="Banca nao mapeada no dataset v1; manter revisao humana.",
                banca="UNKNOWN",
                matched_signature_id=None,
                matched_markers=[],
            )

        pattern = self.patterns[banca]
        text = question["normalized_text"]
        best_signature: dict[str, Any] | None = None
        best_markers: list[str] = []
        best_confidence = 0
        for signature in pattern["layout_signatures"]:
            markers = [marker for marker in signature["markers"] if _contains(text, marker)]
            if len(markers) < int(signature["minimum_matches"]):
                continue
            confidence = float(signature["confidence_baseline"]) + max(0, len(markers) - int(signature["minimum_matches"])) * 4
            if question["layout_column"] >= 0:
                confidence += 6
            if question["bbox"]:
                confidence += 4
            if question["tem_imagem"]:
                confidence += 3
            confidence = _clamp_score(confidence)
            if confidence > best_confidence:
                best_signature = signature
                best_markers = markers
                best_confidence = confidence

        if not best_signature:
            fallback_columns = 2 if question["layout_column"] >= 0 else 1
            confidence = 68 if question["layout_column"] >= 0 else CONFIDENCE_ABSTAIN
            reasoning = "Sem assinatura textual suficiente; usando pista estrutural minima do payload."
            return LayoutPrediction(
                predicted_layout="two_columns" if fallback_columns == 2 else "single_column",
                typical_columns=fallback_columns,
                layout_column_advised=question["layout_column"] if question["layout_column"] >= 0 else None,
                split_position_hint=None,
                confidence_score=confidence,
                reasoning=reasoning,
                banca=banca,
                matched_signature_id=None,
                matched_markers=[],
            )

        reasoning = f"Assinatura {best_signature['id']} casou com {len(best_markers)} marcador(es)."
        return LayoutPrediction(
            predicted_layout=str(best_signature["predicted_layout"]),
            typical_columns=int(best_signature["typical_columns"]),
            layout_column_advised=question["layout_column"] if question["layout_column"] >= 0 else (0 if int(best_signature["typical_columns"]) == 1 else None),
            split_position_hint=best_signature.get("split_position_hint"),
            confidence_score=best_confidence,
            reasoning=reasoning,
            banca=banca,
            matched_signature_id=str(best_signature["id"]),
            matched_markers=best_markers,
        )

    def predict_alternatives_image(
        self,
        question_data: Mapping[str, Any] | Any,
        banca_hint: str | None = None,
    ) -> AlternativeImagePrediction:
        question = self._question_payload(question_data, banca_hint=banca_hint)
        banca = question["resolved_banca"] or "UNKNOWN"
        matched: list[str] = []
        if question["alternativas_imagem"]:
            matched.append("alternativas_imagem")
        for indicator in ("alternativas_visuais_revisar", "observe as imagens", "figura", "grafico", "mapa"):
            if _contains(question["normalized_text"], indicator):
                matched.append(indicator)
        has_images = bool(question["alternativas_imagem"])
        if "alternativas_visuais_revisar" in matched:
            has_images = True
        if matched:
            confidence = 96 if has_images else 78
            reasoning = f"Indicadores visuais detectados: {', '.join(sorted(set(matched)))}."
        else:
            confidence = 24
            reasoning = "Nenhum indicador forte de alternativa visual."
        return AlternativeImagePrediction(
            has_image_alternatives=has_images,
            confidence_score=confidence,
            reasoning=reasoning,
            banca=banca,
            matched_indicators=sorted(set(matched)),
        )

    def predict_duplicate_risk(
        self,
        question_data: Mapping[str, Any] | Any,
        banca_hint: str | None = None,
        previous_questions: Sequence[Mapping[str, Any] | Any] | None = None,
    ) -> DuplicateRiskPrediction:
        question = self._question_payload(question_data, banca_hint=banca_hint)
        banca = question["resolved_banca"]
        if not banca:
            return DuplicateRiskPrediction(
                has_duplicate_risk=False,
                risk_score=CONFIDENCE_ABSTAIN,
                reasoning="Banca nao mapeada no dataset v1; risco de duplicata fica indefinido.",
                banca="UNKNOWN",
                matched_keywords=[],
                suggested_status=DEFAULT_UNKNOWN_STATUS,
            )

        pattern = self.patterns[banca]
        text = question["normalized_text"]
        matched = [keyword for keyword in pattern["duplicate_keywords"] if _contains(text, keyword)]
        score = 22 + len(matched) * 18
        if "codigo_duplicado" in text:
            matched.append("codigo_duplicado")
            score = 100
        if previous_questions:
            current_code = str(question["codigo_questao"] or "").strip()
            current_number = str(question["numero_original"] or "").strip()
            seen_codes = {str(self._get_value(item, "codigo_questao") or "").strip() for item in previous_questions}
            seen_numbers = {str(self._get_value(item, "numero_original") or "").strip() for item in previous_questions}
            if current_code and current_code in seen_codes:
                matched.append("codigo_questao_repetido")
                score = max(score, 99)
            if current_number and current_number in seen_numbers:
                matched.append("numero_original_repetido")
                score = max(score, 90)
        enunciado = str(question["enunciado"] or "").strip()
        if len(enunciado) < 48 and not question["alternatives"]:
            score += 10
        score = _clamp_score(score)
        has_risk = score >= 60
        suggested_status = "bloqueio_revisao" if score >= 85 else DEFAULT_UNKNOWN_STATUS
        reasoning = (
            f"Risco de duplicata {'alto' if has_risk else 'baixo'} "
            f"com {len(set(matched))} gatilho(s) observados."
        )
        return DuplicateRiskPrediction(
            has_duplicate_risk=has_risk,
            risk_score=score,
            reasoning=reasoning,
            banca=banca,
            matched_keywords=sorted(set(matched)),
            suggested_status=suggested_status,
        )

    def predict_status(
        self,
        question_data: Mapping[str, Any] | Any,
        banca_hint: str | None = None,
        layout_prediction: LayoutPrediction | None = None,
        alternative_prediction: AlternativeImagePrediction | None = None,
        duplicate_prediction: DuplicateRiskPrediction | None = None,
    ) -> StatusPrediction:
        question = self._question_payload(question_data, banca_hint=banca_hint)
        banca = question["resolved_banca"]
        if not banca:
            decision_log = {
                "engine_version": self.dataset_version,
                "mode": "advisory_v1",
                "reason": "banca_unmapped",
                "confidence_band": "abstain",
            }
            prediction = StatusPrediction(
                predicted_status=DEFAULT_UNKNOWN_STATUS,
                confidence_score=CONFIDENCE_ABSTAIN,
                reasoning="Banca sem seed no dataset v1; seguir revisao humana.",
                banca="UNKNOWN",
                automation_recommendation="human_review",
                decision_log=decision_log,
            )
            self._register_audit("predict_status", prediction.decision_log)
            return prediction

        pattern = self.patterns[banca]
        layout = layout_prediction or self.predict_layout(question, banca_hint=banca)
        alt_image = alternative_prediction or self.predict_alternatives_image(question, banca_hint=banca)
        duplicate = duplicate_prediction or self.predict_duplicate_risk(question, banca_hint=banca)
        objective_profile = self._best_alternative_profile(question, pattern)
        status_votes = self._status_votes(question, pattern, objective_profile, layout, alt_image, duplicate)
        predicted_status, confidence, evidence = self._choose_status(status_votes)
        automation = "automatic_candidate" if predicted_status == "auto_valid" and confidence >= self.confidence_cutoffs["automatic_candidate"] else "human_review"
        decision_log = {
            "engine_version": self.dataset_version,
            "schema_version": self.schema_version,
            "mode": "advisory_v1",
            "banca": banca,
            "legacy_source": pattern["legacy_source"]["path"],
            "legacy_status": pattern["legacy_source"]["legacy_status"],
            "confidence_band": self._confidence_band(confidence),
            "automation_recommendation": automation,
            "objective_profile": objective_profile,
            "layout_prediction": layout.to_dict(),
            "alternative_prediction": alt_image.to_dict(),
            "duplicate_prediction": duplicate.to_dict(),
            "status_votes": status_votes,
            "chosen_evidence": evidence,
        }
        reasoning = (
            f"Status {predicted_status} escolhido com confianca {confidence}/100; "
            f"faixa={decision_log['confidence_band']}."
        )
        prediction = StatusPrediction(
            predicted_status=predicted_status,
            confidence_score=confidence,
            reasoning=reasoning,
            banca=banca,
            automation_recommendation=automation,
            decision_log=decision_log,
        )
        self._register_audit("predict_status", prediction.decision_log)
        return prediction

    def audit(self) -> list[dict[str, Any]]:
        return list(self._audit_log)

    def _status_votes(
        self,
        question: dict[str, Any],
        pattern: dict[str, Any],
        objective_profile: dict[str, Any],
        layout: LayoutPrediction,
        alt_image: AlternativeImagePrediction,
        duplicate: DuplicateRiskPrediction,
    ) -> list[dict[str, Any]]:
        votes: list[dict[str, Any]] = []
        for status_pattern in pattern["status_patterns"]:
            matched = [
                indicator
                for indicator in status_pattern["indicators"]
                if _contains(question["normalized_text"], indicator)
            ]
            if len(matched) < int(status_pattern["minimum_matches"]):
                continue
            if status_pattern.get("requires_tem_imagem") and not question["tem_imagem"]:
                continue
            if status_pattern.get("requires_enunciado") and len(str(question["enunciado"] or "").strip()) < 20:
                continue
            if (
                status_pattern["predicted_status"] == "revisar_imagem"
                and question["image_urls"]
                and not alt_image.has_image_alternatives
            ):
                continue
            votes.append(
                {
                    "source": f"status_pattern:{status_pattern['id']}",
                    "predicted_status": status_pattern["predicted_status"],
                    "confidence": _clamp_score(float(status_pattern["confidence_baseline"]) + len(matched) * 2),
                    "matched": matched,
                }
            )

        if duplicate.risk_score >= 85:
            votes.append(
                {
                    "source": "duplicate_risk",
                    "predicted_status": "bloqueio_revisao",
                    "confidence": max(duplicate.risk_score, 90),
                    "matched": duplicate.matched_keywords,
                }
            )
        elif duplicate.risk_score >= 60:
            votes.append(
                {
                    "source": "duplicate_risk",
                    "predicted_status": DEFAULT_UNKNOWN_STATUS,
                    "confidence": duplicate.risk_score,
                    "matched": duplicate.matched_keywords,
                }
            )

        missing_image = question["tem_imagem"] and not question["image_urls"]
        if alt_image.has_image_alternatives or missing_image:
            confidence = max(alt_image.confidence_score, 90 if missing_image else 78)
            votes.append(
                {
                    "source": "image_review",
                    "predicted_status": "revisar_imagem",
                    "confidence": confidence,
                    "matched": alt_image.matched_indicators + (["imagem_url_ausente"] if missing_image else []),
                }
            )

        structure_confidence = int(objective_profile["confidence"])
        if structure_confidence >= self.confidence_cutoffs["human_review_default"] and duplicate.risk_score < 60 and not missing_image:
            auto_confidence = _clamp_score((structure_confidence * 0.55) + (layout.confidence_score * 0.20) + ((100 - duplicate.risk_score) * 0.25))
            votes.append(
                {
                    "source": "objective_structure",
                    "predicted_status": "auto_valid",
                    "confidence": auto_confidence,
                    "matched": objective_profile["matched_markers"],
                }
            )
        elif structure_confidence >= self.confidence_cutoffs["abstain_below"]:
            review_confidence = _clamp_score((structure_confidence * 0.6) + (layout.confidence_score * 0.1) + 10)
            votes.append(
                {
                    "source": "objective_structure",
                    "predicted_status": "revisar_ia",
                    "confidence": review_confidence,
                    "matched": objective_profile["matched_markers"],
                }
            )
        else:
            votes.append(
                {
                    "source": "fallback",
                    "predicted_status": DEFAULT_UNKNOWN_STATUS,
                    "confidence": _clamp_score(55 + (layout.confidence_score * 0.2)),
                    "matched": [],
                }
            )
        return votes

    def _choose_status(self, votes: list[dict[str, Any]]) -> tuple[str, int, dict[str, Any]]:
        priority = {
            "bloqueio_revisao": 5,
            "revisar_imagem": 4,
            "revisar_ia": 3,
            "needs_review": 2,
            "auto_valid": 1,
        }
        best = max(
            votes,
            key=lambda item: (int(item["confidence"]), priority.get(str(item["predicted_status"]), 0)),
        )
        return str(best["predicted_status"]), int(best["confidence"]), best

    def _best_alternative_profile(self, question: dict[str, Any], pattern: dict[str, Any]) -> dict[str, Any]:
        best = {
            "profile_id": None,
            "confidence": 0,
            "matched_markers": [],
            "alternative_count": len(question["alternatives"]),
        }
        alt_keys = {str(key).strip().upper() for key in question["alternatives"].keys()}
        text = question["normalized_text"]
        for profile in pattern["alternative_profiles"]:
            matched = [marker for marker in profile["markers"] if _contains(text, marker)]
            if len(matched) < int(profile["minimum_matches"]) and alt_keys:
                matched = sorted(set(matched) | alt_keys)
            if not matched:
                expected_count = int(profile["expected_count"])
                if len(alt_keys) >= int(profile["minimum_matches"]) and len(alt_keys) >= max(1, expected_count - 1):
                    matched = sorted(alt_keys)
            if len(matched) < int(profile["minimum_matches"]):
                continue
            confidence = float(profile["confidence_baseline"]) + max(0, len(matched) - int(profile["minimum_matches"])) * 3
            if len(question["alternatives"]) >= int(profile["expected_count"]):
                confidence += 6
            candidate = {
                "profile_id": str(profile["id"]),
                "confidence": _clamp_score(confidence),
                "matched_markers": matched,
                "alternative_count": len(question["alternatives"]),
            }
            if int(candidate["confidence"]) > int(best["confidence"]):
                best = candidate
        return best

    def _question_payload(
        self,
        question_data: Mapping[str, Any] | Any,
        banca_hint: str | None = None,
    ) -> dict[str, Any]:
        alternatives = self._get_value(question_data, "alternativas") or {}
        if not isinstance(alternatives, dict):
            alternatives = {}
        alternativas_imagem = self._get_value(question_data, "alternativas_imagem") or {}
        if not isinstance(alternativas_imagem, dict):
            alternativas_imagem = {}
        image_urls = self._get_value(question_data, "imagem_url") or []
        if isinstance(image_urls, str):
            image_urls = [image_urls] if image_urls else []
        image_urls = [str(item) for item in _coerce_list(image_urls) if str(item).strip()]
        observacoes = str(self._get_value(question_data, "observacoes") or "")
        enunciado = str(self._get_value(question_data, "enunciado") or "")
        texto_complementar = str(self._get_value(question_data, "texto_complementar") or "")
        layout_column_value = self._get_value(question_data, "layout_column")
        if layout_column_value in (None, ""):
            layout_column = -1
        else:
            layout_column = int(layout_column_value)
        combined = " ".join(
            part
            for part in [
                texto_complementar,
                enunciado,
                " ".join(f"{key} {value}" for key, value in alternatives.items()),
                observacoes,
            ]
            if part
        )
        banca_raw = banca_hint or self._get_value(question_data, "banca")
        return {
            "banca": banca_raw,
            "resolved_banca": self.resolve_banca(str(banca_raw or "")),
            "codigo_questao": self._get_value(question_data, "codigo_questao"),
            "numero_original": self._get_value(question_data, "numero_original"),
            "enunciado": enunciado,
            "texto_complementar": texto_complementar,
            "alternatives": alternatives,
            "alternativas_imagem": alternativas_imagem,
            "image_urls": image_urls,
            "tem_imagem": bool(self._get_value(question_data, "tem_imagem")),
            "bbox": self._get_value(question_data, "bbox") or [],
            "layout_column": layout_column,
            "observacoes": observacoes,
            "normalized_text": _normalize_text(combined),
        }

    def _confidence_band(self, confidence_score: int) -> str:
        if confidence_score >= self.confidence_cutoffs["automatic_candidate"]:
            return "automatic_candidate"
        if confidence_score >= self.confidence_cutoffs["human_review_default"]:
            return "human_light_review"
        if confidence_score >= self.confidence_cutoffs["abstain_below"]:
            return "human_review"
        return "abstain"

    def _register_audit(self, decision_type: str, payload: dict[str, Any]) -> None:
        self._audit_log.append(
            {
                "decision_type": decision_type,
                "dataset_version": self.dataset_version,
                "payload": payload,
            }
        )

    def _get_value(self, question_data: Mapping[str, Any] | Any, key: str) -> Any:
        if isinstance(question_data, Mapping):
            return question_data.get(key)
        return getattr(question_data, key, None)

    def legacy_pattern(self, banca_hint: str | None) -> dict[str, Any]:
        banca = self.resolve_banca(banca_hint)
        if not banca:
            return {}
        return load_banca_pattern(banca, patterns_dir=self.legacy_patterns_dir)
