from __future__ import annotations

import os
import re
from pathlib import Path

from .document_ai import document_ai_status


ROOT = Path(__file__).resolve().parents[2]


def _present(name: str) -> bool:
    return bool(os.getenv(name, "").strip())


def check_secrets() -> dict[str, object]:
    cloudinary_url = _present("CLOUDINARY_URL")
    cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME", "").strip()
    cloud_name_valid = (not cloud_name) or bool(re.fullmatch(r"[A-Za-z0-9-]+", cloud_name))
    cloudinary_split = all(
        _present(name)
        for name in [
            "CLOUDINARY_CLOUD_NAME",
            "CLOUDINARY_API_KEY",
            "CLOUDINARY_API_SECRET",
        ]
    )
    gemini = _present("GEMINI_API_KEY")
    openai = _present("OPENAI_API_KEY")
    tessdata = Path(os.getenv("TESSDATA_PREFIX", "") or ROOT / "vendor" / "tesseract" / "tessdata")
    ocr_language = tessdata / "por.traineddata"
    return {
        "gemini": {
            "configured": gemini,
            "required": ["GEMINI_API_KEY"],
        },
        "openai": {
            "configured": openai,
            "optional": True,
            "required": ["OPENAI_API_KEY"],
        },
        "ocr": {
            "configured": ocr_language.exists(),
            "optional": True,
            "tessdata": str(tessdata),
            "language": "por",
        },
        "document_ai": document_ai_status(),
        "cloudinary": {
            "configured": (cloudinary_url or cloudinary_split) and cloud_name_valid,
            "mode": "CLOUDINARY_URL" if cloudinary_url else "split_vars" if cloudinary_split else "missing",
            "cloud_name_valid": cloud_name_valid,
            "issues": [] if cloud_name_valid else ["CLOUDINARY_CLOUD_NAME deve conter apenas letras, numeros e hifen"],
            "required_one_of": [
                ["CLOUDINARY_URL"],
                ["CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"],
            ],
        },
    }
