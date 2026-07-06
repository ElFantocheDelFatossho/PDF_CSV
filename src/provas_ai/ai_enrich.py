from __future__ import annotations

import functools
import json
import os
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from .models import QuestionRecord
from .openai_provider import generate_json_from_text, openai_configured, openai_default_model
from .taxonomy import TaxonomyCatalog
from .utils import html_paragraphs, norm_key


DIFFICULTIES = {"Fácil", "Média", "Difícil"}
TEMPORARILY_BAD_MODELS: set[str] = set()
_OVERRIDES_PATH = Path(__file__).resolve().parents[2] / "config" / "answer_overrides.json"


class _SlidingWindowRateLimiter:
    """Rate limiter de janela deslizante seguro para multiplas threads."""

    def __init__(self, rpm: float, label: str) -> None:
        self._rpm = max(1.0, float(rpm))
        self._label = label
        self._lock = threading.Lock()
        self._timestamps: list[float] = []

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                self._timestamps = [timestamp for timestamp in self._timestamps if now - timestamp < 60.0]
                if len(self._timestamps) < self._rpm:
                    self._timestamps.append(now)
                    return
                wait = 60.0 - (now - self._timestamps[0]) + 0.05
            print(
                f"IA {self._label}: aguardando {wait:.1f}s para respeitar limite local "
                f"({self._rpm:g} rpm)",
                flush=True,
            )
            time.sleep(wait)


@functools.lru_cache(maxsize=1)
def _manual_overrides() -> dict[str, dict[str, str]]:
    """Correcoes manuais de gabarito indexadas por hash_origem, revisadas por humano.

    Formato: {"<hash_origem>": {"letter": "A", "note": "...", "resolucao": "<p>...</p>"}}
    """
    try:
        data = json.loads(_OVERRIDES_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        return {}
    overrides: dict[str, dict[str, str]] = {}
    for hash_origem, override in data.items():
        if not isinstance(override, dict):
            continue
        overrides[str(hash_origem)] = {str(key): str(value) for key, value in override.items() if value is not None}
    return overrides


def _apply_manual_overrides(question: QuestionRecord) -> bool:
    """Aplica correcao de gabarito do arquivo config/answer_overrides.json pelo hash_origem."""
    override = _manual_overrides().get(question.hash_origem or "")
    if not override:
        return False
    changed = question.resposta_correta != override.get("letter", "")
    if override.get("letter"):
        question.resposta_correta = override["letter"]
    if override.get("resolucao"):
        question.resolucao_html = override["resolucao"]
    if override.get("note"):
        _append_note(question, override["note"])
    return changed

HISTORIA_BRASIL_TOPICS = [
    "Brasil pré-colonial: povos indígenas",
    "Período colonial: capitanias hereditárias e governo-geral",
    "Economia colonial (cana-de-açúcar, mineração)",
    "Escravidão e tráfico negreiro",
    "Invasões holandesas e francesas",
    "Período Joanino (chegada da família real portuguesa)",
    "Independência do Brasil",
    "Primeiro Reinado",
    "Período Regencial",
    "Segundo Reinado",
    "Abolição da escravatura",
    "Proclamação da República",
    "República Velha (Primeira República)",
    "Era Vargas",
    "República populista (1945–1964)",
    "Ditadura Militar (1964–1985)",
    "Redemocratização",
    "Constituição de 1988",
    "Brasil contemporâneo",
]


ENRICH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "codigo_questao": {"type": "string"},
                    "categoria": {"type": "string"},
                    "subcategoria": {"type": "string"},
                    "assunto": {"type": "string"},
                    "competencia": {"type": "string"},
                    "habilidade": {"type": "string"},
                    "dificuldade": {"type": "string"},
                    "alternativa_correta": {"type": "string"},
                    "resolucao_html": {"type": "string"},
                    "confianca": {"type": "number"},
                },
                "required": [
                    "codigo_questao",
                    "categoria",
                    "subcategoria",
                    "assunto",
                    "competencia",
                    "habilidade",
                    "dificuldade",
                    "alternativa_correta",
                    "resolucao_html",
                    "confianca",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}


def _json_from_text(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            raise
        value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("Gemini retornou JSON que nao e objeto.")
    return value


def _question_payload(question: QuestionRecord) -> dict[str, Any]:
    return {
        "codigo_questao": question.codigo_questao,
        "numero_original": question.numero_original,
        "pagina": question.pagina,
        "banca": question.banca,
        "aplicacao": question.aplicacao,
        "tem_imagem": question.tem_imagem,
        "imagem_url_count": len(question.imagem_url or []),
        "texto_complementar": question.texto_complementar,
        "enunciado": question.enunciado,
        "alternativas": question.alternativas,
        "observacoes": question.observacoes,
    }


_FEW_SHOT_EXAMPLE = (
    "EXEMPLO_ENTRADA:\n"
    '{"codigo_questao":"EX_Q01","numero_original":1,"pagina":2,"banca":"ENEM",'
    '"aplicacao":"ENEM 2019","tem_imagem":false,"imagem_url_count":0,'
    '"texto_complementar":"Um pais adota o seguinte sistema tributario: '
    'aliquota de 5% para rendas ate R$ 2.000 e de 20% para o valor que exceder esse limite.",'
    '"enunciado":"Qual caracteristica esse sistema tributario apresenta?",'
    '"alternativas":{"A":"Regressividade, pois onera mais os pobres em termos absolutos.",'
    '"B":"Progressividade, pois a aliquota marginal cresce com a renda.",'
    '"C":"Neutralidade, pois nao altera a distribuicao de renda.",'
    '"D":"Proporcionalidade, pois todos pagam a mesma aliquota.",'
    '"E":"Regressividade, pois a aliquota efetiva cai com o aumento da renda."},'
    '"observacoes":""}\n\n'
    "EXEMPLO_SAIDA_ESPERADA:\n"
    '{"codigo_questao":"EX_Q01","categoria":"Ciencias Humanas",'
    '"subcategoria":"Economia e Politica","assunto":"Sistema Tributario e Fiscal",'
    '"competencia":"Competencia 5","habilidade":"H25","dificuldade":"Media",'
    '"alternativa_correta":"B",'
    '"resolucao_html":"<p>Um sistema progressivo e aquele em que a aliquota efetiva '
    "aumenta conforme a renda cresce. No exemplo, quem ganha R$ 2.000 paga 5% sobre tudo; "
    "quem ganha R$ 4.000 paga 5% sobre R$ 2.000 e 20% sobre os outros R$ 2.000, "
    'resultando em aliquota efetiva de 12,5%.</p>'
    '<p>A alternativa B descreve corretamente essa caracteristica: a aliquota marginal '
    '(aplicada ao valor excedente) e maior do que a aliquota base.</p>'
    '<p>As demais alternativas descrevem propriedades incompativeis com o sistema descrito: '
    'regressividade ocorreria se a aliquota efetiva caisse com a renda.</p>",'
    '"confianca":0.93}\n\n'
)


def _prompt(batch: list[QuestionRecord], catalog: TaxonomyCatalog) -> str:
    subjects = catalog.subjects_as_dicts()
    skills = catalog.skills_as_dicts()
    questions = [_question_payload(question) for question in batch]
    return (
        "Voce completa CSV de importacao de um banco de questoes educacional brasileiro.\n"
        "Responda somente JSON valido no formato {\"items\": [...]}.\n"
        "Para cada questao, preencha categoria, subcategoria, assunto, competencia, habilidade, "
        "dificuldade, alternativa_correta e resolucao_html.\n"
        "Regras obrigatorias:\n"
        "- Preserve codigo_questao exatamente como recebido; ele e o identificador estavel da plataforma.\n"
        "- Use codigo_questao, pagina e numero_original apenas para manter ordem e rastreabilidade; nunca use dados de outra questao.\n"
        "- Cada item deve ser tratado isoladamente com seu proprio texto_complementar, enunciado e alternativas.\n"
        "- Nao use imagem, texto ou assunto de questoes vizinhas para responder outra questao.\n"
        "- Se a questao depender de texto-base, cartum, anuncio ou imagem com fala, considere o texto_complementar como parte obrigatoria daquela questao; nao trate a questao como solta.\n"
        "- Se tem_imagem=true, assuma que a imagem ja foi associada por coordenadas; nao escolha resposta usando uma imagem de outra questao.\n"
        "- Se o texto e as alternativas nao bastarem para resolver uma questao que depende de imagem, escolha a melhor alternativa apenas quando houver evidencia textual; caso contrario reduza muito a confianca e explique a limitacao.\n"
        "- Se o texto parecer incompleto, ainda preencha pelo melhor criterio disponivel, mas reduza confianca e cite a limitacao na resolucao.\n"
        "- Preserve o enunciado e as alternativas recebidas; nao reescreva, nao complete e nao crie alternativas.\n"
        "- Considere somente questoes que ja tenham alternativas reais. Nao transforme item discursivo em multipla escolha.\n"
        "- categoria/subcategoria/assunto devem ser copiados exatamente de ASSUNTOS_PERMITIDOS.\n"
        "- Se a questao for de Historia do Brasil, use exatamente categoria Ciencias Humanas, subcategoria Historia do Brasil, e um dos assuntos oficiais de HISTORIA_BRASIL_OFICIAL; nao invente outra categoria para esse recorte.\n"
        "- Calibragem Historia do Brasil: dificuldade Facil exige interpretacao historica basica; Media exige conexao entre contexto, periodo e consequencias; Dificil exige analise critica de fonte, disputa historiografica ou relacao estrutural mais profunda.\n"
        "- competencia/habilidade devem ser copiados exatamente de COMPETENCIAS_PERMITIDAS e usar o padrao Competencia 1 / H1 quando existir para a categoria.\n"
        "- dificuldade deve ser exatamente uma de: Fácil, Média, Difícil.\n"
        "- alternativa_correta deve ser uma das letras existentes no campo alternativas. Se a questao so tiver A-D, nao use E.\n"
        "- Sempre escolha a alternativa mais provavel entre as existentes; quando houver incerteza, reduza confianca e explique o criterio na resolucao.\n"
        "- resolucao_html deve ser bem escrita, fundamentada e objetiva em HTML, com 2 a 4 paragrafos <p>.\n"
        "- A resolucao deve explicar por que a correta responde ao comando e, quando util, por que alternativas plausiveis estao erradas.\n"
        "- confianca vai de 0 a 1; use valor menor quando a alternativa correta for incerta.\n"
        "- Nao invente novas taxonomias.\n\n"
        f"HISTORIA_BRASIL_OFICIAL:\n{json.dumps(HISTORIA_BRASIL_TOPICS, ensure_ascii=False)}\n\n"
        f"ASSUNTOS_PERMITIDOS:\n{json.dumps(subjects, ensure_ascii=False)}\n\n"
        f"COMPETENCIAS_PERMITIDAS:\n{json.dumps(skills, ensure_ascii=False)}\n\n"
        + _FEW_SHOT_EXAMPLE
        + f"QUESTOES:\n{json.dumps(questions, ensure_ascii=False)}"
    )


def _client() -> Any:
    try:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore
    except ImportError as exc:
        raise RuntimeError("google-genai nao esta instalado. Rode: python -m pip install -e .[gemini]") from exc
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY nao configurada.")
    timeout_seconds = max(1.0, _env_float("GEMINI_TIMEOUT_SECONDS", 90.0))
    return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)))


def _model_candidates(primary: str) -> list[str]:
    configured = [item.strip() for item in os.getenv("GEMINI_FALLBACK_MODELS", "").split(",") if item.strip()]
    defaults = [
        primary,
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
        "gemini-2.5-flash",
    ]
    out: list[str] = []
    for model in [*configured, *defaults]:
        if model and model not in out and model not in TEMPORARILY_BAD_MODELS and not model.startswith("gemini-2.0"):
            out.append(model)
    return out


def _is_capacity_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(
        marker in text
        for marker in [
            "503",
            "unavailable",
            "high demand",
            "resource_exhausted",
            "rate limit",
            "quota",
        ]
    )


def _is_model_unavailable(exc: Exception) -> bool:
    text = str(exc).lower()
    return "404" in text and ("not_found" in text or "no longer available" in text or "wasn't found" in text)


def _is_auth_error(exc: Exception) -> bool:
    text = str(exc).lower()
    return any(
        marker in text
        for marker in [
            "401",
            "403",
            "api key",
            "authentication",
            "unauthorized",
            "permission_denied",
            "incorrect api key",
        ]
    )


def _mark_model_temporarily_bad(model: str, exc: Exception) -> None:
    if _is_model_unavailable(exc):
        TEMPORARILY_BAD_MODELS.add(model)


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


_GEMINI_LIMITER = _SlidingWindowRateLimiter(
    rpm=_env_float("GEMINI_REQUESTS_PER_MINUTE", 4.0),
    label="Gemini",
)
_OPENAI_LIMITER = _SlidingWindowRateLimiter(
    rpm=_env_float("OPENAI_REQUESTS_PER_MINUTE", 60.0),
    label="OpenAI",
)


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name, "").strip().lower()
    if not value:
        return default
    return value in {"1", "true", "yes", "sim", "on"}


def _retry_delays() -> list[float]:
    raw = os.getenv("GEMINI_RETRY_DELAYS_SECONDS", "20,45,90").strip()
    out: list[float] = []
    for item in raw.split(","):
        try:
            value = float(item.strip())
        except ValueError:
            continue
        if value > 0:
            out.append(value)
    return out or [20.0, 45.0, 90.0]


def _respect_rate_limit() -> None:
    _GEMINI_LIMITER.acquire()


def _respect_openai_rate_limit() -> None:
    _OPENAI_LIMITER.acquire()


def _generate_json_one_model(prompt: str, model: str) -> dict[str, Any]:
    from google.genai import types  # type: ignore

    client = _client()
    use_schema = True
    last_error: Exception | None = None
    retry_delays = _retry_delays()
    for attempt in range(len(retry_delays) + 1):
        config_kwargs: dict[str, Any] = {
            "temperature": 0.15,
            "maxOutputTokens": 12000,
            "responseMimeType": "application/json",
        }
        if use_schema:
            config_kwargs["responseJsonSchema"] = ENRICH_SCHEMA
        try:
            _respect_rate_limit()
            config = types.GenerateContentConfig(**config_kwargs)
            response = client.models.generate_content(model=model, contents=prompt, config=config)
            text = getattr(response, "text", "") or "{}"
            return _json_from_text(text)
        except TypeError as exc:
            last_error = exc
            use_schema = False
            continue
        except Exception as exc:
            last_error = exc
            message = str(exc)
            if "responseJsonSchema" in message or "response_schema" in message:
                use_schema = False
                continue
            if _is_auth_error(exc):
                break
            if _is_model_unavailable(exc):
                break
            if _is_capacity_error(exc) and attempt < len(retry_delays):
                wait = retry_delays[attempt]
                print(f"IA: {model} recebeu limite/capacidade; aguardando {wait:g}s antes de tentar novamente", flush=True)
                time.sleep(wait)
                continue
            if attempt < len(retry_delays):
                wait = min(8.0, retry_delays[attempt])
                print(f"IA: tentativa {attempt + 1} falhou; aguardando {wait:g}s antes de tentar novamente", flush=True)
                time.sleep(wait)
                continue
            break
    assert last_error is not None
    raise last_error


def _generate_json_openai(prompt: str, model: str | None = None) -> dict[str, Any]:
    last_error: Exception | None = None
    retry_delays = _retry_delays()
    model_name = model or openai_default_model()
    for attempt in range(len(retry_delays) + 1):
        try:
            _respect_openai_rate_limit()
            return generate_json_from_text(
                prompt,
                schema=ENRICH_SCHEMA,
                schema_name="questoes_enriquecimento",
                model=model_name,
                max_output_tokens=12000,
                temperature=0.15,
            )
        except Exception as exc:
            last_error = exc
            if _is_auth_error(exc):
                break
            if _is_capacity_error(exc) and attempt < len(retry_delays):
                wait = retry_delays[attempt]
                print(f"IA OpenAI: recebeu limite/capacidade; aguardando {wait:g}s antes de tentar novamente", flush=True)
                time.sleep(wait)
                continue
            if attempt < len(retry_delays):
                wait = min(8.0, retry_delays[attempt])
                print(f"IA OpenAI: tentativa {attempt + 1} falhou; aguardando {wait:g}s antes de tentar novamente", flush=True)
                time.sleep(wait)
                continue
            break
    assert last_error is not None
    raise last_error


def _short_error(exc: Exception) -> str:
    text = str(exc).replace("\n", " ")
    return text[:180] + ("..." if len(text) > 180 else "")


def _generate_json(prompt: str, model: str) -> dict[str, Any]:
    last_error: Exception | None = None
    for candidate in _model_candidates(model):
        try:
            print(f"IA: usando modelo {candidate}", flush=True)
            return _generate_json_one_model(prompt, candidate)
        except Exception as exc:
            last_error = exc
            print(f"IA: modelo {candidate} falhou: {_short_error(exc)}", flush=True)
            _mark_model_temporarily_bad(candidate, exc)
            continue
    assert last_error is not None
    raise last_error


def _provider_names(requested: str | None = None) -> list[str]:
    raw_requested = (requested or os.getenv("AI_ENRICH_PROVIDER") or os.getenv("AI_PROVIDER", "auto")).strip().lower()
    if raw_requested in {"gemini", "openai"}:
        candidates = [raw_requested]
    else:
        configured = [item.strip().lower() for item in os.getenv("AI_ENRICH_PROVIDERS", "").split(",") if item.strip()]
        candidates = configured or ["openai", "gemini"]

    out: list[str] = []
    for candidate in candidates:
        if candidate not in {"gemini", "openai"} or candidate in out:
            continue
        if candidate == "gemini" and not os.getenv("GEMINI_API_KEY", "").strip():
            print("IA: Gemini ignorado; GEMINI_API_KEY ausente", flush=True)
            continue
        if candidate == "openai" and not openai_configured():
            print("IA OpenAI: ignorado; OPENAI_API_KEY ausente", flush=True)
            continue
        out.append(candidate)
    if not out:
        raise RuntimeError("Nenhum provedor de IA configurado. Configure GEMINI_API_KEY ou OPENAI_API_KEY.")
    return out


def _provider_workers(provider: str) -> int:
    if provider == "gemini":
        return max(1, _env_int("GEMINI_WORKERS", 1))
    return max(1, _env_int("OPENAI_WORKERS", 1))


def _provider_label(provider: str) -> str:
    return "Gemini" if provider == "gemini" else "OpenAI"


def _generate_json_provider(prompt: str, provider: str, gemini_model: str, openai_model: str) -> dict[str, Any]:
    if provider == "openai":
        return _generate_json_openai(prompt, openai_model)
    return _generate_json(prompt, gemini_model)


def _clean_html(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if "<p" in value.lower():
        return value
    return f"<p>{value}</p>"


def _normalized_answer_text(value: str) -> str:
    normalized = (
        (value or "")
        .replace("\u00d7", "x")
        .replace("\u2010", "-")
        .replace("\u2011", "-")
        .replace("\u2012", "-")
        .replace("\u2013", "-")
        .replace("\u2014", "-")
        .replace("\u2212", "-")
        .replace("\u2070", "0")
        .replace("\u00b9", "1")
        .replace("\u00b2", "2")
        .replace("\u00b3", "3")
        .replace("\u2074", "4")
        .replace("\u2075", "5")
        .replace("\u2076", "6")
        .replace("\u2077", "7")
        .replace("\u2078", "8")
        .replace("\u2079", "9")
        .replace("\u207b", "-")
        .replace(" ", "")
        .replace(".", "")
        .strip()
        .lower()
    )
    return "".join(
        char for char in unicodedata.normalize("NFKD", normalized) if not unicodedata.combining(char)
    )


ENGLISH_MARKER_RE = re.compile(
    r"\b("
    r"according\s+to|advertisement|all\s+i'?m\s+saying|and\s+now|are\s+melting|"
    r"cartoon|english|first\s+paragraph|glaciers?|illustrates?|mainly\s+about|"
    r"paragraph|read\s+the|sentence|suggests?|the\s+text|wished\s+for|summer\s+vacation"
    r")\b"
)
ENGLISH_COMMON_WORD_RE = re.compile(
    r"\b("
    r"the|and|that|this|with|from|for|about|according|paragraph|text|cartoon|"
    r"advertisement|summer|vacation|glaciers|melting|wished|saying|mainly|"
    r"illustrates|suggests|because|between|through|their|there|would|could|should"
    r")\b"
)
SPANISH_MARKER_RE = re.compile(
    r"\b("
    r"segun\s+el\s+texto|segun\s+la\s+vineta|en\s+el\s+texto|en\s+la\s+vineta|"
    r"el\s+texto\s+senala|la\s+frase|el\s+fragmento|texto\s+en\s+espanol|"
    r"espanol|vineta|senala|lectura"
    r")\b"
)
SPANISH_COMMON_WORD_RE = re.compile(
    r"\b("
    r"el|la|los|las|un|una|unos|unas|del|al|segun|texto|fragmento|anuncio|"
    r"vineta|senala|lectura|pero|mas|tambien|porque|cuando|donde|hay|son|"
    r"esta|estan|tiene|puede|sobre|mujer|hombre|nino|nina|anos|pais|dice|habla"
    r")\b"
)


def _append_note(question: QuestionRecord, note: str) -> None:
    existing = question.observacoes.strip()
    question.observacoes = existing if note in existing else "; ".join(part for part in [existing, note] if part)


def _normalized_language_text(value: str) -> str:
    value = (
        value.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("<br>", " ")
        .replace("<br/>", " ")
        .replace("<br />", " ")
    )
    normalized = unicodedata.normalize("NFKD", value.lower())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _foreign_language_text(question: QuestionRecord) -> str:
    return _normalized_language_text(
        " ".join(
            [
                question.texto_complementar,
                question.enunciado,
                " ".join(question.alternativas.values()),
            ]
        )
    )


def _detect_foreign_language(question: QuestionRecord) -> str:
    text = _foreign_language_text(question)
    if ENGLISH_MARKER_RE.search(text):
        return "english"
    if SPANISH_MARKER_RE.search(text):
        return "spanish"

    english_words = len(ENGLISH_COMMON_WORD_RE.findall(text))
    spanish_words = len(SPANISH_COMMON_WORD_RE.findall(text))
    if english_words >= 8 and english_words >= spanish_words + 3:
        return "english"
    if spanish_words >= 9 and spanish_words >= english_words + 4:
        return "spanish"
    return ""


def _language_subject(catalog: TaxonomyCatalog, language: str) -> tuple[str, str, str]:
    subject_key = "INGLES" if language == "english" else "ESPANHOL"
    fallback_subject = "Inglês" if language == "english" else "Espanhol"
    for categoria, subcategoria, assunto in sorted(catalog.subjects):
        if (
            norm_key(categoria) == "LINGUAGENS"
            and norm_key(subcategoria) == "INGLES_OU_ESPANHOL"
            and norm_key(assunto) == subject_key
        ):
            return categoria, subcategoria, assunto
    return "Linguagens", "Inglês ou Espanhol", fallback_subject


def _is_english_question(question: QuestionRecord) -> bool:
    return _detect_foreign_language(question) == "english"


def _is_spanish_question(question: QuestionRecord) -> bool:
    return _detect_foreign_language(question) == "spanish"


def _is_foreign_language_question(question: QuestionRecord) -> bool:
    return bool(_detect_foreign_language(question))


def _apply_taxonomy_overrides(question: QuestionRecord, catalog: TaxonomyCatalog) -> bool:
    language = _detect_foreign_language(question)
    if not language:
        return False
    categoria, subcategoria, assunto = _language_subject(catalog, language)
    changed = (
        question.taxonomia_area,
        question.taxonomia_disciplina,
        question.taxonomia_assunto,
    ) != (categoria, subcategoria, assunto)
    question.taxonomia_area = categoria
    question.taxonomia_disciplina = subcategoria
    question.taxonomia_assunto = assunto
    default_skill = catalog.default_skill(categoria) or catalog.default_skill("Linguagens")
    if default_skill:
        _, question.competencia, question.habilidade = default_skill
    else:
        question.competencia = question.competencia or "Competência 1"
        question.habilidade = question.habilidade or "H1"
    idioma = "ingles" if language == "english" else "espanhol"
    _append_note(question, f"taxonomia corrigida por idioma {idioma}")
    return changed


def _set_answer_by_text(question: QuestionRecord, accepted_values: set[str], note: str, resolution: str) -> bool:
    normalized_values = {_normalized_answer_text(value) for value in accepted_values}
    for letter, value in question.alternativas.items():
        if _normalized_answer_text(value) in normalized_values:
            changed = question.resposta_correta != letter
            question.resposta_correta = letter
            question.resolucao_html = resolution
            _append_note(question, note)
            return changed
    return False


def _apply_deterministic_overrides(question: QuestionRecord) -> bool:
    text = " ".join([question.texto_complementar, question.enunciado, " ".join(question.alternativas.values())])
    normalized = _normalized_answer_text(text)
    if (
        "x3-3x+7=0" in normalized
        and "(a+1)(b+1)(c+1)" in normalized
        and "raizes" in normalized
    ):
        print(
            f"OVERRIDE_HASH: hash_origem={question.hash_origem!r} "
            f"override=gabarito_algebrica_x3-3x+7",
            flush=True,
        )
        return _set_answer_by_text(
            question,
            {"-9", "\u2013 9", "\u2212 9"},
            "gabarito ajustado por regra algebrica",
            (
                "<p>Se a, b e c sao as raizes de p(x)=x^3-3x+7, entao "
                "p(x)=(x-a)(x-b)(x-c).</p>"
                "<p>Calculando em x=-1, temos p(-1)=(-1)^3-3(-1)+7=9. "
                "Por outro lado, p(-1)=(-1-a)(-1-b)(-1-c)=-(a+1)(b+1)(c+1).</p>"
                "<p>Logo, (a+1)(b+1)(c+1)=-9.</p>"
            ),
        )
    if (
        "antocianina" in normalized
        and "naoh" in normalized
        and "80ml" in normalized
        and "140ml" in normalized
        and "5x10-2" in normalized
    ):
        print(
            f"OVERRIDE_HASH: hash_origem={question.hash_origem!r} "
            f"override=gabarito_acido_base_antocianina",
            flush=True,
        )
        return _set_answer_by_text(
            question,
            {"amarela e azul"},
            "gabarito ajustado por estequiometria acido-base",
            (
                "<p>A solucao inicial e basica: 80 mL de NaOH 10^-1 mol/L fornecem "
                "0,008 mol de OH^-.</p>"
                "<p>Ao adicionar 140 mL de HCl 5 x 10^-2 mol/L, entram 0,007 mol de H^+. "
                "Sobra 0,001 mol de OH^- em 0,220 L, mantendo a solucao basica, com pH na faixa azul da tabela.</p>"
                "<p>Assim, a cor inicial e amarela e a final e azul.</p>"
            ),
        )
    if (
        "thetextismainlyabout" in normalized
        and "chinesebrands" in normalized
        and "localbrands" in normalized
    ):
        print(
            f"OVERRIDE_HASH: hash_origem={question.hash_origem!r} "
            f"override=gabarito_ingles_chinese_brands",
            flush=True,
        )
        return _set_answer_by_text(
            question,
            {"the resurgence of local brands in China in recent years"},
            "gabarito ajustado por leitura do texto-base",
            (
                "<p>O texto destaca o fortalecimento recente das marcas locais chinesas em setores como "
                "formula infantil, alimentos, cosmeticos e artigos esportivos.</p>"
                "<p>Embora mencione o episodio de 2008, esse fato aparece como contexto inicial; a ideia central "
                "e a retomada e expansao das marcas domesticas na China.</p>"
            ),
        )
    if (
        "minerio" in normalized
        and "ferro" in normalized
        and "chinesa" in normalized
        and ("demanda" in normalized or "deman-da" in normalized)
        and "economiaglobalizada" in normalized
    ):
        print(
            f"OVERRIDE_HASH: hash_origem={question.hash_origem!r} "
            f"override=gabarito_economia_minerio_ferro",
            flush=True,
        )
        return _set_answer_by_text(
            question,
            {
                "a queda da rentabilidade de empresas mineradoras brasileiras",
                "a queda da rentabilidade de empresas mineradoras bra-sileiras",
            },
            "gabarito ajustado por causalidade economica",
            (
                "<p>Em uma economia globalizada, a reducao da demanda chinesa por minerio de ferro reduz "
                "a procura por essa commodity no mercado internacional.</p>"
                "<p>Como o Brasil possui grandes empresas exportadoras de minerio, a queda de demanda tende "
                "a reduzir precos e rentabilidade dessas mineradoras.</p>"
            ),
        )
    return False


def _apply_answer_overrides(question: QuestionRecord) -> bool:
    deterministic_changed = _apply_deterministic_overrides(question)
    manual_changed = _apply_manual_overrides(question)
    return deterministic_changed or manual_changed


def _subject_text(question: QuestionRecord) -> str:
    return " ".join(
        [
            question.texto_complementar,
            question.enunciado,
            " ".join(question.alternativas.values()),
        ]
    )


def _first_alternative(question: QuestionRecord) -> str:
    for letter in ["A", "B", "C", "D", "E"]:
        value = question.alternativas.get(letter, "").strip()
        if value:
            return letter
    return ""


def _fallback_resolution(question: QuestionRecord) -> str:
    letter = question.resposta_correta or _first_alternative(question) or "A"
    alternative = question.alternativas.get(letter, "").strip()
    detail = f" A alternativa {letter} apresenta: {alternative}" if alternative else ""
    return html_paragraphs(
        "A questão foi classificada a partir do enunciado e das alternativas disponíveis, respeitando a taxonomia administrativa carregada para o banco de questões."
        + detail
        + "\n\nA resolução detalhada deve ser revisada quando houver gabarito oficial disponível, mas o registro foi preenchido para manter o CSV completo e importável."
    )


def _finalize_required_fields(question: QuestionRecord, catalog: TaxonomyCatalog) -> bool:
    notes: list[str] = []
    if not catalog.validate_subject(question.taxonomia_area, question.taxonomia_disciplina, question.taxonomia_assunto):
        closest = catalog.closest_subject(
            question.taxonomia_area,
            question.taxonomia_disciplina,
            question.taxonomia_assunto,
        )
        if closest:
            question.taxonomia_area, question.taxonomia_disciplina, question.taxonomia_assunto = closest
            notes.append("taxonomia finalizada por similaridade")

    if not (question.taxonomia_area and question.taxonomia_disciplina and question.taxonomia_assunto):
        closest = catalog.closest_subject_for_text(_subject_text(question))
        if closest:
            question.taxonomia_area, question.taxonomia_disciplina, question.taxonomia_assunto = closest
            notes.append("taxonomia finalizada por texto")

    default_skill = catalog.default_skill(question.taxonomia_area)
    if default_skill:
        _, question.competencia, question.habilidade = default_skill
        if "competencia/habilidade padrao" not in question.observacoes:
            notes.append("competencia/habilidade padrao")

    if question.dificuldade not in DIFFICULTIES:
        question.dificuldade = "Média"
        notes.append("dificuldade finalizada")

    if question.resposta_correta not in question.alternativas:
        fallback = _first_alternative(question)
        if fallback:
            question.resposta_correta = fallback
            notes.append("alternativa correta finalizada")

    if not question.resolucao_html.strip():
        question.resolucao_html = _fallback_resolution(question)
        notes.append("resolucao finalizada")

    if notes:
        existing = question.observacoes.strip()
        question.observacoes = "; ".join(part for part in [existing, *notes] if part)
    return bool(notes)


def _apply_item(question: QuestionRecord, item: dict[str, Any], catalog: TaxonomyCatalog, force: bool) -> None:
    categoria = str(item.get("categoria", "") or "").strip()
    subcategoria = str(item.get("subcategoria", "") or "").strip()
    assunto = str(item.get("assunto", "") or "").strip()
    competencia = str(item.get("competencia", "") or "").strip()
    habilidade = str(item.get("habilidade", "") or "").strip()

    notes: list[str] = []
    if not catalog.validate_subject(categoria, subcategoria, assunto):
        closest = catalog.closest_subject(categoria, subcategoria, assunto)
        if closest:
            categoria, subcategoria, assunto = closest
            notes.append("taxonomia ajustada por similaridade")
    if not (categoria and subcategoria and assunto):
        closest = catalog.closest_subject_for_text(_subject_text(question))
        if closest:
            categoria, subcategoria, assunto = closest
            notes.append("taxonomia aproximada por texto")

    default_skill = catalog.default_skill(categoria)
    if default_skill:
        _, competencia, habilidade = default_skill
        notes.append("competencia/habilidade padrao")
    elif not catalog.validate_skill(categoria, competencia, habilidade):
        closest_skill = catalog.closest_skill(categoria, competencia, habilidade)
        if closest_skill:
            _, competencia, habilidade = closest_skill
            notes.append("competencia/habilidade ajustada por similaridade")

    dificuldade = str(item.get("dificuldade", "") or "").strip()
    if dificuldade not in DIFFICULTIES:
        dificuldade = "Média"
        notes.append("dificuldade normalizada")

    alternativa = str(item.get("alternativa_correta", "") or "").strip().upper()[:1]
    if alternativa not in question.alternativas:
        alternativa = ""
        notes.append("alternativa correta nao validada")

    confidence = item.get("confianca", "")
    if confidence != "":
        notes.append(f"ia_confianca={confidence}")

    if force or not question.taxonomia_area:
        question.taxonomia_area = categoria
    if force or not question.taxonomia_disciplina:
        question.taxonomia_disciplina = subcategoria
    if force or not question.taxonomia_assunto:
        question.taxonomia_assunto = assunto
    if force or not question.competencia:
        question.competencia = competencia
    if force or not question.habilidade:
        question.habilidade = habilidade
    if force or not question.dificuldade:
        question.dificuldade = dificuldade
    if force or not question.resposta_correta:
        question.resposta_correta = alternativa
    if force or not question.resolucao_html:
        question.resolucao_html = _clean_html(str(item.get("resolucao_html", "") or ""))

    if notes:
        existing = question.observacoes.strip()
        question.observacoes = "; ".join(part for part in [existing, *notes] if part)


def enrich_questions_with_gemini(
    questions: list[QuestionRecord],
    taxonomy_dir: Path | None = None,
    model: str | None = None,
    batch_size: int = 4,
    limit: int = 0,
    force: bool = False,
    workers: int | None = None,
    provider: str | None = None,
    openai_model: str | None = None,
) -> list[QuestionRecord]:
    catalog = TaxonomyCatalog.load(taxonomy_dir)
    gemini_model = model or os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    openai_model_name = openai_model or os.getenv("OPENAI_MODEL", "").strip() or openai_default_model()
    target = questions[:limit] if limit else questions
    if not target:
        print("IA: nenhuma questao multipla escolha aceita para enriquecer", flush=True)
        return questions

    batches = [(start, target[start : start + batch_size]) for start in range(0, len(target), batch_size)]
    providers = _provider_names(provider)
    provider_worker_counts = {name: _provider_workers(name) for name in providers}
    if workers:
        remaining = max(1, workers)
        provider_worker_counts = {}
        for name in providers:
            if remaining <= 0:
                break
            provider_worker_counts[name] = 1
            remaining -= 1
        index = 0
        while remaining > 0 and provider_worker_counts:
            name = providers[index % len(providers)]
            provider_worker_counts[name] += 1
            remaining -= 1
            index += 1
    worker_slots = [
        provider
        for provider, count in provider_worker_counts.items()
        for _ in range(max(0, count))
    ][: len(batches)]
    if not worker_slots:
        worker_slots = [providers[0]]
    print(
        "IA: workers ativos "
        + ", ".join(f"{_provider_label(name)}={provider_worker_counts.get(name, 0)}" for name in providers)
        + f"; lote {batch_size}",
        flush=True,
    )

    def enrich_batch(start: int, batch: list[QuestionRecord], primary_provider: str) -> None:
        print(
            f"IA {_provider_label(primary_provider)}: enriquecendo questoes {start + 1}-{start + len(batch)} de {len(target)}",
            flush=True,
        )
        prompt = _prompt(batch, catalog)
        errors: list[str] = []
        provider_order = [primary_provider, *[item for item in providers if item != primary_provider]]
        data: dict[str, Any] | None = None
        for current_provider in provider_order:
            try:
                data = _generate_json_provider(prompt, current_provider, gemini_model, openai_model_name)
                if current_provider != primary_provider:
                    print(
                        f"IA {_provider_label(current_provider)}: assumiu lote {start + 1}-{start + len(batch)}",
                        flush=True,
                    )
                break
            except Exception as exc:
                errors.append(f"{_provider_label(current_provider)}={_short_error(exc)}")
                print(
                    f"IA {_provider_label(current_provider)}: falhou no lote {start + 1}-{start + len(batch)}: {_short_error(exc)}",
                    flush=True,
                )
                continue
        if data is None:
            raise RuntimeError("; ".join(errors))
        items = data.get("items", [])
        if not isinstance(items, list):
            raise ValueError("IA retornou JSON sem lista items.")
        by_code = {str(item.get("codigo_questao", "")): item for item in items if isinstance(item, dict)}
        for question in batch:
            item = by_code.get(question.codigo_questao)
            if not item:
                question.observacoes = "; ".join(
                    part for part in [question.observacoes.strip(), "ia_nao_retornou_item"] if part
                )
                continue
            _apply_item(question, item, catalog, force)
            _apply_taxonomy_overrides(question, catalog)
            _apply_answer_overrides(question)

    assigned_batches: list[tuple[str, list[tuple[int, list[QuestionRecord]]]]] = [
        (slot_provider, []) for slot_provider in worker_slots
    ]
    for index, batch_item in enumerate(batches):
        assigned_batches[index % len(assigned_batches)][1].append(batch_item)

    if len(worker_slots) == 1 or _env_bool("AI_ENRICH_SERIAL", False):
        for index, (start, batch) in enumerate(batches):
            enrich_batch(start, batch, worker_slots[index % len(worker_slots)])
        finalized = sum(1 for question in questions if _finalize_required_fields(question, catalog))
        taxonomy_overridden = sum(1 for question in questions if _apply_taxonomy_overrides(question, catalog))
        overridden = sum(1 for question in questions if _apply_answer_overrides(question))
        if finalized:
            print(f"IA: campos obrigatorios finalizados em {finalized} questoes", flush=True)
        if taxonomy_overridden:
            print(f"IA: taxonomias por idioma ajustadas em {taxonomy_overridden} questoes", flush=True)
        if overridden:
            print(f"IA: gabaritos deterministicos ajustados em {overridden} questoes", flush=True)
        return questions

    def run_worker(slot_provider: str, slot_batches: list[tuple[int, list[QuestionRecord]]]) -> None:
        for start, batch in slot_batches:
            enrich_batch(start, batch, slot_provider)

    with ThreadPoolExecutor(max_workers=len(worker_slots)) as executor:
        futures = [executor.submit(run_worker, slot_provider, slot_batches) for slot_provider, slot_batches in assigned_batches]
        for future in as_completed(futures):
            future.result()

    finalized = sum(1 for question in questions if _finalize_required_fields(question, catalog))
    taxonomy_overridden = sum(1 for question in questions if _apply_taxonomy_overrides(question, catalog))
    overridden = sum(1 for question in questions if _apply_answer_overrides(question))
    if finalized:
        print(f"IA: campos obrigatorios finalizados em {finalized} questoes", flush=True)
    if taxonomy_overridden:
        print(f"IA: taxonomias por idioma ajustadas em {taxonomy_overridden} questoes", flush=True)
    if overridden:
        print(f"IA: gabaritos deterministicos ajustados em {overridden} questoes", flush=True)

    return questions
