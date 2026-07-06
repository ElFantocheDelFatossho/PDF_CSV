from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from .ai_enrich import _client, _mark_model_temporarily_bad, _model_candidates, _short_error
from .banca_patterns import format_banca_pattern_prompt
from .codes import standard_question_code
from .models import QuestionRecord
from .openai_provider import generate_json_from_image, openai_configured, openai_default_model
from .parser import _page_asset_urls, _question_asset_urls
from .taxonomy import TaxonomyCatalog, infer_application_from_path, infer_banca_from_path
from .utils import text_sha1


ROOT = Path(__file__).resolve().parents[2]
LOCAL_TESSDATA_DIR = ROOT / "vendor" / "tesseract" / "tessdata"


AI_EXTRACT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "questoes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "numero_original": {"type": "string"},
                    "texto_complementar_html": {"type": "string"},
                    "enunciado": {"type": "string"},
                    "tem_imagem": {"type": "boolean"},
                    "alternativa_a": {"type": "string"},
                    "alternativa_b": {"type": "string"},
                    "alternativa_c": {"type": "string"},
                    "alternativa_d": {"type": "string"},
                    "alternativa_e": {"type": "string"},
                },
                "required": [
                    "texto_complementar_html",
                    "enunciado",
                    "tem_imagem",
                    "alternativa_a",
                    "alternativa_b",
                    "alternativa_c",
                    "alternativa_d",
                    "alternativa_e",
                ],
            },
        }
    },
    "required": ["questoes"],
}


PROMPT = """
Você é um especialista em extração de dados educacionais. Analise a página da prova anexa.

Contexto:
- Banca: {banca}
- Aplicação/Ano: {aplicacao}
- Página: {pagina}
{banca_pattern}

Sua tarefa:
1. Identificar todas as questões de múltipla escolha presentes na página.
2. Para cada questão, verifique a presença de elementos visuais relevantes para resolver a questão, como gráficos, diagramas, tabelas visuais, mapas, tirinhas, figuras, imagens ou esquemas.
3. Se encontrar elementos visuais relevantes, retorne "tem_imagem": true. Caso contrário, "tem_imagem": false.
4. Extraia o conteúdo seguindo a estrutura abaixo rigorosamente.

Estrutura de retorno:
{{
  "questoes": [
    {{
      "numero_original": "número da questão, se visível",
      "texto_complementar_html": "contexto inicial ou texto-base da questão em HTML simples",
      "enunciado": "o comando ou pergunta da questão",
      "tem_imagem": true,
      "alternativa_a": "texto da alternativa A",
      "alternativa_b": "texto da alternativa B",
      "alternativa_c": "texto da alternativa C",
      "alternativa_d": "texto da alternativa D",
      "alternativa_e": "texto da alternativa E, ou string vazia se não houver"
    }}
  ]
}}

Regras:
- Fórmula química simples, equação química, íons, subscritos, sobrescritos e setas de reação devem virar texto ASCII funcional, não imagem. Exemplo: C2H5OH + H+ -> C2H4 + H2O + H+.
- Notação que pode ser escrita com letras, números e sinais comuns deve ser texto. Reserve imagem para gráfico, mapa, tabela visual, diagrama, tirinha, fotografia, esquema ou figura real.
- Se a página não contiver questões, retorne {{"questoes": []}}.
- Não inclua explicações fora do JSON.
- Não assuma que a prova é ENEM; pode ser qualquer exame, concurso ou vestibular.
- Não force cinco alternativas; se só houver A-D, deixe alternativa_e vazia.
- Siga a ordem física da página: coluna esquerda de cima para baixo e depois coluna direita de cima para baixo.
- Nunca misture enunciado, texto-base, alternativas ou imagem de questões diferentes.
- Se uma alternativa curta for seguida por fonte/citação e um novo comando como "Considere", "Considerando", "A partir", "De acordo" ou "Com base", mantenha só a alternativa; a citação e o comando pertencem à próxima questão.
- Em páginas com duas colunas, não misture texto ou imagem de uma questão com outra. O elemento visual só pertence à questão que está na mesma região/coluna do comando.
- Se houver dúvida sobre o dono do elemento visual, retorne tem_imagem=false; a associação final será feita por coordenadas do PDF.
- Texto impresso comum, alternativa comum, palavra sublinhada, trecho em negrito/itálico ou linha hifenizada por quebra de página não é imagem.
- Marque tem_imagem=true apenas para gráfico, mapa, tabela visual, diagrama, tirinha, fotografia, esquema ou imagem real.
- Se a alternativa for composta por notação simples, escreva em texto ASCII. Se for uma figura/diagrama, descreva-a brevemente.
- Separe texto complementar do enunciado. O enunciado é o comando/pergunta que pede a resposta.
"""


OCR_SUPPORT_PROMPT = """

Texto OCR bruto de apoio:
---
{texto_ocr}
---

Use o texto OCR apenas para preencher lacunas de enunciado, texto-base e alternativas.
Se o OCR conflitar com a imagem, confie na imagem. Mantenha a saida somente em JSON.
"""


def _tesseract_cmd_candidates() -> list[Path]:
    candidates: list[Path] = []
    env_value = os.getenv("TESSERACT_CMD", "").strip()
    if env_value:
        candidates.append(Path(env_value))
    candidates.extend(
        [
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
            Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe",
        ]
    )
    return candidates


def _configure_tesseract(pytesseract_module: Any) -> None:
    for candidate in _tesseract_cmd_candidates():
        if candidate.exists():
            pytesseract_module.pytesseract.tesseract_cmd = str(candidate)
            return


def _ocr_config() -> str:
    if (LOCAL_TESSDATA_DIR / "por.traineddata").exists():
        return f"--tessdata-dir {LOCAL_TESSDATA_DIR}"
    return ""


def extrair_texto_por_ocr(caminho_imagem: Path) -> str:
    try:
        import pytesseract  # type: ignore
        from PIL import Image  # type: ignore
    except ImportError:
        print("OCR apoio: pytesseract/Pillow nao instalado; seguindo sem OCR.", flush=True)
        return ""

    _configure_tesseract(pytesseract)
    try:
        with Image.open(caminho_imagem) as image:
            try:
                return pytesseract.image_to_string(image, lang="por", config=_ocr_config()).strip()
            except Exception as exc:
                print(f"OCR apoio: lang=por falhou ({_short_error(exc)}); tentando padrao.", flush=True)
                return pytesseract.image_to_string(image).strip()
    except Exception as exc:
        print(f"OCR apoio: falhou em {caminho_imagem.name}: {_short_error(exc)}", flush=True)
        return ""


def _with_ocr_support(prompt: str, texto_ocr: str) -> str:
    text = texto_ocr.strip()
    if len(text) > 6000:
        text = text[:6000] + "..."
    return prompt + OCR_SUPPORT_PROMPT.format(texto_ocr=text)


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    value = json.loads(text)
    if isinstance(value, list):
        return {"questoes": value}
    if isinstance(value, dict):
        return value
    raise ValueError("Gemini retornou JSON invalido para extracao.")


def _generate_page_json(image_path: Path, prompt: str, model: str) -> dict[str, Any]:
    from google.genai import types  # type: ignore

    client = _client()
    last_error: Exception | None = None
    image_bytes = image_path.read_bytes()
    for candidate in _model_candidates(model):
        for attempt in range(2):
            try:
                print(f"IA extracao: usando modelo {candidate} em {image_path.name}", flush=True)
                response = client.models.generate_content(
                    model=candidate,
                    contents=[
                        types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0.05,
                        maxOutputTokens=12000,
                        responseMimeType="application/json",
                        responseJsonSchema=AI_EXTRACT_SCHEMA,
                    ),
                )
                return _parse_json(getattr(response, "text", "") or '{"questoes":[]}')
            except Exception as exc:
                last_error = exc
                print(f"IA extracao: modelo {candidate} falhou: {_short_error(exc)}", flush=True)
                _mark_model_temporarily_bad(candidate, exc)
                if "responseJsonSchema" in str(exc):
                    try:
                        response = client.models.generate_content(
                            model=candidate,
                            contents=[
                                types.Part.from_bytes(data=image_bytes, mime_type="image/png"),
                                prompt,
                            ],
                            config=types.GenerateContentConfig(
                                temperature=0.05,
                                maxOutputTokens=12000,
                                responseMimeType="application/json",
                            ),
                        )
                        return _parse_json(getattr(response, "text", "") or '{"questoes":[]}')
                    except Exception as fallback_exc:
                        last_error = fallback_exc
                if attempt == 0:
                    time.sleep(4)
        continue
    assert last_error is not None
    raise last_error


def _provider() -> str:
    provider = os.getenv("AI_PROVIDER", "auto").strip().lower()
    if provider in {"gemini", "openai", "auto"}:
        return provider
    return "auto"


def _generate_page_json_openai(image_path: Path, prompt: str, model: str | None = None) -> dict[str, Any]:
    return generate_json_from_image(
        image_path,
        prompt,
        schema=AI_EXTRACT_SCHEMA,
        schema_name="questoes_extracao",
        model=model or openai_default_model(),
        max_output_tokens=12000,
        temperature=0.05,
    )


def _generate_page_json_any(image_path: Path, prompt: str, gemini_model: str, openai_model: str | None, provider: str) -> dict[str, Any]:
    if provider == "gemini":
        return _generate_page_json(image_path, prompt, gemini_model)
    if provider == "openai":
        return _generate_page_json_openai(image_path, prompt, openai_model)

    last_error: Exception | None = None
    if os.getenv("GEMINI_API_KEY", "").strip():
        try:
            return _generate_page_json(image_path, prompt, gemini_model)
        except Exception as exc:
            last_error = exc
            print(f"IA auto: Gemini falhou; tentando OpenAI. Erro: {_short_error(exc)}", flush=True)
    if openai_configured():
        return _generate_page_json_openai(image_path, prompt, openai_model)
    if last_error:
        raise last_error
    raise RuntimeError("Nenhum provedor de IA configurado. Configure GEMINI_API_KEY ou OPENAI_API_KEY.")


def _alternatives(item: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for letter, key in [
        ("A", "alternativa_a"),
        ("B", "alternativa_b"),
        ("C", "alternativa_c"),
        ("D", "alternativa_d"),
        ("E", "alternativa_e"),
    ]:
        value = str(item.get(key, "") or "").strip()
        if value:
            out[letter] = value
    return out


def _needs_ocr_retry(data: dict[str, Any]) -> bool:
    items = data.get("questoes", [])
    if not isinstance(items, list):
        return True
    if not items:
        return True
    for item in items:
        if not isinstance(item, dict):
            return True
        enunciado = str(item.get("enunciado", "") or "").strip()
        alternatives = _alternatives(item)
        if not enunciado or len(alternatives) < 4:
            return True
    return False


def _status(enunciado: str, alternatives: dict[str, str]) -> str:
    if enunciado.strip() and {"A", "B", "C", "D"}.issubset(alternatives):
        return "auto_valid"
    if enunciado.strip() or alternatives:
        return "needs_review"
    return "invalid"


def extract_questions_with_gemini(
    pdf_path: Path,
    page_images: dict[int, Path],
    page_assets: dict[int, list[str]] | None = None,
    question_assets: dict[int, dict[str, list[str]]] | None = None,
    taxonomy_dir: Path | None = None,
    model: str | None = None,
    provider: str | None = None,
) -> list[QuestionRecord]:
    catalog = TaxonomyCatalog.load(taxonomy_dir)
    banca = infer_banca_from_path(pdf_path, catalog)
    aplicacao = infer_application_from_path(pdf_path)
    provider_name = (provider or _provider()).strip().lower()
    gemini_model = model or os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    openai_model = model if provider_name == "openai" and model else None
    page_assets = page_assets or {}
    questions: list[QuestionRecord] = []

    for page_number in sorted(page_images):
        image_path = page_images[page_number]
        prompt = PROMPT.format(
            banca=banca or "BANCA",
            aplicacao=aplicacao or "",
            pagina=page_number,
            banca_pattern=format_banca_pattern_prompt(banca),
        )
        data = _generate_page_json_any(image_path, prompt, gemini_model, openai_model, provider_name)
        if _needs_ocr_retry(data):
            texto_ocr = extrair_texto_por_ocr(image_path)
            if texto_ocr:
                print(f"OCR apoio: repetindo IA visual em {image_path.name} com texto OCR.", flush=True)
                data = _generate_page_json_any(
                    image_path,
                    _with_ocr_support(prompt, texto_ocr),
                    gemini_model,
                    openai_model,
                    provider_name,
                )
        items = data.get("questoes", [])
        if not isinstance(items, list):
            continue
        for item_index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                continue
            numero = str(item.get("numero_original", "") or "").strip()
            if not numero:
                numero = f"P{page_number:03d}_{item_index:02d}"
            alternatives = _alternatives(item)
            enunciado = str(item.get("enunciado", "") or "").strip()
            tem_imagem = bool(item.get("tem_imagem", False))
            codigo = standard_question_code(numero, banca, aplicacao, row_index=item_index, source=pdf_path)
            question_text = "\n".join(
                [
                    str(item.get("texto_complementar_html", "") or ""),
                    enunciado,
                    " ".join(alternatives.values()),
                ]
            )
            image_urls = _question_asset_urls(question_assets, page_number, numero)
            if not image_urls and tem_imagem:
                image_urls = _page_asset_urls(page_assets, page_number, question_text)
            obs = ["extraido_com_ia"]
            if image_urls:
                obs.append("imagem associada com trava de contexto")
            elif tem_imagem and page_assets.get(page_number):
                obs.append("imagem da pagina bloqueada: sem correspondencia segura")
            chunk_hash = text_sha1(json.dumps(item, ensure_ascii=False, sort_keys=True))
            questions.append(
                QuestionRecord(
                    codigo_questao=codigo,
                    banca=banca,
                    aplicacao=aplicacao,
                    arquivo_origem=str(pdf_path),
                    pagina=page_number,
                    numero_original=numero,
                    texto_complementar=str(item.get("texto_complementar_html", "") or "").strip(),
                    enunciado=enunciado,
                    alternativas=alternatives,
                    tem_imagem=bool(image_urls),
                    imagem_url=image_urls,
                    hash_origem=chunk_hash,
                    status_validacao=_status(enunciado, alternatives),
                    observacoes="; ".join(obs),
                )
            )
    return questions
