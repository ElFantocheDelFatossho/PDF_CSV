from __future__ import annotations

import base64
import json
import os
import re
from pathlib import Path
from typing import Any


def openai_configured() -> bool:
    return bool(os.getenv("OPENAI_API_KEY", "").strip())


def openai_default_model() -> str:
    return os.getenv("OPENAI_MODEL", "").strip() or "gpt-5.4-nano"


def _client() -> Any:
    try:
        from openai import OpenAI  # type: ignore
    except ImportError as exc:
        raise RuntimeError("openai nao esta instalado. Rode: python -m pip install openai") from exc
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY nao configurada.")
    try:
        timeout = float(os.getenv("OPENAI_TIMEOUT_SECONDS", "90").strip() or 90)
    except ValueError:
        timeout = 90.0
    return OpenAI(api_key=api_key, timeout=max(1.0, timeout))


def _json_from_text(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", text, flags=re.S)
        if not match:
            raise
        value = json.loads(match.group(0))
    if isinstance(value, list):
        return {"questoes": value}
    if isinstance(value, dict):
        return value
    raise ValueError("OpenAI retornou JSON invalido.")


def _response_text(response: Any) -> str:
    direct = getattr(response, "output_text", "")
    if direct:
        return str(direct)
    parts: list[str] = []
    for output in getattr(response, "output", []) or []:
        for content in getattr(output, "content", []) or []:
            text = getattr(content, "text", "")
            if text:
                parts.append(str(text))
    return "\n".join(parts)


def _data_url(image_path: Path) -> str:
    suffix = image_path.suffix.lower()
    mime = "image/jpeg" if suffix in {".jpg", ".jpeg"} else "image/png"
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _text_format(schema_name: str, schema: dict[str, Any] | None) -> dict[str, Any]:
    if schema:
        return {
            "format": {
                "type": "json_schema",
                "name": schema_name[:64],
                "schema": schema,
                "strict": True,
            }
        }
    return {"format": {"type": "json_object"}}


def _create_response(
    *,
    input_payload: list[dict[str, Any]],
    schema_name: str,
    schema: dict[str, Any] | None,
    model: str | None,
    max_output_tokens: int,
    temperature: float,
) -> Any:
    client = _client()
    model_name = model or openai_default_model()
    try:
        return client.responses.create(
            model=model_name,
            input=input_payload,
            text=_text_format(schema_name, schema),
            max_output_tokens=max_output_tokens,
            temperature=temperature,
        )
    except Exception as exc:
        if not schema or "json_schema" not in str(exc):
            raise
        return client.responses.create(
            model=model_name,
            input=input_payload,
            text=_text_format(schema_name, None),
            max_output_tokens=max_output_tokens,
            temperature=temperature,
        )


def generate_json_from_text(
    prompt: str,
    *,
    schema: dict[str, Any] | None = None,
    schema_name: str = "structured_output",
    model: str | None = None,
    max_output_tokens: int = 12000,
    temperature: float = 0.1,
) -> dict[str, Any]:
    print(f"IA OpenAI: usando modelo {model or openai_default_model()}", flush=True)
    response = _create_response(
        input_payload=[{"role": "user", "content": [{"type": "input_text", "text": prompt}]}],
        schema_name=schema_name,
        schema=schema,
        model=model,
        max_output_tokens=max_output_tokens,
        temperature=temperature,
    )
    return _json_from_text(_response_text(response) or "{}")


def generate_json_from_image(
    image_path: Path,
    prompt: str,
    *,
    schema: dict[str, Any] | None = None,
    schema_name: str = "visual_extract",
    model: str | None = None,
    max_output_tokens: int = 12000,
    temperature: float = 0.05,
) -> dict[str, Any]:
    print(f"IA OpenAI: usando modelo {model or openai_default_model()} em {image_path.name}", flush=True)
    response = _create_response(
        input_payload=[
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {"type": "input_image", "image_url": _data_url(image_path), "detail": "high"},
                ],
            }
        ],
        schema_name=schema_name,
        schema=schema,
        model=model,
        max_output_tokens=max_output_tokens,
        temperature=temperature,
    )
    return _json_from_text(_response_text(response) or '{"questoes":[]}')
