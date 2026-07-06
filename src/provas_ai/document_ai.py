from __future__ import annotations

import base64
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .utils import normalize_spaces, write_json


SCOPE = "https://www.googleapis.com/auth/cloud-platform"


class DocumentAiUnavailable(RuntimeError):
    pass


@dataclass
class DocumentAiConfig:
    project_id: str
    location: str
    processor_id: str
    processor_version_id: str = ""
    timeout_seconds: int = 120

    @property
    def resource_name(self) -> str:
        base = f"projects/{self.project_id}/locations/{self.location}/processors/{self.processor_id}"
        if self.processor_version_id:
            return f"{base}/processorVersions/{self.processor_version_id}"
        return base

    @property
    def endpoint(self) -> str:
        return f"https://{self.location}-documentai.googleapis.com/v1/{self.resource_name}:process"


@dataclass
class DocumentAiResult:
    marked_text: str
    summary: dict[str, object]
    response: dict[str, Any]


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def _truthy_env(name: str, default: bool = False) -> bool:
    value = _env(name).lower()
    if not value:
        return default
    return value in {"1", "true", "yes", "sim", "on"}


def _default_adc_path() -> Path:
    appdata = _env("APPDATA")
    if appdata:
        return Path(appdata) / "gcloud" / "application_default_credentials.json"
    return Path.home() / ".config" / "gcloud" / "application_default_credentials.json"


def _adc_path() -> Path | None:
    explicit = _env("GOOGLE_APPLICATION_CREDENTIALS")
    if explicit:
        path = Path(explicit)
        return path if path.exists() else None
    path = _default_adc_path()
    return path if path.exists() else None


def _gcloud_candidates() -> list[Path]:
    values: list[Path] = []
    explicit = _env("GCLOUD_CMD")
    if explicit:
        values.append(Path(explicit))
    values.extend(
        [
            Path(r"C:\Program Files (x86)\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"),
            Path(r"C:\Program Files\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"),
        ]
    )
    return values


def _gcloud_cmd() -> Path | None:
    for candidate in _gcloud_candidates():
        if candidate.exists():
            return candidate
    return None


def _gcloud_access_token(project_id: str) -> str:
    cmd = _gcloud_cmd()
    if not cmd:
        raise DocumentAiUnavailable("gcloud nao encontrado para autenticar Document AI.")
    args = [str(cmd), "auth", "print-access-token"]
    if project_id:
        args.append(f"--project={project_id}")
    result = subprocess.run(args, capture_output=True, text=True, check=False, timeout=30)
    if result.returncode != 0:
        message = (result.stderr or result.stdout or "").strip()
        raise DocumentAiUnavailable(f"gcloud nao conseguiu gerar access token: {message}")
    token = result.stdout.strip()
    if not token:
        raise DocumentAiUnavailable("gcloud retornou access token vazio.")
    return token


def load_document_ai_config() -> DocumentAiConfig:
    project_id = _env("DOCUMENTAI_PROJECT_ID") or _env("GOOGLE_CLOUD_PROJECT") or _env("GOOGLE_PROJECT_ID")
    location = _env("DOCUMENTAI_LOCATION") or "us"
    processor_id = _env("DOCUMENTAI_PROCESSOR_ID")
    processor_version_id = _env("DOCUMENTAI_PROCESSOR_VERSION_ID")
    try:
        timeout_seconds = int(_env("DOCUMENTAI_TIMEOUT_SECONDS") or "120")
    except ValueError:
        timeout_seconds = 120
    return DocumentAiConfig(
        project_id=project_id,
        location=location,
        processor_id=processor_id,
        processor_version_id=processor_version_id,
        timeout_seconds=max(timeout_seconds, 30),
    )


def document_ai_status() -> dict[str, object]:
    config = load_document_ai_config()
    adc = _adc_path()
    gcloud = _gcloud_cmd()
    missing: list[str] = []
    if not config.project_id:
        missing.append("DOCUMENTAI_PROJECT_ID ou GOOGLE_CLOUD_PROJECT")
    if not config.location:
        missing.append("DOCUMENTAI_LOCATION")
    if not config.processor_id:
        missing.append("DOCUMENTAI_PROCESSOR_ID")
    if not adc and not gcloud:
        missing.append("ADC/GOOGLE_APPLICATION_CREDENTIALS ou gcloud")
    return {
        "configured": not missing,
        "project_id": config.project_id,
        "location": config.location,
        "processor_id": config.processor_id,
        "processor_version_id": config.processor_version_id,
        "resource_name": config.resource_name if config.project_id and config.processor_id else "",
        "adc_path": str(adc) if adc else "",
        "gcloud_path": str(gcloud) if gcloud else "",
        "auth_mode": "adc" if adc else "gcloud" if gcloud else "missing",
        "missing": missing,
    }


def _anchor_text(document_text: str, layout: dict[str, Any] | None) -> str:
    if not layout:
        return ""
    anchor = layout.get("textAnchor") or {}
    segments = anchor.get("textSegments") or []
    parts: list[str] = []
    for segment in segments:
        try:
            start = int(segment.get("startIndex") or 0)
            end = int(segment.get("endIndex") or 0)
        except (TypeError, ValueError):
            continue
        if end > start:
            parts.append(document_text[start:end])
    return "".join(parts)


def _page_text(document_text: str, page: dict[str, Any]) -> str:
    direct = _anchor_text(document_text, page.get("layout"))
    if direct.strip():
        return direct

    page_parts: list[str] = []
    for key in ["blocks", "paragraphs", "lines", "tokens"]:
        for item in page.get(key) or []:
            value = _anchor_text(document_text, item.get("layout"))
            if value.strip():
                page_parts.append(value)
        if page_parts:
            break
    return "\n".join(page_parts)


def document_to_marked_text(document: dict[str, Any]) -> str:
    document_text = document.get("text") or ""
    pages = document.get("pages") or []
    if not pages:
        return normalize_spaces(document_text)
    marked_pages: list[str] = []
    for idx, page in enumerate(pages, start=1):
        text = normalize_spaces(_page_text(document_text, page))
        marked_pages.append(f"@@PAGE:{idx}@@\n{text}")
    return "\n\n".join(marked_pages)


def _summary(document: dict[str, Any], marked_text: str) -> dict[str, object]:
    pages = document.get("pages") or []
    return {
        "pages": len(pages),
        "text_chars": len(document.get("text") or ""),
        "marked_text_chars": len(marked_text),
        "blocks": sum(len(page.get("blocks") or []) for page in pages),
        "paragraphs": sum(len(page.get("paragraphs") or []) for page in pages),
        "lines": sum(len(page.get("lines") or []) for page in pages),
        "tokens": sum(len(page.get("tokens") or []) for page in pages),
        "tables": sum(len(page.get("tables") or []) for page in pages),
        "form_fields": sum(len(page.get("formFields") or []) for page in pages),
    }


def _error_message(response_text: str) -> str:
    if len(response_text) > 900:
        return response_text[:900] + "..."
    return response_text


def process_pdf_with_document_ai(
    pdf_path: Path,
    output_dir: Path,
    page_numbers: list[int] | None = None,
) -> DocumentAiResult:
    status = document_ai_status()
    if not status["configured"]:
        missing = ", ".join(status.get("missing") or [])
        raise DocumentAiUnavailable(f"Document AI nao configurado: faltam {missing}")

    config = load_document_ai_config()
    content = base64.b64encode(pdf_path.read_bytes()).decode("ascii")
    payload = {
        "rawDocument": {
            "content": content,
            "mimeType": "application/pdf",
        },
        "fieldMask": "text,pages",
        "imagelessMode": True,
        "processOptions": {
            "ocrConfig": {
                "enableNativePdfParsing": True,
                "premiumFeatures": {
                    "enableMathOcr": _truthy_env("DOCUMENTAI_ENABLE_MATH_OCR", True),
                },
            }
        },
    }
    if page_numbers:
        payload["processOptions"]["individualPageSelector"] = {"pages": page_numbers}

    if _adc_path():
        try:
            import google.auth  # type: ignore
            from google.auth.transport.requests import AuthorizedSession  # type: ignore
        except ImportError as exc:
            raise DocumentAiUnavailable("Biblioteca google-auth ausente para ADC/OAuth.") from exc
        credentials, _ = google.auth.default(scopes=[SCOPE])
        session = AuthorizedSession(credentials)
        response = session.post(config.endpoint, json=payload, timeout=config.timeout_seconds)
    else:
        import requests  # type: ignore

        token = _gcloud_access_token(config.project_id)
        response = requests.post(
            config.endpoint,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=config.timeout_seconds,
        )
    if response.status_code >= 400:
        raise RuntimeError(f"Document AI HTTP {response.status_code}: {_error_message(response.text)}")

    data = response.json()
    document = data.get("document") or {}
    marked_text = document_to_marked_text(document)
    summary = _summary(document, marked_text)
    summary.update(
        {
            "project_id": config.project_id,
            "location": config.location,
            "processor_id": config.processor_id,
            "processor_version_id": config.processor_version_id,
            "resource_name": config.resource_name,
        }
    )

    write_json(output_dir / "document_ai_response.json", data)
    write_json(output_dir / "document_ai_summary.json", summary)
    (output_dir / "document_ai_text.txt").write_text(marked_text, encoding="utf-8")
    return DocumentAiResult(marked_text=marked_text, summary=summary, response=data)
