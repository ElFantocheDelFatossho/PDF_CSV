import fs from "fs/promises";
import path from "path";
import crypto from "crypto";
import { workspaceRoot } from "./env";

export type VisualExample = {
  id: string;
  role: string;
  label: string;
  notes: string;
  filename: string;
  url: string;
  mimeType: string;
  size: number;
  createdAt: string;
};

export type CropLearning = {
  id: string;
  sourcePdf: string;
  page: number;
  assetId: string;
  codigoQuestao: string;
  oldBbox: number[];
  newBbox: number[];
  pageWidth: number;
  pageHeight: number;
  deltaLeft: number;
  deltaTop: number;
  deltaRight: number;
  deltaBottom: number;
  horizontalPadding: number;
  verticalPadding: number;
  layoutRule: string;
  createdAt: string;
};

export type BancaPattern = {
  banca: string;
  aliases: string[];
  status: string;
  questionMarkers: string[];
  alternativeMarkers: string[];
  textBaseRules: string[];
  statementRules: string[];
  imageRules: string[];
  layoutRules: string[];
  examples: string[];
  learnedInsights: string[];
  visualExamples: VisualExample[];
  cropLearnings: CropLearning[];
  updatedAt: string;
};

const patternDir = path.join(workspaceRoot, "config", "banca_patterns");
const patternAssetDir = path.join(patternDir, "assets");
const listFields = [
  "aliases",
  "questionMarkers",
  "alternativeMarkers",
  "textBaseRules",
  "statementRules",
  "imageRules",
  "layoutRules",
  "examples",
  "learnedInsights",
] as const;

const allowedImageTypes: Record<string, string> = {
  "image/png": ".png",
  "image/jpeg": ".jpg",
  "image/webp": ".webp",
  "image/gif": ".gif",
};

const imageTypeByExtension: Record<string, string> = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".gif": "image/gif",
};

function key(value: string) {
  return String(value || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

function asList(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value.map((item) => String(item || "").trim()).filter(Boolean);
  }
  if (typeof value === "string") {
    return value
      .split(/\r?\n/)
      .map((item) => item.trim())
      .filter(Boolean);
  }
  return [];
}

function asVisualExamples(value: unknown): VisualExample[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
    .map((item) => ({
      id: String(item.id || crypto.randomUUID()),
      role: String(item.role || "").trim(),
      label: String(item.label || "").trim(),
      notes: String(item.notes || "").trim(),
      filename: path.basename(String(item.filename || "")),
      url: String(item.url || "").trim(),
      mimeType: String(item.mimeType || "").trim(),
      size: Number(item.size || 0),
      createdAt: String(item.createdAt || new Date().toISOString()),
    }))
    .filter((item) => item.filename && item.url);
}

function asNumberList(value: unknown): number[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value.map((item) => Number(item)).filter((item) => Number.isFinite(item));
}

function asCropLearnings(value: unknown): CropLearning[] {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .filter((item): item is Record<string, unknown> => Boolean(item) && typeof item === "object")
    .map((item) => ({
      id: String(item.id || crypto.randomUUID()),
      sourcePdf: String(item.sourcePdf || "").trim(),
      page: Number(item.page || 0),
      assetId: String(item.assetId || "").trim(),
      codigoQuestao: String(item.codigoQuestao || "").trim(),
      oldBbox: asNumberList(item.oldBbox),
      newBbox: asNumberList(item.newBbox),
      pageWidth: Number(item.pageWidth || 0),
      pageHeight: Number(item.pageHeight || 0),
      deltaLeft: Number(item.deltaLeft || 0),
      deltaTop: Number(item.deltaTop || 0),
      deltaRight: Number(item.deltaRight || 0),
      deltaBottom: Number(item.deltaBottom || 0),
      horizontalPadding: Number(item.horizontalPadding || 0),
      verticalPadding: Number(item.verticalPadding || 0),
      layoutRule: String(item.layoutRule || "").trim(),
      createdAt: String(item.createdAt || new Date().toISOString()),
    }))
    .filter((item) => item.assetId && item.oldBbox.length === 4 && item.newBbox.length === 4);
}

function normalizePattern(raw: Record<string, unknown>): BancaPattern {
  const banca = String(raw.banca || "").trim();
  if (!banca) {
    throw new Error("Informe a banca para salvar o padrao.");
  }
  const pattern: BancaPattern = {
    banca,
    aliases: [],
    status: String(raw.status || "treinado_manual").trim() || "treinado_manual",
    questionMarkers: [],
    alternativeMarkers: [],
    textBaseRules: [],
    statementRules: [],
    imageRules: [],
    layoutRules: [],
    examples: [],
    learnedInsights: [],
    visualExamples: asVisualExamples(raw.visualExamples),
    cropLearnings: asCropLearnings(raw.cropLearnings),
    updatedAt: String(raw.updatedAt || new Date().toISOString()),
  };
  for (const field of listFields) {
    pattern[field] = asList(raw[field]);
  }
  return pattern;
}

async function readPatternFile(filePath: string): Promise<BancaPattern | null> {
  try {
    const raw = JSON.parse(await fs.readFile(filePath, "utf8")) as Record<string, unknown>;
    return normalizePattern(raw);
  } catch {
    return null;
  }
}

async function patternFiles() {
  try {
    const entries = await fs.readdir(patternDir, { withFileTypes: true });
    return entries.filter((entry) => entry.isFile() && entry.name.endsWith(".json")).map((entry) => path.join(patternDir, entry.name));
  } catch {
    return [];
  }
}

export async function listBancaPatterns() {
  const files = await patternFiles();
  const patterns = await Promise.all(files.map((file) => readPatternFile(file)));
  return patterns
    .filter((pattern): pattern is BancaPattern => Boolean(pattern))
    .map((pattern) => ({
      banca: pattern.banca,
      status: pattern.status,
      updatedAt: pattern.updatedAt,
      aliases: pattern.aliases,
      visualExamples: pattern.visualExamples.length,
    }))
    .sort((a, b) => a.banca.localeCompare(b.banca, "pt-BR"));
}

export async function getBancaPattern(banca: string): Promise<BancaPattern | null> {
  const wanted = key(banca);
  if (!wanted) {
    return null;
  }
  const direct = path.join(patternDir, `${wanted}.json`);
  const directPattern = await readPatternFile(direct);
  if (directPattern) {
    return directPattern;
  }
  for (const file of await patternFiles()) {
    const pattern = await readPatternFile(file);
    if (!pattern) {
      continue;
    }
    const names = [pattern.banca, ...pattern.aliases, path.basename(file, ".json")].map(key);
    if (names.includes(wanted)) {
      return pattern;
    }
  }
  return null;
}

export async function saveBancaPattern(raw: Record<string, unknown>): Promise<BancaPattern> {
  const pattern = normalizePattern(raw);
  const existing = await getBancaPattern(pattern.banca);
  if (!("visualExamples" in raw) && existing) {
    pattern.visualExamples = existing.visualExamples;
  }
  if (!("cropLearnings" in raw) && existing) {
    pattern.cropLearnings = existing.cropLearnings;
  }
  pattern.updatedAt = new Date().toISOString();
  await fs.mkdir(patternDir, { recursive: true });
  const filePath = path.join(patternDir, `${key(pattern.banca)}.json`);
  await fs.writeFile(filePath, `${JSON.stringify(pattern, null, 2)}\n`, "utf8");
  return pattern;
}

export function visualExampleFilePath(banca: string, filename: string) {
  const safeFilename = path.basename(filename);
  return path.join(patternAssetDir, key(banca), safeFilename);
}

export async function addBancaPatternImage(
  banca: string,
  file: { buffer: Buffer; originalname: string; mimetype: string; size: number },
  metadata: { role?: string; label?: string; notes?: string },
): Promise<BancaPattern> {
  const current = (await getBancaPattern(banca)) || normalizePattern({ banca });
  const extension = allowedImageTypes[file.mimetype];
  if (!extension) {
    throw new Error("Envie uma imagem PNG, JPG, WEBP ou GIF.");
  }

  const id = crypto.randomUUID();
  const filename = `${id}${extension}`;
  const dir = path.join(patternAssetDir, key(current.banca));
  await fs.mkdir(dir, { recursive: true });
  await fs.writeFile(path.join(dir, filename), file.buffer);

  const item: VisualExample = {
    id,
    role: String(metadata.role || "exemplo_visual").trim() || "exemplo_visual",
    label: String(metadata.label || file.originalname || "Exemplo visual").trim(),
    notes: String(metadata.notes || "").trim(),
    filename,
    url: `/api/banca-patterns/${encodeURIComponent(current.banca)}/images/${encodeURIComponent(filename)}`,
    mimeType: file.mimetype,
    size: file.size,
    createdAt: new Date().toISOString(),
  };
  current.visualExamples = [...current.visualExamples, item];
  return saveBancaPattern(current as unknown as Record<string, unknown>);
}

export async function addBancaCropLearning(
  banca: string,
  learning: Omit<CropLearning, "id" | "createdAt"> & { id?: string; createdAt?: string },
): Promise<BancaPattern> {
  const current = (await getBancaPattern(banca)) || normalizePattern({ banca });
  const item: CropLearning = {
    ...learning,
    id: learning.id || crypto.randomUUID(),
    createdAt: learning.createdAt || new Date().toISOString(),
  };
  const marker = [item.sourcePdf, item.assetId, item.oldBbox.join(","), item.newBbox.join(",")].join("|").toLowerCase();
  const alreadySaved = current.cropLearnings.some(
    (existing) => [existing.sourcePdf, existing.assetId, existing.oldBbox.join(","), existing.newBbox.join(",")].join("|").toLowerCase() === marker,
  );
  if (!alreadySaved) {
    current.cropLearnings = [...current.cropLearnings, item].slice(-120);
  }
  if (item.layoutRule && !current.layoutRules.includes(item.layoutRule)) {
    current.layoutRules = [...current.layoutRules, item.layoutRule].slice(-80);
  }
  return saveBancaPattern(current as unknown as Record<string, unknown>);
}

export async function addBancaPatternImageFromFile(
  banca: string,
  sourcePath: string,
  metadata: { role?: string; label?: string; notes?: string },
): Promise<BancaPattern> {
  const current = (await getBancaPattern(banca)) || normalizePattern({ banca });
  const extension = path.extname(sourcePath).toLowerCase();
  const mimeType = imageTypeByExtension[extension];
  if (!mimeType) {
    throw new Error("A imagem de revisao precisa ser PNG, JPG, WEBP ou GIF.");
  }

  const role = String(metadata.role || "imagem_cloudinary").trim() || "imagem_cloudinary";
  const label = String(metadata.label || path.basename(sourcePath) || "Exemplo visual").trim();
  const notes = String(metadata.notes || "").trim();
  const alreadySaved = current.visualExamples.some((item) => item.role === role && item.label === label && item.notes === notes);
  if (alreadySaved) {
    return current;
  }

  const id = crypto.randomUUID();
  const filename = `${id}${extension === ".jpeg" ? ".jpg" : extension}`;
  const dir = path.join(patternAssetDir, key(current.banca));
  await fs.mkdir(dir, { recursive: true });
  await fs.copyFile(sourcePath, path.join(dir, filename));
  const stat = await fs.stat(sourcePath);

  const item: VisualExample = {
    id,
    role,
    label,
    notes,
    filename,
    url: `/api/banca-patterns/${encodeURIComponent(current.banca)}/images/${encodeURIComponent(filename)}`,
    mimeType,
    size: stat.size,
    createdAt: new Date().toISOString(),
  };
  current.visualExamples = [...current.visualExamples, item];
  return saveBancaPattern(current as unknown as Record<string, unknown>);
}
