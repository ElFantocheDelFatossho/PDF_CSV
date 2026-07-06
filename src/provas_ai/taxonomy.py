from __future__ import annotations

import json
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .utils import first_year, norm_key, read_csv_rows


DEFAULT_TAXONOMY_DIR = Path(r"D:\PC\ANALISE2\outputs\taxonomias_admin")
DEFAULT_BANCA_PATTERNS_DIR = Path(__file__).resolve().parents[2] / "config" / "banca_patterns"
DEFAULT_REAL_TAXONOMY_DIR = Path(__file__).resolve().parents[2] / "config" / "taxonomia_real"
REAL_TAXONOMY_OBSERVATION = "taxonomia_fora_da_lista_real"


@dataclass
class TaxonomyCatalog:
    subjects: set[tuple[str, str, str]] = field(default_factory=set)
    skills: set[tuple[str, str, str]] = field(default_factory=set)
    banca_applications: set[tuple[str, str]] = field(default_factory=set)
    canonical_bancas: dict[str, str] = field(default_factory=dict)
    source: str = ""
    extracted_at: str = ""
    source_url: str = ""
    advisory_only: bool = False

    @classmethod
    def load(cls, root: Path | None = None) -> "TaxonomyCatalog":
        root = root or DEFAULT_TAXONOMY_DIR

        if cls._looks_like_real_taxonomy_dir(root):
            return cls.load_real(root)

        return cls._load_legacy(root)

    @classmethod
    def _load_legacy(cls, root: Path) -> "TaxonomyCatalog":
        catalog = cls()

        subjects_path = root / "taxonomia_assuntos.csv"
        if subjects_path.exists():
            for row in read_csv_rows(subjects_path):
                item = (
                    row.get("categoria", ""),
                    row.get("subcategoria", ""),
                    row.get("assunto", ""),
                )
                if all(item):
                    catalog.subjects.add(item)

        skills_path = root / "competencias_habilidades.csv"
        if skills_path.exists():
            for row in read_csv_rows(skills_path):
                item = (
                    row.get("categoria", ""),
                    row.get("competencia", ""),
                    row.get("habilidade", ""),
                )
                if all(item):
                    catalog.skills.add(item)

        bancas_path = root / "bancas_aplicacoes.csv"
        if bancas_path.exists():
            for row in read_csv_rows(bancas_path):
                banca = row.get("banca", "")
                aplicacao = row.get("aplicacao", "")
                if banca:
                    catalog.banca_applications.add((banca, aplicacao))
                    catalog.canonical_bancas[norm_key(banca)] = banca

        return catalog

    @classmethod
    def load_real(cls, root: Path | None = None) -> "TaxonomyCatalog":
        root = root or DEFAULT_REAL_TAXONOMY_DIR
        catalog = cls(source=str(root), advisory_only=True)
        admin_path = root / "bancas_taxonomias_admin.json"
        if admin_path.exists():
            catalog._load_real_admin_json(admin_path)
        else:
            catalog._load_real_csvs(root, include_subjects=True, include_skills=True)
            if catalog.has_content():
                catalog.source = str(root)
        # The JSON is the richest taxonomy source, but the admin CSV snapshot can
        # contain banca rows that are absent from the JSON export (for example
        # ENCCEJA). Merge only banca/application rows when available.
        catalog._load_real_csvs(root, include_subjects=not catalog.subjects, include_skills=not catalog.skills)
        return catalog

    @classmethod
    def _looks_like_real_taxonomy_dir(cls, root: Path) -> bool:
        return any(
            (root / name).exists()
            for name in [
                "bancas_taxonomias_admin.json",
                "01_bancas_aplicacoes.csv",
                "02_taxonomias_categoria_subcategoria_assunto.csv",
                "03_competencias_habilidades.csv",
            ]
        )

    def has_content(self) -> bool:
        return bool(self.subjects or self.skills or self.banca_applications or self.canonical_bancas)

    def _add_banca_application(self, banca: str, aplicacao: str = "") -> None:
        banca = str(banca or "").strip()
        aplicacao = str(aplicacao or "").strip()
        if not banca:
            return
        self.banca_applications.add((banca, aplicacao))
        self.canonical_bancas[norm_key(banca)] = banca

    def _load_real_admin_json(self, path: Path) -> None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        self.source = str(path)
        self.extracted_at = str(data.get("extractedAt") or "")
        self.source_url = str(data.get("sourceUrl") or "")

        for item in _list_dicts(data.get("bancas")):
            banca = str(item.get("banca") or "").strip()
            aplicacoes = item.get("aplicacoes")
            if isinstance(aplicacoes, list):
                if not aplicacoes:
                    self._add_banca_application(banca, "")
                for aplicacao in aplicacoes:
                    self._add_banca_application(banca, str(aplicacao or "").strip())
            else:
                self._add_banca_application(banca, "")

        for category in _list_dicts(data.get("taxonomia")):
            categoria = str(category.get("categoria") or "").strip()
            for subcategory in _list_dicts(category.get("subcategorias")):
                subcategoria = str(subcategory.get("subcategoria") or "").strip()
                assuntos = subcategory.get("assuntos")
                if not isinstance(assuntos, list):
                    continue
                for assunto in assuntos:
                    item = (categoria, subcategoria, str(assunto or "").strip())
                    if all(item):
                        self.subjects.add(item)

        for category in _list_dicts(data.get("competenciasPorCategoria")):
            categoria = str(category.get("categoria") or "").strip()
            for competency in _list_dicts(category.get("competencias")):
                competencia = str(competency.get("competencia") or "").strip()
                habilidades = competency.get("habilidades")
                if not isinstance(habilidades, list):
                    continue
                for habilidade in habilidades:
                    item = (categoria, competencia, str(habilidade or "").strip())
                    if all(item):
                        self.skills.add(item)

    def _load_real_csvs(self, root: Path, *, include_subjects: bool, include_skills: bool) -> None:
        bancas_path = root / "01_bancas_aplicacoes.csv"
        if bancas_path.exists():
            for row in read_csv_rows(bancas_path):
                self._add_banca_application(row.get("banca", ""), row.get("aplicacao", ""))

        if include_subjects:
            subjects_path = root / "02_taxonomias_categoria_subcategoria_assunto.csv"
            if subjects_path.exists():
                for row in read_csv_rows(subjects_path):
                    item = (
                        row.get("categoria", ""),
                        row.get("subcategoria", ""),
                        row.get("assunto", ""),
                    )
                    if all(item):
                        self.subjects.add(item)

        if include_skills:
            skills_path = root / "03_competencias_habilidades.csv"
            if skills_path.exists():
                for row in read_csv_rows(skills_path):
                    item = (
                        row.get("categoria", ""),
                        row.get("competencia", ""),
                        row.get("habilidade", ""),
                    )
                    if all(item):
                        self.skills.add(item)

    def canonical_banca(self, guessed: str) -> str:
        if not guessed:
            return ""
        key = norm_key(guessed)
        aliases = {
            "ENEM_INEP": "ENEM",
            "ENEM": "ENEM",
            "ENCCEJA": "ENCCEJA",
            "FUVEST": "FUVEST",
            "UNICAMP": "UNICAMP",
            "COMVEST": "UNICAMP",
            "UERJ": "UERJ",
            "UFJF_PISM": "UFJF - PISM",
            "UFJF": "UFJF - PISM",
            "CEBRASPE_PAS": "UNB_CEBRASPE_PAS",
            "UNB_CEBRASPE_PAS": "UNB_CEBRASPE_PAS",
            "UFU": "UFU",
            "ACAFE": "ACAFE",
            "AUTORAL": "Autoral",
            "NIVELAMENTO": "Nivelamento",
            "VUNESP": "VUNESP",
        }
        if key in aliases:
            return self.canonical_bancas.get(norm_key(aliases[key]), aliases[key])
        return self.canonical_bancas.get(key, guessed)

    def has_banca_application(self, banca: str, aplicacao: str) -> bool:
        if not self.banca_applications:
            return True
        banca_key = norm_key(self.canonical_banca(banca))
        aplicacao = str(aplicacao or "").strip()
        return any(
            norm_key(registered_banca) == banca_key and (registered_application == aplicacao or registered_application == "")
            for registered_banca, registered_application in self.banca_applications
        )

    def validate_subject(self, categoria: str, subcategoria: str, assunto: str) -> bool:
        if not categoria and not subcategoria and not assunto:
            return True
        if not self.subjects:
            return True
        item = (categoria, subcategoria, assunto)
        return item in self.subjects or _tuple_key(item) in {_tuple_key(subject) for subject in self.subjects}

    def validate_skill(self, categoria: str, competencia: str, habilidade: str) -> bool:
        if not competencia and not habilidade:
            return True
        if not self.skills:
            return True
        item = (categoria, competencia, habilidade)
        return item in self.skills or _tuple_key(item) in {_tuple_key(skill) for skill in self.skills}

    def valid_bancas(self) -> list[str]:
        return sorted({banca for banca, _aplicacao in self.banca_applications})

    def valid_applications(self, banca: str) -> list[str]:
        banca_key = norm_key(self.canonical_banca(banca))
        return sorted(
            {
                aplicacao
                for registered_banca, aplicacao in self.banca_applications
                if norm_key(registered_banca) == banca_key and aplicacao
            }
        )

    def bancas_as_dicts(self) -> list[dict[str, object]]:
        return [
            {"banca": banca, "aplicacoes": self.valid_applications(banca)}
            for banca in self.valid_bancas()
        ]

    def real_taxonomy_divergences(
        self,
        *,
        banca: str = "",
        aplicacao: str = "",
        categoria: str = "",
        subcategoria: str = "",
        assunto: str = "",
        competencia: str = "",
        habilidade: str = "",
    ) -> list[str]:
        divergences: list[str] = []
        if self.banca_applications and not self.has_banca_application(banca, aplicacao):
            divergences.append("banca_aplicacao")
        if self.subjects and not self.validate_subject(categoria, subcategoria, assunto):
            divergences.append("categoria_subcategoria_assunto")
        if self.skills and not self.validate_skill(categoria, competencia, habilidade):
            divergences.append("categoria_competencia_habilidade")
        return divergences

    def subjects_as_dicts(self) -> list[dict[str, str]]:
        return [
            {"categoria": categoria, "subcategoria": subcategoria, "assunto": assunto}
            for categoria, subcategoria, assunto in sorted(self.subjects)
        ]

    def skills_as_dicts(self) -> list[dict[str, str]]:
        return [
            {"categoria": categoria, "competencia": competencia, "habilidade": habilidade}
            for categoria, competencia, habilidade in sorted(self.skills)
        ]

    def closest_subject(self, categoria: str, subcategoria: str, assunto: str) -> tuple[str, str, str] | None:
        if not self.subjects:
            return None
        target = " ".join([categoria, subcategoria, assunto]).strip()
        if not target:
            return None
        return max(
            self.subjects,
            key=lambda item: SequenceMatcher(None, target.lower(), " ".join(item).lower()).ratio(),
        )

    def closest_subject_for_text(self, text: str) -> tuple[str, str, str] | None:
        if not self.subjects:
            return None
        target = text.strip()
        if not target:
            return None
        return max(
            self.subjects,
            key=lambda item: SequenceMatcher(None, target.lower(), " ".join(item).lower()).ratio(),
        )

    def closest_skill(self, categoria: str, competencia: str, habilidade: str) -> tuple[str, str, str] | None:
        if not self.skills:
            return None
        target = " ".join([categoria, competencia, habilidade]).strip()
        if not target:
            return None
        same_category = [item for item in self.skills if item[0] == categoria] or list(self.skills)
        return max(
            same_category,
            key=lambda item: SequenceMatcher(None, target.lower(), " ".join(item).lower()).ratio(),
        )

    def default_skill(self, categoria: str) -> tuple[str, str, str] | None:
        same_category = [item for item in self.skills if item[0] == categoria] or list(self.skills)
        for item in sorted(same_category):
            _, competencia, habilidade = item
            if norm_key(competencia) in {"COMPETENCIA_1", "COMPETENCIA1", "1"} and norm_key(habilidade) == "H1":
                return item
        return None


def infer_banca_from_path(path: Path, catalog: TaxonomyCatalog | None = None) -> str:
    blob = norm_key(" ".join(path.parts))
    pairs = [
        ("ENEM", "ENEM"),
        ("FUVEST", "FUVEST"),
        ("UNICAMP", "UNICAMP"),
        ("COMVEST", "UNICAMP"),
        ("UERJ", "UERJ"),
        ("UFJF_PISM", "UFJF - PISM"),
        ("CEBRASPE_PAS", "UNB_CEBRASPE_PAS"),
        ("UNB_CEBRASPE_PAS", "UNB_CEBRASPE_PAS"),
        ("UFU", "UFU"),
        ("ACAFE", "ACAFE"),
        ("VUNESP", "VUNESP"),
        ("ALBERT_EINSTEIN", "Albert Einstein"),
        ("EINSTEIN", "Albert Einstein"),
    ]
    for needle, banca in pairs:
        if needle in blob:
            return catalog.canonical_banca(banca) if catalog else banca
    for needle, banca in saved_banca_pattern_pairs():
        if len(needle) >= 3 and needle in blob:
            return catalog.canonical_banca(banca) if catalog else banca
    return ""


def saved_banca_pattern_pairs() -> list[tuple[str, str]]:
    if not DEFAULT_BANCA_PATTERNS_DIR.exists():
        return []
    pairs: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for file_path in sorted(DEFAULT_BANCA_PATTERNS_DIR.glob("*.json")):
        try:
            data = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        banca = str(data.get("banca") or file_path.stem).strip()
        names = [banca, file_path.stem, *[str(item) for item in data.get("aliases") or []]]
        for name in names:
            key = norm_key(name)
            item = (key, banca)
            if key and item not in seen:
                seen.add(item)
                pairs.append(item)
    return pairs


def infer_application_from_path(path: Path) -> str:
    return first_year(" ".join(path.parts))


def _tuple_key(values: tuple[str, str, str]) -> tuple[str, str, str]:
    return tuple(norm_key(value) for value in values)  # type: ignore[return-value]


def _list_dicts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]
