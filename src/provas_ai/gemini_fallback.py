from __future__ import annotations

# Utilitario standalone; nao integrado ao pipeline principal (nao importado por cli.py).

import json
import os
from pathlib import Path


PROMPT = """Extraia somente questoes de multipla escolha da imagem/PDF fornecido.
Retorne JSON valido no schema informado. Separe texto complementar, enunciado e alternativas.
Use string vazia para campos ausentes e marque status_validacao como needs_review quando houver duvida."""


def extract_page_with_gemini(image_path: Path, schema_path: Path, model: str | None = None) -> dict[str, object]:
    try:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore
    except ImportError as exc:
        raise RuntimeError("google-genai nao esta instalado. Rode: python -m pip install -e .[gemini]") from exc

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY nao configurada no ambiente.")

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    client = genai.Client(api_key=api_key)
    model_name = model or os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    response = client.models.generate_content(
        model=model_name,
        contents=[
            types.Part.from_bytes(data=image_path.read_bytes(), mime_type="image/png"),
            PROMPT,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
        ),
    )
    text = getattr(response, "text", "") or "{}"
    return json.loads(text)
