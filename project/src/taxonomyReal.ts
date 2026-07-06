import fs from "fs";
import path from "path";
import { workspaceRoot } from "./env";

type AdminBanca = {
  banca?: unknown;
  aplicacoes?: unknown;
};

type AdminSubcategory = {
  subcategoria?: unknown;
  assuntos?: unknown;
};

type AdminCategory = {
  categoria?: unknown;
  subcategorias?: unknown;
};

type AdminCompetency = {
  competencia?: unknown;
  habilidades?: unknown;
};

type AdminCompetencyCategory = {
  categoria?: unknown;
  competencias?: unknown;
};

type AdminCatalog = {
  extractedAt?: unknown;
  sourceUrl?: unknown;
  bancas?: unknown;
  taxonomia?: unknown;
  competenciasPorCategoria?: unknown;
};

export type RealTaxonomyCatalog = {
  source: string;
  extractedAt: string;
  sourceUrl: string;
  advisoryOnly: true;
  bancas: { banca: string; aplicacoes: string[] }[];
  subjects: { categoria: string; subcategoria: string; assunto: string }[];
  skills: { categoria: string; competencia: string; habilidade: string }[];
};

type MutableCatalog = {
  source: string;
  extractedAt: string;
  sourceUrl: string;
  advisoryOnly: true;
  bancaApplications: Map<string, { banca: string; aplicacoes: Set<string> }>;
  subjects: Map<string, { categoria: string; subcategoria: string; assunto: string }>;
  skills: Map<string, { categoria: string; competencia: string; habilidade: string }>;
};

let cachedCatalog: RealTaxonomyCatalog | null = null;

function taxonomyDir() {
  return path.join(workspaceRoot, "config", "taxonomia_real");
}

function normKey(value: string) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toUpperCase()
    .replace(/[^A-Z0-9]+/g, "_")
    .replace(/_+/g, "_")
    .replace(/^_|_$/g, "");
}

function text(value: unknown) {
  return String(value || "").trim();
}

function asObjects(value: unknown): Record<string, unknown>[] {
  return Array.isArray(value) ? value.filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object" && !Array.isArray(item)) : [];
}

function asStrings(value: unknown): string[] {
  return Array.isArray(value) ? value.map((item) => text(item)).filter(Boolean) : [];
}

function tupleKey(values: string[]) {
  return values.map(normKey).join("\u001f");
}

function createMutableCatalog(source: string): MutableCatalog {
  return {
    source,
    extractedAt: "",
    sourceUrl: "",
    advisoryOnly: true,
    bancaApplications: new Map(),
    subjects: new Map(),
    skills: new Map(),
  };
}

function addBancaApplication(catalog: MutableCatalog, bancaValue: unknown, aplicacaoValue: unknown = "") {
  const banca = text(bancaValue);
  const aplicacao = text(aplicacaoValue);
  if (!banca) {
    return;
  }
  const key = normKey(banca);
  const current = catalog.bancaApplications.get(key) || { banca, aplicacoes: new Set<string>() };
  current.aplicacoes.add(aplicacao);
  catalog.bancaApplications.set(key, current);
}

function addSubject(catalog: MutableCatalog, categoria: string, subcategoria: string, assunto: string) {
  if (!categoria || !subcategoria || !assunto) {
    return;
  }
  catalog.subjects.set(tupleKey([categoria, subcategoria, assunto]), { categoria, subcategoria, assunto });
}

function addSkill(catalog: MutableCatalog, categoria: string, competencia: string, habilidade: string) {
  if (!categoria || !competencia || !habilidade) {
    return;
  }
  catalog.skills.set(tupleKey([categoria, competencia, habilidade]), { categoria, competencia, habilidade });
}

function parseSemicolonCsv(filePath: string) {
  if (!fs.existsSync(filePath)) {
    return [] as Record<string, string>[];
  }
  const content = fs.readFileSync(filePath, "utf8").replace(/^\uFEFF/, "");
  const lines = content.split(/\r?\n/).filter((line) => line.trim());
  const [headerLine, ...rows] = lines;
  if (!headerLine) {
    return [] as Record<string, string>[];
  }
  const headers = headerLine.split(";").map((header) => header.trim());
  return rows.map((line) => {
    const values = line.split(";");
    return Object.fromEntries(headers.map((header, index) => [header, (values[index] || "").trim()]));
  });
}

function loadAdminJson(catalog: MutableCatalog, filePath: string) {
  if (!fs.existsSync(filePath)) {
    return false;
  }
  const data = JSON.parse(fs.readFileSync(filePath, "utf8")) as AdminCatalog;
  catalog.source = filePath;
  catalog.extractedAt = text(data.extractedAt);
  catalog.sourceUrl = text(data.sourceUrl);

  for (const item of asObjects(data.bancas) as AdminBanca[]) {
    const banca = text(item.banca);
    const aplicacoes = asStrings(item.aplicacoes);
    if (aplicacoes.length === 0) {
      addBancaApplication(catalog, banca, "");
    }
    for (const aplicacao of aplicacoes) {
      addBancaApplication(catalog, banca, aplicacao);
    }
  }

  for (const category of asObjects(data.taxonomia) as AdminCategory[]) {
    const categoria = text(category.categoria);
    for (const subcategory of asObjects(category.subcategorias) as AdminSubcategory[]) {
      const subcategoria = text(subcategory.subcategoria);
      for (const assunto of asStrings(subcategory.assuntos)) {
        addSubject(catalog, categoria, subcategoria, assunto);
      }
    }
  }

  for (const category of asObjects(data.competenciasPorCategoria) as AdminCompetencyCategory[]) {
    const categoria = text(category.categoria);
    for (const competency of asObjects(category.competencias) as AdminCompetency[]) {
      const competencia = text(competency.competencia);
      for (const habilidade of asStrings(competency.habilidades)) {
        addSkill(catalog, categoria, competencia, habilidade);
      }
    }
  }
  return true;
}

function loadCsvs(catalog: MutableCatalog, root: string, includeSubjects: boolean, includeSkills: boolean) {
  for (const row of parseSemicolonCsv(path.join(root, "01_bancas_aplicacoes.csv"))) {
    addBancaApplication(catalog, row.banca, row.aplicacao);
  }
  if (includeSubjects) {
    for (const row of parseSemicolonCsv(path.join(root, "02_taxonomias_categoria_subcategoria_assunto.csv"))) {
      addSubject(catalog, row.categoria, row.subcategoria, row.assunto);
    }
  }
  if (includeSkills) {
    for (const row of parseSemicolonCsv(path.join(root, "03_competencias_habilidades.csv"))) {
      addSkill(catalog, row.categoria, row.competencia, row.habilidade);
    }
  }
}

function freezeCatalog(catalog: MutableCatalog): RealTaxonomyCatalog {
  return {
    source: catalog.source,
    extractedAt: catalog.extractedAt,
    sourceUrl: catalog.sourceUrl,
    advisoryOnly: true,
    bancas: Array.from(catalog.bancaApplications.values())
      .map((item) => ({ banca: item.banca, aplicacoes: Array.from(item.aplicacoes).filter(Boolean).sort() }))
      .sort((left, right) => left.banca.localeCompare(right.banca, "pt-BR")),
    subjects: Array.from(catalog.subjects.values()).sort((left, right) =>
      `${left.categoria}/${left.subcategoria}/${left.assunto}`.localeCompare(
        `${right.categoria}/${right.subcategoria}/${right.assunto}`,
        "pt-BR",
      ),
    ),
    skills: Array.from(catalog.skills.values()).sort((left, right) =>
      `${left.categoria}/${left.competencia}/${left.habilidade}`.localeCompare(
        `${right.categoria}/${right.competencia}/${right.habilidade}`,
        "pt-BR",
      ),
    ),
  };
}

export function loadRealTaxonomyCatalog() {
  if (cachedCatalog) {
    return cachedCatalog;
  }
  const root = taxonomyDir();
  const catalog = createMutableCatalog(root);
  const loadedJson = loadAdminJson(catalog, path.join(root, "bancas_taxonomias_admin.json"));
  loadCsvs(catalog, root, !loadedJson, !loadedJson);
  cachedCatalog = freezeCatalog(catalog);
  return cachedCatalog;
}

export function resetRealTaxonomyCatalogForTests() {
  cachedCatalog = null;
}

export function validBancas() {
  return loadRealTaxonomyCatalog().bancas.map((item) => item.banca);
}

export function validApplications(banca: string) {
  const key = normKey(banca);
  return loadRealTaxonomyCatalog().bancas.find((item) => normKey(item.banca) === key)?.aplicacoes || [];
}

export function validateBancaApplication(banca: string, aplicacao: string) {
  const applications = validApplications(banca);
  if (applications.length === 0) {
    return validBancas().some((item) => normKey(item) === normKey(banca));
  }
  return applications.includes(String(aplicacao || "").trim());
}

export function validateSubjectChain(categoria: string, subcategoria: string, assunto: string) {
  const key = tupleKey([categoria, subcategoria, assunto]);
  return loadRealTaxonomyCatalog().subjects.some((item) => tupleKey([item.categoria, item.subcategoria, item.assunto]) === key);
}

export function validateSkillChain(categoria: string, competencia: string, habilidade: string) {
  const key = tupleKey([categoria, competencia, habilidade]);
  return loadRealTaxonomyCatalog().skills.some((item) => tupleKey([item.categoria, item.competencia, item.habilidade]) === key);
}

export function taxonomyRealPayload() {
  return loadRealTaxonomyCatalog();
}
