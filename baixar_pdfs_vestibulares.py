from __future__ import annotations

import csv
import hashlib
import html
import json
import os
import re
import sys
import time
import unicodedata
import zipfile
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse

import requests
import urllib3
from bs4 import BeautifulSoup

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


ROOT = Path(__file__).resolve().parent / "vestibulares-pdfs"
MANIFEST_DIR = ROOT / "_manifest"
DOWNLOADS_CSV = MANIFEST_DIR / "downloads.csv"
FAILURES_CSV = MANIFEST_DIR / "failures.csv"
SOURCES_JSON = MANIFEST_DIR / "source_pages.json"
ASSETS_CSV = MANIFEST_DIR / "assets_found.csv"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)


@dataclass(frozen=True)
class Asset:
    source: str
    group: str
    page_url: str
    url: str
    label: str
    subdir: str
    kind: str = "pdf"


def log(message: str) -> None:
    print(str(message), flush=True)


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.7,en;q=0.6",
        }
    )
    return s


HTTP = session()


def get(url: str, **kwargs) -> requests.Response:
    verify = kwargs.pop("verify", True)
    timeout = kwargs.pop("timeout", 35)
    # Some official university sites have incomplete certificate chains.
    if "vestibular.uerj.br" in url or "portalselecao.ufu.br" in url:
        verify = False
    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            r = HTTP.get(url, timeout=timeout, verify=verify, **kwargs)
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
    assert last_exc is not None
    raise last_exc


def soup(url: str) -> BeautifulSoup:
    r = get(url)
    return BeautifulSoup(r.content, "html.parser")


def clean_text(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"\s+", " ", value).strip()
    return value


def safe_name(value: str, fallback: str = "arquivo") -> str:
    value = clean_text(unquote(value))
    value = value.replace("\\", " ").replace("/", " ")
    value = re.sub(r'[<>:"|?*\x00-\x1f]', " ", value)
    value = re.sub(r"\s+", " ", value).strip(" .")
    if not value:
        value = fallback
    # Windows/OneDrive paths can get long. Keep descriptive but bounded.
    if len(value) > 150:
        root, ext = os.path.splitext(value)
        value = root[:140].rstrip(" .") + ext[:10]
    return value


def filename_from_url(url: str, label: str = "") -> str:
    path_name = Path(unquote(urlparse(url).path)).name
    if path_name and "." in path_name:
        return safe_name(path_name, "arquivo.pdf")
    if label:
        name = safe_name(label, "arquivo")
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        return name
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]
    return f"arquivo-{digest}.pdf"


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for i in range(2, 1000):
        candidate = path.with_name(f"{stem} ({i}){suffix}")
        if not candidate.exists():
            return candidate
    digest = hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:8]
    return path.with_name(f"{stem}-{digest}{suffix}")


def add_asset(
    assets: list[Asset],
    seen: set[str],
    source: str,
    group: str,
    page_url: str,
    url: str,
    label: str,
    subdir: str,
    kind: str | None = None,
) -> None:
    url = url.strip()
    if not url:
        return
    parsed = urlparse(url)
    lower_path = parsed.path.lower()
    lower_url = url.lower()
    if kind is None:
        if lower_path.endswith(".zip") or ".zip" in lower_url:
            kind = "zip"
        elif lower_path.endswith(".pdf") or ".pdf" in lower_url or "download" in lower_url or "stream" in lower_url:
            kind = "pdf"
        else:
            return
    key = f"{source}|{url}"
    if key in seen:
        return
    seen.add(key)
    assets.append(Asset(source, group, page_url, url, clean_text(label), subdir, kind))


def asset_links_from_page(
    source: str,
    group: str,
    page_url: str,
    subdir: str,
    include_zip: bool = True,
) -> list[Asset]:
    out: list[Asset] = []
    seen: set[str] = set()
    try:
        r = get(page_url)
        ctype = r.headers.get("content-type", "").lower()
        if "html" not in ctype and "text" not in ctype:
            return out
        page = BeautifulSoup(r.content, "html.parser")
    except Exception as exc:
        log(f"[WARN] falha ao ler pagina {page_url}: {exc}")
        return out
    for a in page.find_all("a", href=True):
        href = urljoin(page_url, a["href"])
        label = a.get_text(" ", strip=True) or a.get("title", "")
        low = href.lower()
        if ".pdf" in low or "/download/" in low or "/stream/" in low:
            add_asset(out, seen, source, group, page_url, href, label, subdir, "pdf")
        elif include_zip and ".zip" in low:
            add_asset(out, seen, source, group, page_url, href, label, subdir, "zip")
    return out


def collect_inep_tabs(base_url: str, source: str, group: str, root_subdir: str) -> tuple[list[Asset], list[str]]:
    assets: list[Asset] = []
    seen: set[str] = set()
    pages: list[str] = [base_url]
    page = soup(base_url)
    tabs = []
    for node in page.select(".tab-content[data-url]"):
        tab_id = clean_text(node.get("data-id", ""))
        tab_url = node.get("data-url", "")
        if tab_url:
            tabs.append((tab_id, tab_url))
    for tab_id, tab_url in tabs:
        pages.append(tab_url)
        sub = f"{root_subdir}/{safe_name(tab_id, 'ano')}"
        for item in asset_links_from_page(source, group, tab_url, sub, include_zip=True):
            add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
    return assets, pages


def collect_fuvest() -> tuple[list[Asset], list[str]]:
    source = "FUVEST"
    group = "01_oficiais/FUVEST"
    base = "https://www.fuvest.br/acervo-vestibular"
    pages = [base]
    assets: list[Asset] = []
    seen: set[str] = set()
    page = soup(base)
    year_urls: list[tuple[str, str]] = []
    for a in page.find_all("a", href=True):
        href = urljoin(base, a["href"])
        m = re.search(r"acervo-vestibular-((?:19|20)\d{2})/?$", href)
        if m:
            year_urls.append((m.group(1), href))
    year_urls = sorted(set(year_urls), reverse=True)
    for year, url in year_urls:
        pages.append(url)
        for item in asset_links_from_page(source, group, url, f"{group}/{year}", include_zip=True):
            add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
    return assets, pages


def collect_unicamp() -> tuple[list[Asset], list[str]]:
    source = "UNICAMP"
    group = "01_oficiais/UNICAMP"
    base = "https://www.comvest.unicamp.br/vestibulares-anteriores/"
    pages = [base]
    assets: list[Asset] = []
    seen: set[str] = set()
    page = soup(base)
    edition_urls: list[tuple[str, str]] = []
    for a in page.find_all("a", href=True):
        href = urljoin(base, a["href"])
        label = a.get_text(" ", strip=True)
        m = re.search(r"(?:ingresso|vestibular)-((?:19|20)\d{2})", href)
        if not m:
            m = re.search(r"((?:19|20)\d{2})", label)
        if m and ("vestibulares-anteriores" in href or "ingresso-" in href):
            edition_urls.append((m.group(1), href))
        if ".pdf" in href.lower():
            add_asset(assets, seen, source, group, base, href, label, f"{group}/Anuarios", "pdf")
    for year, url in sorted(set(edition_urls), reverse=True):
        pages.append(url)
        for item in asset_links_from_page(source, group, url, f"{group}/{year}", include_zip=True):
            add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
    # Commented proofs are a separate official page linked from "Anos Anteriores".
    commented = "https://www.comvest.unicamp.br/vestibulares-anteriores/1a-fase-2a-fase-comentadas/"
    pages.append(commented)
    for item in asset_links_from_page(source, group, commented, f"{group}/Provas comentadas", include_zip=True):
        add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
    return assets, pages


def collect_acafe() -> tuple[list[Asset], list[str]]:
    source = "ACAFE"
    group = "02_regionais/ACAFE"
    listing = "https://acafe.org.br/site/paginas/eventos.php?CATEGORIA=Vestibular&LIMIT=100"
    pages = [listing]
    assets: list[Asset] = []
    seen: set[str] = set()
    page = soup(listing)
    entries: list[tuple[str, str]] = []
    for a in page.find_all("a", href=True):
        href = urljoin(listing, a["href"])
        title = clean_text(a.get("title") or a.get_text(" ", strip=True))
        if "vestibular" in title.lower() or "/concurso/vestibular/" in href:
            entries.append((title, href))
    for title, url in entries:
        pages.append(url)
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        year = params.get("a", [""])[0]
        semester = params.get("s", [""])[0]
        if not year:
            m = re.search(r"/vestibular/((?:19|20)\d{2})/([12])/", url)
            if m:
                year, semester = m.group(1), m.group(2)
        label = safe_name(f"{year}-{semester} {title}".strip(), "vestibular")
        sub = f"{group}/{label}"
        if year and semester:
            docs = f"https://storage.acafe.org.br/concurso/vestibular/documentos.php?a={year}&s={semester}"
            pages.append(docs)
            for item in asset_links_from_page(source, group, docs, sub, include_zip=True):
                add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
        else:
            for item in asset_links_from_page(source, group, url, sub, include_zip=True):
                add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
    return assets, pages


def collect_uerj() -> tuple[list[Asset], list[str]]:
    source = "UERJ"
    group = "02_regionais/UERJ"
    base = "https://www.vestibular.uerj.br/?page_id=7069"
    pages = [base]
    assets: list[Asset] = []
    seen: set[str] = set()
    page = soup(base)
    html_pages: list[str] = []
    for a in page.find_all("a", href=True):
        href = urljoin(base, a["href"])
        label = a.get_text(" ", strip=True)
        if ".pdf" in href.lower():
            year = re.search(r"(20\d{2}|19\d{2})", href)
            sub = f"{group}/{year.group(1) if year else 'Geral'}"
            add_asset(assets, seen, source, group, base, href, label, sub, "pdf")
        elif "sistema.vestibular.uerj.br" in href and any(x in href.lower() for x in ["prova", "gabarito", "vestibular"]):
            html_pages.append(href)
    for url in sorted(set(html_pages)):
        pages.append(url)
        for item in asset_links_from_page(source, group, url, f"{group}/HTML antigos", include_zip=True):
            add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
    return assets, pages


def collect_ufjf() -> tuple[list[Asset], list[str]]:
    source = "UFJF_PISM"
    group = "02_regionais/UFJF_PISM"
    base = "https://www2.ufjf.br/copese/vestibular-pism-2/vestibular-pism-edicoes-anteriores/"
    current = "https://www2.ufjf.br/copese/vestibular-pism-2/pism-2026/"
    pages = [base, current]
    assets: list[Asset] = []
    seen: set[str] = set()
    edition_pages: list[tuple[str, str]] = [("2026", current)]
    for listing in [base]:
        page = soup(listing)
        for a in page.find_all("a", href=True):
            href = urljoin(listing, a["href"])
            label = clean_text(a.get_text(" ", strip=True))
            if "pism" in label.lower() or "pism" in href.lower():
                m = re.search(r"(20\d{2})", label + " " + href)
                if m and "vestibular-pism-edicoes-anteriores" in href:
                    edition_pages.append((m.group(1), href))
    for year, url in sorted(set(edition_pages), reverse=True):
        pages.append(url)
        page = soup(url)
        sub = f"{group}/{year}"
        for item in asset_links_from_page(source, group, url, sub, include_zip=True):
            add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
        child_pages: list[str] = []
        for a in page.find_all("a", href=True):
            href = urljoin(url, a["href"])
            text = clean_text(a.get_text(" ", strip=True)).lower()
            if ".pdf" in href.lower():
                add_asset(assets, seen, source, group, url, href, text, sub, "pdf")
                continue
            if (
                "provas-e-gabaritos" in href
                or "prova" in text
                or "gabarito" in text
                or "dia 1" in text
                or "dia 2" in text
            ) and href.startswith("https://www2.ufjf.br/copese/"):
                child_pages.append(href)
        for child in sorted(set(child_pages)):
            pages.append(child)
            for item in asset_links_from_page(source, group, child, sub, include_zip=True):
                add_asset(assets, seen, item.source, item.group, item.page_url, item.url, item.label, item.subdir, item.kind)
    return assets, pages


def collect_ufu() -> tuple[list[Asset], list[str]]:
    source = "UFU"
    group = "02_regionais/UFU"
    # Search pages are unstable; these known official listing/search endpoints expose current and historical IDs.
    seeds = [
        "https://www.portalselecao.ufu.br/servicos/Edital/listar",
        "https://www.portalselecao.ufu.br/servicos/Edital/listar/vestibulares",
    ]
    pages = list(seeds)
    assets: list[Asset] = []
    seen: set[str] = set()
    cronogramas: dict[str, str] = {}
    for seed in seeds:
        try:
            text = get(seed).text
        except Exception as exc:
            log(f"[WARN] UFU lista falhou {seed}: {exc}")
            continue
        for m in re.finditer(
            r'title="([^"]+)"\s+data-content="([^"]*)"\s+onclick="window\.location\.href=\'([^\']+)\'".*?<h3[^>]*><b>(.*?)</b></h3>\s*<h5[^>]*>(.*?)</h5>',
            text,
            flags=re.S,
        ):
            title, data, url, code, desc = m.groups()
            blob = clean_text(" ".join([title, data, code, desc]))
            if re.search(r"vestibular|processo seletivo", blob, flags=re.I):
                cronogramas[url] = blob
        for m in re.finditer(r"https://www\.portalselecao\.ufu\.br/servicos/Edital/cronograma/\d+", text):
            url = m.group(0)
            if url not in cronogramas:
                cronogramas[url] = ""
    # Add official IDs surfaced by current search results for vestibular pages.
    for id_ in ["1772", "1608", "1073", "446"]:
        cronogramas[f"https://www.portalselecao.ufu.br/servicos/Edital/cronograma/{id_}"] = cronogramas.get(
            f"https://www.portalselecao.ufu.br/servicos/Edital/cronograma/{id_}", "Vestibular UFU"
        )
    for url, label in sorted(cronogramas.items()):
        pages.append(url)
        sub = f"{group}/{safe_name(label or url.rsplit('/', 1)[-1], 'processo')}"
        try:
            pg = soup(url)
        except Exception as exc:
            log(f"[WARN] UFU cronograma falhou {url}: {exc}")
            continue
        for a in pg.find_all("a", href=True):
            href = urljoin(url, a["href"])
            text = clean_text(a.get_text(" ", strip=True))
            blob = (href + " " + text).lower()
            if any(x in blob for x in ["arquivoadministrativo", "sisarq", "download"]) and any(
                y in blob for y in ["prova", "gabarito", "caderno", "edital", "resposta", "contest"]
            ):
                add_asset(assets, seen, source, group, url, href, text, sub, "pdf")
    return assets, pages


def collect_cebraspe_pas() -> tuple[list[Asset], list[str]]:
    source = "CEBRASPE_PAS"
    group = "02_regionais/CEBRASPE_PAS"
    base = "https://www.cebraspe.org.br/pas/"
    api = "https://apis.cebraspe.org.br/cebraspe/pas/subprogramas"
    cdn = "https://cdn.cebraspe.org.br/"
    pages = [base, api]
    assets: list[Asset] = []
    seen: set[str] = set()
    try:
        data = get(api, headers={"Accept": "application/json"}).json()
    except Exception as exc:
        log(f"[WARN] Cebraspe API falhou: {exc}")
        return assets, pages
    for subprograma in data:
        etapas = subprograma.get("etapas") or []
        for etapa in etapas:
            periodo = etapa.get("periodo") or safe_name(subprograma.get("subProgramaDescricao", "subprograma"))
            etapa_id = etapa.get("etapa") or etapa.get("etapaDescricao") or "etapa"
            page_url = f"https://www.cebraspe.org.br/pas/subprogramas/{periodo}/{etapa_id}"
            api_url = f"{api}/{periodo}/{etapa_id}"
            pages.extend([page_url, api_url])
            try:
                detalhe = get(api_url, headers={"Accept": "application/json"}).json()
            except Exception as exc:
                log(f"[WARN] Cebraspe detalhe falhou {api_url}: {exc}")
                detalhe = etapa
            sub = f"{group}/{safe_name(subprograma.get('subProgramaDescricao', periodo), 'subprograma')}/Etapa {safe_name(str(etapa_id), 'etapa')}"
            for bucket in ["arquivosGabarito", "arquivosEdital"]:
                for arquivo in detalhe.get(bucket) or []:
                    nome = arquivo.get("nomeArquivo") or ""
                    label = arquivo.get("descricaoArquivo") or nome
                    blob = (nome + " " + label + " " + str(arquivo.get("tipoExtensaoArquivo", ""))).lower()
                    if ".pdf" not in blob and arquivo.get("tipoExtensaoArquivo", "").upper() != "PDF":
                        continue
                    if bucket == "arquivosEdital" and not any(
                        x in blob for x in ["prova", "gabarito", "padrao", "padrão", "resposta", "redacao", "redação"]
                    ):
                        continue
                    href = urljoin(cdn, nome)
                    add_asset(assets, seen, source, group, page_url, href, label, sub, "pdf")
    return assets, pages


def collect_vunesp() -> tuple[list[Asset], list[str]]:
    # VUNESP pages are protected by Akamai from this environment and "Provas e Gabaritos"
    # redirects to AreaCandidato login for the tested FAMERP pages. Keep evidence pages only.
    source = "VUNESP"
    group = "01_oficiais/VUNESP"
    pages = [
        "https://www.vunesp.com.br/?b=FAMERP",
        "https://www.vunesp.com.br/?b=FAMEMA",
        "https://www.vunesp.com.br/?b=UNESP",
        "https://www.vunesp.com.br/FMRP2401",
        "https://www.vunesp.com.br/FMRP2301",
        "https://www.vunesp.com.br/FMRP2201",
    ]
    return [], pages


def collect_repositorios_medicina() -> tuple[list[Asset], list[str]]:
    source = "REPOSITORIOS_MEDICINA"
    group = "04_repositorios_medicina"
    pages: list[str] = []
    assets: list[Asset] = []
    seen: set[str] = set()
    search_urls = [
        "https://projetomedicina.com.br/materias/provas-de-vestibulares/",
        "https://projetomedicina.com.br/",
        "https://vestibulares.estrategia.com/portal/provas/",
        "https://vestibulares.estrategia.com/portal/atualidades-e-dicas/cursos-gratis-para-vestibular/",
        "https://blogdoenem.com.br/provas-enem-e-vestibular/",
        "https://www.stoodi.com.br/blog/vestibular/provas-de-vestibular/",
        "https://camporeal.camporeal.edu.br/vestibular-de-medicina-provas-anteriores",
        "https://www.unicesumar.edu.br/vestibular/download-provas/",
        "https://faceres.com.br/cursos/medicina/provas-aplicadas-nos-ultimos-vestibulares/",
        "https://cursoenemgratuito.com.br/download-das-provas-do-enem/",
    ]
    for url in search_urls:
        pages.append(url)
        try:
            r = HTTP.get(url, headers={"User-Agent": UA}, timeout=12, verify=False)
            r.raise_for_status()
            if "html" not in r.headers.get("content-type", "").lower():
                continue
            pg = BeautifulSoup(r.content, "html.parser")
        except Exception as exc:
            log(f"[WARN] repositorio falhou {url}: {exc}")
            continue
        label_root = "Projeto Medicina" if "projetomedicina" in url else "Outros"
        if "estrategia" in url:
            label_root = "Estrategia"
        elif "blogdoenem" in url:
            label_root = "Blog do Enem"
        elif "stoodi" in url:
            label_root = "Stoodi"
        elif "camporeal" in url:
            label_root = "Campo Real Medicina"
        elif "unicesumar" in url:
            label_root = "UniCesumar Medicina"
        elif "faceres" in url:
            label_root = "FACERES Medicina"
        elif "cursoenemgratuito" in url:
            label_root = "Curso Enem Gratuito"
        for a in pg.find_all("a", href=True):
            href = urljoin(url, a["href"])
            label = clean_text(a.get_text(" ", strip=True))
            blob = (href + " " + label).lower()
            if any(x in blob for x in ["termos de uso", "politica de privacidade", "política de privacidade"]):
                continue
            if any(x in blob for x in ["prova", "vestibular", "medicina", "enem", "fuvest", "unicamp", "unesp"]):
                if ".pdf" in blob:
                    add_asset(assets, seen, source, group, url, href, label, f"{group}/{label_root}", "pdf")
                elif ".zip" in blob:
                    add_asset(assets, seen, source, group, url, href, label, f"{group}/{label_root}", "zip")
    return assets, pages


def collect_all() -> tuple[list[Asset], dict[str, list[str]]]:
    collectors = [
        ("ENEM", lambda: collect_inep_tabs(
            "https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/enem/provas-e-gabaritos",
            "ENEM_INEP",
            "01_oficiais/ENEM_INEP",
            "01_oficiais/ENEM_INEP",
        )),
        ("FUVEST", collect_fuvest),
        ("UNICAMP", collect_unicamp),
        ("VUNESP", collect_vunesp),
        ("ACAFE", collect_acafe),
        ("UERJ", collect_uerj),
        ("UFJF_PISM", collect_ufjf),
        ("UFU", collect_ufu),
        ("CEBRASPE_PAS", collect_cebraspe_pas),
        ("ENCCEJA", lambda: collect_inep_tabs(
            "https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/encceja/provas-e-gabaritos",
            "ENCCEJA_INEP",
            "03_certificacao/ENCCEJA_INEP",
            "03_certificacao/ENCCEJA_INEP",
        )),
        ("REPOSITORIOS_MEDICINA", collect_repositorios_medicina),
    ]
    all_assets: list[Asset] = []
    pages_by_source: dict[str, list[str]] = {}
    global_seen: set[str] = set()
    for name, fn in collectors:
        log(f"[COLETA] {name}")
        try:
            assets, pages = fn()
        except Exception as exc:
            log(f"[WARN] coletor {name} falhou: {exc}")
            assets, pages = [], []
        pages_by_source[name] = sorted(set(pages))
        before = len(all_assets)
        for item in assets:
            key = item.url
            if key in global_seen:
                continue
            global_seen.add(key)
            all_assets.append(item)
        log(f"[COLETA] {name}: {len(all_assets) - before} arquivos encontrados")
    return all_assets, pages_by_source


def ensure_csv_header(path: Path, headers: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerow(headers)


def already_downloaded_urls() -> set[str]:
    urls: set[str] = set()
    if not DOWNLOADS_CSV.exists():
        return urls
    with DOWNLOADS_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("url") and (row.get("status") == "ok" or row.get("status", "").startswith("ok_zip_extracted")):
                path = Path(row.get("path", ""))
                if path.exists() and path.stat().st_size > 0:
                    urls.add(row["url"])
    return urls


def permanent_failed_urls() -> set[str]:
    urls: set[str] = set()
    if not FAILURES_CSV.exists():
        return urls
    with FAILURES_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            error = row.get("error", "")
            if "404 Client Error" in error:
                url = row.get("url")
                if url:
                    urls.add(url)
    return urls


def repeated_transient_failed_urls(threshold: int = 2) -> set[str]:
    counts: dict[str, int] = {}
    if not FAILURES_CSV.exists():
        return set()
    with FAILURES_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            url = row.get("url")
            error = row.get("error", "")
            if not url or "404 Client Error" in error:
                continue
            counts[url] = counts.get(url, 0) + 1
    return {url for url, count in counts.items() if count >= threshold}


def download_asset(asset: Asset) -> tuple[str, str, int, str]:
    dest_dir = ROOT / Path(asset.subdir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = filename_from_url(asset.url, asset.label)
    if asset.kind == "zip" and not filename.lower().endswith(".zip"):
        filename = Path(filename).stem + ".zip"
    if asset.kind == "pdf" and not filename.lower().endswith(".pdf"):
        filename = Path(filename).stem + ".pdf"
    dest = unique_path(dest_dir / filename)
    headers = {"Referer": asset.page_url}
    with HTTP.get(asset.url, headers=headers, stream=True, timeout=80, verify=False) as r:
        r.raise_for_status()
        ctype = r.headers.get("content-type", "")
        tmp = dest.with_suffix(dest.suffix + ".part")
        total = 0
        with tmp.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
                    total += len(chunk)
        tmp.replace(dest)
    if asset.kind == "pdf":
        with dest.open("rb") as f:
            head = f.read(5)
        if head != b"%PDF-":
            return ("bad_pdf", str(dest), total, ctype)
    elif asset.kind == "zip":
        extracted = 0
        extract_dir = dest.with_suffix("")
        try:
            with zipfile.ZipFile(dest) as zf:
                for member in zf.infolist():
                    if member.filename.lower().endswith(".pdf"):
                        member_name = safe_name(Path(member.filename).name, "arquivo.pdf")
                        target = unique_path(extract_dir / member_name)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(member) as src, target.open("wb") as out:
                            out.write(src.read())
                        extracted += 1
            return (f"ok_zip_extracted_{extracted}", str(dest), total, ctype)
        except zipfile.BadZipFile:
            return ("bad_zip", str(dest), total, ctype)
    return ("ok", str(dest), total, ctype)


def write_inventory(assets: list[Asset], pages_by_source: dict[str, list[str]]) -> None:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    with ASSETS_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(assets[0]).keys()) if assets else ["source", "url"])
        writer.writeheader()
        for item in assets:
            writer.writerow(asdict(item))
    with SOURCES_JSON.open("w", encoding="utf-8") as f:
        json.dump(pages_by_source, f, ensure_ascii=False, indent=2)


def read_inventory() -> list[Asset]:
    assets: list[Asset] = []
    with ASSETS_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            assets.append(
                Asset(
                    source=row["source"],
                    group=row["group"],
                    page_url=row["page_url"],
                    url=row["url"],
                    label=row["label"],
                    subdir=row["subdir"],
                    kind=row.get("kind") or "pdf",
                )
            )
    return assets


def csv_arg_values(flag: str) -> set[str]:
    if flag not in sys.argv:
        return set()
    idx = sys.argv.index(flag)
    if idx + 1 >= len(sys.argv):
        raise SystemExit(f"faltou valor para {flag}")
    return {item.strip().upper() for item in sys.argv[idx + 1].split(",") if item.strip()}


def int_arg_value(flag: str) -> int | None:
    if flag not in sys.argv:
        return None
    idx = sys.argv.index(flag)
    if idx + 1 >= len(sys.argv):
        raise SystemExit(f"faltou valor para {flag}")
    return int(sys.argv[idx + 1])


def years_in_text(value: str) -> list[int]:
    return [int(item) for item in re.findall(r"(?:20|19)\d{2}", value or "")]


def relevant_year_for_asset(asset: Asset) -> int | None:
    primary_years = years_in_text(" ".join([asset.label, asset.url]))
    if primary_years:
        return max(primary_years)
    fallback_years = years_in_text(" ".join([asset.subdir, asset.page_url]))
    if fallback_years:
        return max(fallback_years)
    return None


def filter_assets(
    assets: list[Asset],
    include_sources: set[str] | None = None,
    exclude_sources: set[str] | None = None,
    min_year: int | None = None,
) -> list[Asset]:
    include_sources = include_sources or set()
    exclude_sources = exclude_sources or set()
    filtered: list[Asset] = []
    for asset in assets:
        source = asset.source.upper()
        if include_sources and source not in include_sources:
            continue
        if exclude_sources and source in exclude_sources:
            continue
        if min_year is not None:
            year = relevant_year_for_asset(asset)
            if year is None or year < min_year:
                continue
        filtered.append(asset)
    return filtered


def normalized_blob(value: str) -> str:
    value = html.unescape(unquote(value or "")).lower()
    value = unicodedata.normalize("NFKD", value)
    value = value.encode("ascii", "ignore").decode("ascii")
    value = re.sub(r"[_\-./]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


STUDY_POSITIVE_TERMS = [
    "prova",
    "gabarito",
    "caderno",
    "questao",
    "questoes",
    "redacao",
    "padrao de resposta",
    "resposta esperada",
    "respostas esperadas",
]

STUDY_NEGATIVE_TERMS = [
    "edital",
    "regulamento",
    "programa",
    "manual",
    "guia",
    "portaria",
    "lei",
    "diretrizes",
    "informativo",
    "correspondencia",
    "inclusao",
    "isencao",
    "reducao",
    "resolucao",
    "chamada",
    "convocado",
    "convocados",
    "lista",
    "locais",
    "local de prova",
    "resultado",
    "resultados",
    "matricula",
    "calendario",
    "cronograma",
    "retific",
    "demanda",
    "abstencao",
    "anexo",
    "matriz",
    "relacao",
    "classificado",
    "classificados",
    "nota",
    "notas",
    "minima",
    "maxima",
    "pontuacao",
    "faixa",
    "candidato por vaga",
    "concorrencia",
    "recurso",
    "recursos",
    "parecer",
    "justificativa",
    "justificativas",
    "alteracao",
    "alteracoes",
    "media",
    "desvio",
    "colocados",
    "diario oficial",
    "publicacao",
    "comunicado",
    "taxa",
    "comprovacao",
    "ressarcimento",
    "homologacao",
    "inscricao",
]

ACCESSIBILITY_OR_COLOR_VARIANTS = [
    "ampliada",
    "superampliada",
    "super ampliada",
    "reduzido",
    "reduzida",
    "ledor",
    "auxilio de leitura",
    "auxilio leitura",
    "braile",
    "libras",
    "adaptada",
    "adaptado",
    "azul",
    "amarelo",
    "amarela",
    "branco",
    "branca",
    "rosa",
    "cinza",
    "verde",
    "r y",
    "s z",
    "t w",
    "caderno 2",
    "caderno 3",
    "caderno 4",
    "caderno 5",
    "caderno 6",
    "caderno 7",
    "caderno 8",
    "caderno 9",
    "tipo 2",
    "tipo 3",
    "tipo 4",
    "tipo 5",
    "tipo 6",
    "tipo 7",
    "tipo 8",
    "tipo 9",
    "medicina b",
    "medicina c",
    "outros cursos",
]


def is_prova_gabarito_asset(asset: Asset) -> bool:
    blob = normalized_blob(" ".join([asset.label, asset.url]))
    if "inep gov br enem" in blob:
        return False
    if any(term in blob for term in ACCESSIBILITY_OR_COLOR_VARIANTS):
        return False
    if asset.source == "UERJ":
        # The UERJ archive exposes subject PDFs and answer patterns with terse labels.
        return not any(term in blob for term in STUDY_NEGATIVE_TERMS)
    if any(term in blob for term in STUDY_NEGATIVE_TERMS):
        return False
    return any(term in blob for term in STUDY_POSITIVE_TERMS)


def filter_prova_gabarito_assets(assets: list[Asset]) -> list[Asset]:
    return [asset for asset in assets if is_prova_gabarito_asset(asset)]


def run_downloads(
    assets: list[Asset],
    limit: int | None = None,
    sleep_seconds: float = 2.0,
    retry_transient: bool = False,
) -> None:
    ensure_csv_header(
        DOWNLOADS_CSV,
        ["timestamp", "source", "kind", "status", "bytes", "path", "url", "page_url", "label"],
    )
    ensure_csv_header(
        FAILURES_CSV,
        ["timestamp", "source", "kind", "error", "url", "page_url", "label"],
    )
    done = already_downloaded_urls()
    skip_permanent = permanent_failed_urls()
    skip_transient = set() if retry_transient else repeated_transient_failed_urls()
    count = 0
    for i, asset in enumerate(assets, start=1):
        if limit is not None and count >= limit:
            break
        if asset.url in done or asset.url in skip_permanent or asset.url in skip_transient:
            continue
        try:
            status, path, size, ctype = download_asset(asset)
            with DOWNLOADS_CSV.open("a", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerow(
                    [
                        time.strftime("%Y-%m-%d %H:%M:%S"),
                        asset.source,
                        asset.kind,
                        status,
                        size,
                        path,
                        asset.url,
                        asset.page_url,
                        asset.label,
                    ]
                )
            done.add(asset.url)
            count += 1
            log(f"[OK] {i}/{len(assets)} {asset.source} {status}: {path}")
        except Exception as exc:
            with FAILURES_CSV.open("a", encoding="utf-8-sig", newline="") as f:
                csv.writer(f).writerow(
                    [
                        time.strftime("%Y-%m-%d %H:%M:%S"),
                        asset.source,
                        asset.kind,
                        repr(exc),
                        asset.url,
                        asset.page_url,
                        asset.label,
                    ]
                )
            log(f"[FALHA] {i}/{len(assets)} {asset.source}: {asset.url} -> {exc}")
        if sleep_seconds > 0:
            time.sleep(sleep_seconds)


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "download"
    limit = None
    if "--limit" in sys.argv:
        idx = sys.argv.index("--limit")
        limit = int(sys.argv[idx + 1])
    sleep_seconds = 2.0
    if "--sleep" in sys.argv:
        idx = sys.argv.index("--sleep")
        sleep_seconds = float(sys.argv[idx + 1])
    retry_transient = "--retry-transient" in sys.argv
    include_sources = csv_arg_values("--source")
    exclude_sources = csv_arg_values("--exclude-source")
    min_year = int_arg_value("--min-year")
    only_prova_gabarito = "--only-prova-gabarito" in sys.argv
    ROOT.mkdir(parents=True, exist_ok=True)
    if mode in {"download_manifest", "download-existing"}:
        assets = read_inventory()
        pages_by_source = {}
    else:
        assets, pages_by_source = collect_all()
        write_inventory(assets, pages_by_source)
    assets = filter_assets(assets, include_sources, exclude_sources, min_year)
    if only_prova_gabarito:
        before_filter = len(assets)
        assets = filter_prova_gabarito_assets(assets)
        log(f"[FILTRO] somente prova/gabarito: {len(assets)}/{before_filter} itens mantidos")
    if include_sources:
        log(f"[FILTRO] fontes incluidas: {', '.join(sorted(include_sources))}")
    if exclude_sources:
        log(f"[FILTRO] fontes excluidas: {', '.join(sorted(exclude_sources))}")
    if min_year is not None:
        log(f"[FILTRO] ano minimo: {min_year}")
    by_source: dict[str, int] = {}
    by_kind: dict[str, int] = {}
    for item in assets:
        by_source[item.source] = by_source.get(item.source, 0) + 1
        by_kind[item.kind] = by_kind.get(item.kind, 0) + 1
    log("[RESUMO] arquivos encontrados por fonte:")
    for k in sorted(by_source):
        log(f"  - {k}: {by_source[k]}")
    log(f"[RESUMO] por tipo: {by_kind}")
    log(f"[RESUMO] inventario: {ASSETS_CSV}")
    if mode == "collect":
        return 0
    run_downloads(assets, limit=limit, sleep_seconds=sleep_seconds, retry_transient=retry_transient)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
