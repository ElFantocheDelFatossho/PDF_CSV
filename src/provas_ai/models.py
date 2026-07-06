from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class AssetRecord:
    asset_id: str
    source_pdf: str
    page: int
    kind: str
    local_path: str
    url: str
    sha1: str
    public_id: str = ""
    width: int = 0
    height: int = 0
    bbox: list[float] = field(default_factory=list)
    page_width: float = 0.0
    page_height: float = 0.0
    detector: str = ""
    role_hint: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class QuestionRecord:
    codigo_questao: str
    banca: str
    aplicacao: str
    arquivo_origem: str
    pagina: int
    numero_original: str
    enunciado: str
    alternativas: dict[str, str]
    texto_complementar: str = ""
    tem_imagem: bool = False
    resposta_correta: str = ""
    resolucao_html: str = ""
    imagem_url: list[str] = field(default_factory=list)
    alternativas_imagem: dict[str, str] = field(default_factory=dict)
    tipo: str = "multipla_escolha"
    hash_origem: str = ""
    status_validacao: str = "needs_review"
    taxonomia_area: str = ""
    taxonomia_disciplina: str = ""
    taxonomia_assunto: str = ""
    competencia: str = ""
    habilidade: str = ""
    dificuldade: str = ""
    tags: str = ""
    observacoes: str = ""
    bbox: list[float] = field(default_factory=list)
    page_width: float = 0.0
    page_height: float = 0.0
    layout_column: int = -1

    def to_dict(self) -> dict[str, object]:
        return asdict(self)
