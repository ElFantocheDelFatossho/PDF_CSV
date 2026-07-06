import express from "express";
import crypto from "crypto";
import multer from "multer";
import path from "path";
import { existsSync } from "fs";
import fs from "fs/promises";
import { parse } from "csv-parse/sync";
import { createObjectCsvStringifier } from "csv-writer";
import { processCsvBuffer } from "./csvProcessor";
import {
  addBancaPatternImage,
  addBancaPatternImageFromFile,
  addBancaCropLearning,
  getBancaPattern,
  listBancaPatterns,
  saveBancaPattern,
  visualExampleFilePath,
} from "./bancaPatterns";
import { getCloudinaryStatus } from "./cloudinaryConfig";
import { projectRoot, workspaceRoot } from "./env";
import { annotateImageWithVision, getVisionStatus } from "./vision";
import {
  addReviewAssetImage,
  cancelPythonProcess,
  extractPdfToCsv,
  PdfExtractionLogEvent,
  PdfExtractionResult,
  PdfExtractorError,
  publishReviewedCsv,
  recropReviewAsset,
  removeReviewAssetImage,
} from "./pdfExtractor";
import { getDocumentAiStatus } from "./documentAiStatus";
import { criticalIssuePrefixes, statusCatalogPayload, statusIsCritical, statusReadyForExport } from "./reviewStatus";
import { jobStorePath, loadStoredJobs, persistJob } from "./jobStore";

const app = express();
const upload = multer({
  storage: multer.memoryStorage(),
  limits: {
    fileSize: 300 * 1024 * 1024,
  },
});
const patternImageUpload = multer({
  storage: multer.memoryStorage(),
  limits: {
    fileSize: 12 * 1024 * 1024,
  },
});

const publicDir = path.join(projectRoot, "public");
const lucideDir = path.join(projectRoot, "node_modules", "lucide", "dist", "umd");

function firstExistingPath(candidates: string[]) {
  return candidates.find((candidate) => existsSync(candidate)) || candidates[0];
}

const brandDir = firstExistingPath([path.join(publicDir, "brand"), path.join(workspaceRoot, "assets", "brand")]);
const themeLogoPath = firstExistingPath([
  path.join(publicDir, "theme", "logo.png"),
  path.join(workspaceRoot, "9576C22C-CCF3-4FB9-8477-9E798B6E3C00.PNG"),
]);
const themePalettePath = firstExistingPath([
  path.join(publicDir, "theme", "palette.png"),
  path.join(workspaceRoot, "7B1DD5B8-15A0-49A0-A36D-E3C57C9EE65B.PNG"),
]);
type JobLog = {
  id: number;
  at: string;
  source: "system" | "python" | "cloudinary" | "documentai" | "google" | "openai";
  level: "info" | "warn" | "error";
  message: string;
  detail?: string;
};

type PdfJob = {
  id: string;
  status: "queued" | "running" | "review" | "publishing" | "completed" | "failed";
  progress: number;
  filename: string;
  createdAt: string;
  updatedAt: string;
  logs: JobLog[];
  result?: PdfExtractionResult;
  bancaLearning?: Record<string, unknown>;
  error?: string;
  errorStatus?: number;
};

// Processo single-instance: este Map e a fonte viva dos jobs; o SQLite hidrata
// reinicios locais e nao e um mecanismo de coordenacao multi-instancia.
const jobs = new Map<string, PdfJob>();

const jobStatuses: PdfJob["status"][] = ["queued", "running", "review", "publishing", "completed", "failed"];

function normalizeJobStatus(status: string): PdfJob["status"] {
  return jobStatuses.includes(status as PdfJob["status"]) ? (status as PdfJob["status"]) : "failed";
}

function persistJobSnapshot(job: PdfJob) {
  try {
    persistJob(job);
  } catch (error) {
    console.warn("Persistencia SQLite do job falhou:", error instanceof Error ? error.message : String(error));
  }
}

for (const storedJob of loadStoredJobs()) {
  if (!storedJob.id) {
    continue;
  }
  jobs.set(storedJob.id, {
    id: storedJob.id,
    status: normalizeJobStatus(storedJob.status),
    progress: Number.isFinite(storedJob.progress) ? storedJob.progress : 0,
    filename: storedJob.filename || "processo.pdf",
    createdAt: storedJob.createdAt || nowIso(),
    updatedAt: storedJob.updatedAt || storedJob.createdAt || nowIso(),
    logs: Array.isArray(storedJob.logs) ? (storedJob.logs as JobLog[]) : [],
    result: storedJob.result as PdfExtractionResult | undefined,
    bancaLearning: storedJob.bancaLearning as Record<string, unknown> | undefined,
    error: storedJob.error || "",
  });
}

type AssetManifestRow = Record<string, string>;

function nowIso() {
  return new Date().toISOString();
}

function addJobLog(job: PdfJob, event: Omit<JobLog, "id" | "at">) {
  job.logs.push({
    id: job.logs.length + 1,
    at: nowIso(),
    ...event,
  });
  job.updatedAt = nowIso();
  persistJobSnapshot(job);
}

function setFailedJobState(job: PdfJob, error: unknown, message = "Processo falhou") {
  job.status = "failed";
  job.progress = 100;
  job.error = publicMessageForError(error);
  job.errorStatus = httpStatusForError(error);
  addJobLog(job, {
    source: "system",
    level: "error",
    message,
    detail: job.error,
  });
}

function logInternalError(context: string, error: unknown) {
  if (error instanceof PdfExtractorError) {
    console.error(`${context}: ${error.detail}`);
    return;
  }
  console.error(context, error);
}

function extractUnprocessablePdfMessage(error: unknown) {
  const raw = error instanceof Error ? error.message : String(error);
  const match = raw.match(/PdfUnprocessableError:\s*(.+)/i);
  if (match) {
    return match[1].trim();
  }
  if (/Nao foi possivel abrir o PDF|protegido por senha|nao contem paginas/i.test(raw)) {
    return raw.trim();
  }
  return "";
}

function httpStatusForError(error: unknown) {
  if (error instanceof PdfExtractorError) {
    return error.statusCode;
  }
  return extractUnprocessablePdfMessage(error) ? 422 : 500;
}

function publicMessageForError(error: unknown) {
  if (error instanceof PdfExtractorError) {
    return error.message;
  }
  return extractUnprocessablePdfMessage(error) || (error instanceof Error ? error.message : String(error));
}

function publicJob(job: PdfJob) {
  const reviewItems = sortedReviewItems(job);
  return {
    id: job.id,
    status: job.status,
    progress: job.progress,
    filename: job.filename,
    createdAt: job.createdAt,
    updatedAt: job.updatedAt,
    logs: job.logs,
    result: job.result
      ? {
          filename: job.result.filename,
          runDir: job.result.runDir,
          audit: job.result.audit,
          layoutSummary: job.result.layoutSummary,
          assetAssociation: job.result.assetAssociation,
          reviewSummary: job.result.reviewSummary,
          reviewItems,
          published: job.result.published,
          bancaLearning: job.bancaLearning || null,
          localExport: job.result.localExport,
          csvPreview: job.result.csv.split(/\r?\n/).slice(0, 10).join("\n"),
          csvReady: Boolean(job.result.csv),
          csv: job.result.published ? job.result.csv : "",
        }
      : null,
    error: job.error || "",
  };
}

function reviewCriticalIssueCount(result: PdfExtractionResult | undefined) {
  if (!result?.reviewSummary || typeof result.reviewSummary !== "object") {
    return 0;
  }
  const summary = result.reviewSummary as { critical_issues?: unknown };
  const explicit = Number(summary.critical_issues || 0);
  if (Number.isFinite(explicit) && explicit > 0) {
    return explicit;
  }
  return (result.reviewItems || []).filter((item) => {
    const status = String(item.review_status || "");
    const issues = String(item.issues || "");
    const prefixes = criticalIssuePrefixes();
    return statusIsCritical(status) || prefixes.some((prefix) => issues.split(" | ").some((issue) => issue.trim().startsWith(prefix)));
  }).length;
}

async function readFirstJsonlRecord(filePath: string): Promise<Record<string, unknown> | null> {
  try {
    const raw = await fs.readFile(filePath, "utf8");
    const line = raw.split(/\r?\n/).find((item) => item.trim());
    return line ? JSON.parse(line) : null;
  } catch {
    return null;
  }
}

function sanitizeExportName(value: string, fallback = "SEM_BANCA") {
  const safe = value
    .normalize("NFKD")
    .replace(/[^\w .-]+/g, "_")
    .replace(/\s+/g, " ")
    .replace(/^[-_.\s]+|[-_.\s]+$/g, "")
    .slice(0, 120);
  return safe || fallback;
}

function uniqueTextLines(values: string[]) {
  const seen = new Set<string>();
  const result: string[] = [];
  for (const value of values) {
    const line = String(value || "").trim();
    const marker = line.toLowerCase();
    if (!line || seen.has(marker)) {
      continue;
    }
    seen.add(marker);
    result.push(line);
  }
  return result;
}

const CSV_COLUMNS = [
  "codigo_questao",
  "banca",
  "aplicacao",
  "categoria",
  "subcategoria",
  "assunto",
  "competencia",
  "habilidade",
  "dificuldade",
  "enunciado",
  "texto_complementar_html",
  "resolucao_html",
  "imagem_url",
  "alternativa_a",
  "alternativa_b",
  "alternativa_c",
  "alternativa_d",
  "alternativa_e",
  "alternativa_correta",
] as const;

type CsvColumn = (typeof CSV_COLUMNS)[number];
type QuestionJson = Record<string, unknown>;

const editableQuestionFiles = [
  "questions_enriched.jsonl",
  "questions_platform.jsonl",
  "questions_published.jsonl",
  "questions.jsonl",
];

function asText(value: unknown) {
  return typeof value === "string" ? value : value == null ? "" : String(value);
}

function questionCode(record: QuestionJson) {
  return asText(record.codigo_questao).trim();
}

function questionNumber(record: Record<string, unknown>) {
  const original = asText(record.numero_original).trim();
  if (/^\d+$/.test(original)) {
    return Number(original);
  }
  const code = firstRecordString(record, ["codigo_questao", "codigo", "question_code"]);
  const match = code.match(/Q(\d{1,4})\b/i);
  return match ? Number(match[1]) : 99999;
}

function questionPage(record: Record<string, unknown>) {
  const page = Number(record.pagina || record.page || 0);
  return Number.isFinite(page) ? page : 0;
}

function sortQuestionRecords<T extends Record<string, unknown>>(records: T[]) {
  return [...records].sort((left, right) => {
    const leftNumber = questionNumber(left);
    const rightNumber = questionNumber(right);
    if (leftNumber !== rightNumber) {
      return leftNumber - rightNumber;
    }
    const leftPage = questionPage(left);
    const rightPage = questionPage(right);
    if (leftPage !== rightPage) {
      return leftPage - rightPage;
    }
    return firstRecordString(left, ["codigo_questao", "codigo", "question_code"]).localeCompare(
      firstRecordString(right, ["codigo_questao", "codigo", "question_code"]),
    );
  });
}

function sortedReviewItems(job: PdfJob | undefined) {
  return sortQuestionRecords(job?.result?.reviewItems || []);
}

function questionAlternatives(record: QuestionJson): Record<string, string> {
  const alternatives = record.alternativas;
  if (!alternatives || typeof alternatives !== "object" || Array.isArray(alternatives)) {
    return {};
  }
  return Object.fromEntries(
    Object.entries(alternatives as Record<string, unknown>).map(([key, value]) => [key.toUpperCase(), asText(value)]),
  );
}

function publicImageUrl(record: QuestionJson) {
  const raw = record.imagem_url;
  const values = Array.isArray(raw) ? raw : [raw];
  return values.map((value) => asText(value).trim()).find((value) => /^https?:\/\//i.test(value)) || "";
}

function questionToPlatformRow(record: QuestionJson): Record<CsvColumn, string> {
  const alternatives = questionAlternatives(record);
  return {
    codigo_questao: questionCode(record),
    banca: asText(record.banca),
    aplicacao: asText(record.aplicacao),
    categoria: asText(record.taxonomia_area || record.categoria),
    subcategoria: asText(record.taxonomia_disciplina || record.subcategoria),
    assunto: asText(record.taxonomia_assunto || record.assunto),
    competencia: asText(record.competencia),
    habilidade: asText(record.habilidade),
    dificuldade: asText(record.dificuldade),
    enunciado: asText(record.enunciado),
    texto_complementar_html: asText(record.texto_complementar || record.texto_complementar_html),
    resolucao_html: asText(record.resolucao_html),
    imagem_url: publicImageUrl(record),
    alternativa_a: alternatives.A || "",
    alternativa_b: alternatives.B || "",
    alternativa_c: alternatives.C || "",
    alternativa_d: alternatives.D || "",
    alternativa_e: alternatives.E || "",
    alternativa_correta: asText(record.resposta_correta || record.alternativa_correta).trim().toUpperCase().slice(0, 1),
  };
}

function questionReadyForExport(record: QuestionJson) {
  const status = asText(record.status_validacao || record.review_status).trim().toLowerCase();
  return statusReadyForExport(status);
}

function csvStringForRows(records: QuestionJson[]) {
  const csvStringifier = createObjectCsvStringifier({
    header: CSV_COLUMNS.map((key) => ({ id: key, title: key })),
    fieldDelimiter: ";",
  });
  const rows = sortQuestionRecords(records).map(questionToPlatformRow);
  const csv = csvStringifier.getHeaderString() + csvStringifier.stringifyRecords(rows);
  return csv.startsWith("\uFEFF") ? csv : `\uFEFF${csv}`;
}

function csvLineForRecord(record: QuestionJson) {
  const csvStringifier = createObjectCsvStringifier({
    header: CSV_COLUMNS.map((key) => ({ id: key, title: key })),
    fieldDelimiter: ";",
  });
  return csvStringifier.stringifyRecords([questionToPlatformRow(record)]).trimEnd();
}

async function readJsonlRecords(filePath: string): Promise<QuestionJson[]> {
  const raw = await fs.readFile(filePath, "utf8");
  const records = raw
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => JSON.parse(line) as QuestionJson);
  return sortQuestionRecords(records);
}

async function writeJsonlRecords(filePath: string, records: QuestionJson[]) {
  const body = sortQuestionRecords(records).map((record) => JSON.stringify(record)).join("\n");
  await fs.writeFile(filePath, `${body}${body ? "\n" : ""}`, "utf8");
}

async function existingQuestionJsonlFiles(runDir: string) {
  const files: string[] = [];
  for (const fileName of editableQuestionFiles) {
    const filePath = path.join(runDir, fileName);
    try {
      await fs.access(filePath);
      files.push(filePath);
    } catch {
      // arquivo opcional
    }
  }
  return files;
}

async function readPreferredQuestions(runDir: string) {
  const files = await existingQuestionJsonlFiles(runDir);
  if (!files.length) {
    return { filePath: "", records: [] as QuestionJson[] };
  }
  const filePath = files[0];
  return { filePath, records: await readJsonlRecords(filePath) };
}

function updateQuestionRecord(record: QuestionJson, updates: QuestionJson) {
  const next: QuestionJson = { ...record };
  let editedContent = false;
  let changedStatus = false;
  for (const field of [
    "enunciado",
    "texto_complementar",
    "resolucao_html",
    "resposta_correta",
    "taxonomia_area",
    "taxonomia_disciplina",
    "taxonomia_assunto",
    "competencia",
    "habilidade",
    "dificuldade",
  ]) {
    if (field in updates) {
      next[field] = asText(updates[field]);
      editedContent = true;
    }
  }
  if ("status_validacao" in updates) {
    next.status_validacao = asText(updates.status_validacao).trim();
    changedStatus = true;
  }
  if (updates.alternativas && typeof updates.alternativas === "object" && !Array.isArray(updates.alternativas)) {
    const incoming = updates.alternativas as Record<string, unknown>;
    next.alternativas = {
      ...questionAlternatives(record),
      ...Object.fromEntries(Object.entries(incoming).map(([key, value]) => [key.toUpperCase(), asText(value)])),
    };
    editedContent = true;
  }
  if (editedContent || changedStatus) {
    const statusNote = questionReadyForExport(next)
      ? "questao marcada como pronta para exportacao"
      : "questao marcada para revisao";
    const notes = uniqueTextLines([
      asText(next.observacoes),
      editedContent ? "questao editada manualmente na revisao" : "",
      changedStatus ? statusNote : "",
    ]);
    next.observacoes = notes.join("; ");
  }
  return next;
}

function applyQuestionUpdates(records: QuestionJson[], code: string, updates: QuestionJson) {
  let updatedRecord: QuestionJson | null = null;
  let changed = false;
  const nextRecords = records.map((record) => {
    if (questionCode(record) !== code) {
      return record;
    }
    changed = true;
    const next = updateQuestionRecord(record, updates);
    updatedRecord = next;
    return next;
  });
  return { changed, nextRecords, updatedRecord };
}

async function rewriteQuestionFile(filePath: string, code: string, updates: QuestionJson) {
  const records = await readJsonlRecords(filePath);
  const { changed, nextRecords, updatedRecord } = applyQuestionUpdates(records, code, updates);
  if (changed) {
    await writeJsonlRecords(filePath, nextRecords);
  }
  return { changed, updatedRecord };
}

async function persistEditedQuestion(job: PdfJob, code: string, updates: QuestionJson) {
  if (!job.result) {
    throw new Error("Revisao ainda nao esta pronta.");
  }
  const files = await existingQuestionJsonlFiles(job.result.runDir);
  if (!files.length) {
    throw new Error("Nao encontrei arquivos de questoes para editar.");
  }

  let updatedRecord: QuestionJson | null = null;
  for (const filePath of files) {
    const rewritten = await rewriteQuestionFile(filePath, code, updates);
    if (rewritten.updatedRecord) {
      updatedRecord = rewritten.updatedRecord;
    }
  }

  if (!updatedRecord) {
    throw new Error("Questao nao encontrada para edicao.");
  }

  const preferred = await readPreferredQuestions(job.result.runDir);
  const csv = csvStringForRows(preferred.records);
  await fs.writeFile(path.join(job.result.runDir, "questoes_para_banco.csv"), csv, "utf8");
  job.result = {
    ...job.result,
    csv,
    published: false,
  };
  job.status = "review";
  return updatedRecord;
}

function firstRecordString(record: Record<string, unknown>, fields: string[]) {
  for (const field of fields) {
    const value = record[field];
    if (typeof value === "string" && value.trim()) {
      return value.trim();
    }
  }
  return "";
}

function objectNumber(value: unknown, field: string) {
  if (!value || typeof value !== "object") {
    return 0;
  }
  const numberValue = Number((value as Record<string, unknown>)[field]);
  return Number.isFinite(numberValue) ? numberValue : 0;
}

async function inferBancaName(job: PdfJob) {
  const reviewItem = job.result?.reviewItems?.find((item) => typeof item.banca === "string" && item.banca.trim());
  if (reviewItem && typeof reviewItem.banca === "string") {
    return sanitizeExportName(reviewItem.banca, "SEM_BANCA");
  }
  if (job.result?.runDir) {
    for (const fileName of [
      "questions_published.jsonl",
      "questions_enriched.jsonl",
      "questions_platform.jsonl",
      "questions.jsonl",
      "questions_rejeitadas.jsonl",
    ]) {
      const record = await readFirstJsonlRecord(path.join(job.result.runDir, fileName));
      const banca = typeof record?.banca === "string" ? record.banca.trim() : "";
      if (banca) {
        return sanitizeExportName(banca, "SEM_BANCA");
      }
    }
  }
  return sanitizeExportName(path.basename(job.filename, path.extname(job.filename)).split(/[_\s-]+/)[0] || "", "SEM_BANCA");
}

function jobPatternMemoryLine(job: PdfJob, banca: string) {
  const result = job.result;
  const items = result?.reviewItems || [];
  const codes = items.map((item) => firstRecordString(item, ["codigo_questao", "codigo", "question_code"])).filter(Boolean).slice(0, 10);
  const totalQuestions =
    objectNumber(result?.reviewSummary, "total_questions") || objectNumber(result?.audit, "total_questions") || items.length;
  const questionsWithImages = objectNumber(result?.reviewSummary, "questions_with_images");
  const blockedAssets =
    objectNumber(result?.assetAssociation && typeof result.assetAssociation === "object" ? (result.assetAssociation as Record<string, unknown>).summary : null, "blocked_assets") ||
    objectNumber(result?.audit && typeof result.audit === "object" ? (result.audit as Record<string, unknown>).image_association : null, "blocked_assets");
  const pieces = [
    `PDF ${job.filename}: banca revisada como ${banca}`,
    totalQuestions ? `${totalQuestions} questoes detectadas` : "",
    questionsWithImages ? `${questionsWithImages} com imagem` : "",
    blockedAssets ? `${blockedAssets} imagens sem dono seguro` : "",
    codes.length ? `amostras ${codes.join(", ")}` : "",
  ].filter(Boolean);
  return pieces.join("; ");
}

function mergePatternField(existing: Record<string, unknown>, field: string, additions: string[]) {
  const current = Array.isArray(existing[field]) ? ((existing[field] as string[]) || []) : [];
  return uniqueTextLines([...current, ...additions]);
}

async function buildAutomaticBancaLearning(job: PdfJob, banca: string) {
  const preferred = job.result?.runDir ? await readPreferredQuestions(job.result.runDir) : { records: [] as QuestionJson[] };
  const records = preferred.records;
  const items = job.result?.reviewItems || [];
  const totalQuestions =
    objectNumber(job.result?.reviewSummary, "total_questions") || objectNumber(job.result?.audit, "total_questions") || records.length || items.length;
  const withImages =
    objectNumber(job.result?.reviewSummary, "questions_with_images") ||
    records.filter((record) => Array.isArray(record.imagem_url) && record.imagem_url.length).length;
  const blockedAssets =
    objectNumber(job.result?.assetAssociation && typeof job.result.assetAssociation === "object" ? (job.result.assetAssociation as Record<string, unknown>).summary : null, "blocked_assets") ||
    objectNumber(job.result?.audit && typeof job.result.audit === "object" ? (job.result.audit as Record<string, unknown>).image_association : null, "blocked_assets");
  const sampleCodes = uniqueTextLines(records.map(questionCode).filter(Boolean)).slice(0, 10);
  const textBaseCount = records.filter((record) => asText(record.texto_complementar || record.texto_complementar_html).trim()).length;
  const usesAlternativeE = records.some((record) => Boolean(questionAlternatives(record).E?.trim()));
  const pages = uniqueTextLines(records.map((record) => asText(record.pagina)).filter(Boolean)).slice(0, 12);

  const questionMarkers = [
    sampleCodes.length ? `Codigos extraidos nesta prova: ${sampleCodes.join(", ")}.` : "",
    pages.length ? `Questoes detectadas nas paginas ${pages.join(", ")}.` : "",
  ];
  const alternativeMarkers = [
    usesAlternativeE ? "A prova usa alternativas A-E nas questoes objetivas." : "A prova usa alternativas A-D em pelo menos parte das questoes objetivas.",
  ];
  const textBaseRules = [
    textBaseCount ? `${textBaseCount} questao(oes) possuem texto-base/texto complementar; manter esse bloco junto da questao.` : "",
  ];
  const imageRules = [
    withImages ? `${withImages} questao(oes) foram detectadas com imagem.` : "",
    "Se uma questao tiver mais de uma imagem, agrupar tudo em uma unica imagem antes do Cloudinary.",
    "Ignorar logos, cabecalhos, rodapes e marcas repetidas da prova.",
  ];
  const layoutRules = [
    blockedAssets ? `${blockedAssets} asset(s) ficaram sem dono seguro; exigir revisao antes de associar a questao.` : "",
    "Nao misturar imagem, texto-base ou alternativas de questoes vizinhas.",
  ];
  const examples = [jobPatternMemoryLine(job, banca)];
  const learnedInsights = [
    `Aprendi ${totalQuestions || records.length} questao(oes) para ${banca}.`,
    withImages ? `Detectei ${withImages} questao(oes) com imagem.` : "Nao detectei imagem segura em questoes desta execucao.",
    textBaseCount ? `Detectei ${textBaseCount} texto(s)-base para preservar junto das questoes.` : "Nao detectei texto-base estruturado nesta execucao.",
    blockedAssets ? `${blockedAssets} imagem(ns) ficaram sem dono seguro e nao devem ser usadas por chute.` : "Nao houve imagem bloqueada sem dono seguro no resumo atual.",
    "O aprendizado e opcional: revisar a banca nao bloqueia salvar ou baixar o CSV.",
  ];

  return {
    questionMarkers: uniqueTextLines(questionMarkers),
    alternativeMarkers: uniqueTextLines(alternativeMarkers),
    textBaseRules: uniqueTextLines(textBaseRules),
    imageRules: uniqueTextLines(imageRules),
    layoutRules: uniqueTextLines(layoutRules),
    examples: uniqueTextLines(examples),
    learnedInsights: uniqueTextLines(learnedInsights),
  };
}

async function runAutomaticBancaLearning(job: PdfJob) {
  if (!job.result) {
    return;
  }
  try {
    const banca = await inferBancaName(job);
    const existing = (await getBancaPattern(banca)) || { banca };
    const learned = await buildAutomaticBancaLearning(job, banca);
    const saved = await saveBancaPattern({
      ...existing,
      banca,
      status: asText((existing as Record<string, unknown>).status) || "aprendido_automatico",
      questionMarkers: mergePatternField(existing as Record<string, unknown>, "questionMarkers", learned.questionMarkers),
      alternativeMarkers: mergePatternField(existing as Record<string, unknown>, "alternativeMarkers", learned.alternativeMarkers),
      textBaseRules: mergePatternField(existing as Record<string, unknown>, "textBaseRules", learned.textBaseRules),
      imageRules: mergePatternField(existing as Record<string, unknown>, "imageRules", learned.imageRules),
      layoutRules: mergePatternField(existing as Record<string, unknown>, "layoutRules", learned.layoutRules),
      examples: mergePatternField(existing as Record<string, unknown>, "examples", learned.examples),
      learnedInsights: mergePatternField(existing as Record<string, unknown>, "learnedInsights", learned.learnedInsights),
    });
    job.bancaLearning = {
      banca: saved.banca,
      learnedInsights: saved.learnedInsights,
      updatedAt: saved.updatedAt,
    };
    addJobLog(job, {
      source: "system",
      level: "info",
      message: "Banca aprendida automaticamente",
      detail: `${saved.banca}; ${learned.learnedInsights.length} insight(s) gerado(s)`,
    });
  } catch (error) {
    addJobLog(job, {
      source: "system",
      level: "warn",
      message: "Aprendizado automatico da banca falhou",
      detail: error instanceof Error ? error.message : String(error),
    });
  }
}

function roundedNumber(value: number) {
  return Math.round(value * 100) / 100;
}

function formatBbox(values: number[]) {
  return values.map((value) => roundedNumber(value).toFixed(1)).join(", ");
}

function cropLayoutRule(job: PdfJob, codigoQuestao: string, horizontalPadding: number, verticalPadding: number) {
  const questionLabel = codigoQuestao ? ` em ${codigoQuestao}` : "";
  return [
    `Aprendido por recorte manual${questionLabel} (${job.filename}):`,
    `ao detectar visual da questao, expandir a busca do crop em ate ${roundedNumber(horizontalPadding)} pt na horizontal`,
    `e ${roundedNumber(verticalPadding)} pt na vertical antes de fechar o asset.`,
  ].join(" ");
}

async function saveCropLearning(
  job: PdfJob,
  item: Record<string, unknown> | undefined,
  asset: AssetManifestRow | undefined,
  assetId: string,
  oldBbox: number[],
  newBbox: number[],
) {
  if (!job.result || oldBbox.length !== 4 || newBbox.length !== 4) {
    return;
  }
  const deltaLeft = Math.max(0, oldBbox[0] - newBbox[0]);
  const deltaTop = Math.max(0, oldBbox[1] - newBbox[1]);
  const deltaRight = Math.max(0, newBbox[2] - oldBbox[2]);
  const deltaBottom = Math.max(0, newBbox[3] - oldBbox[3]);
  const horizontalPadding = Math.max(deltaLeft, deltaRight);
  const verticalPadding = Math.max(deltaTop, deltaBottom);
  const meaningfulChange = Math.max(horizontalPadding, verticalPadding) >= 1;
  if (!meaningfulChange) {
    return;
  }

  const banca = await inferBancaName(job);
  const codigoQuestao = firstRecordString(item || {}, ["codigo_questao", "codigo", "question_code"]);
  const page = Number(item?.pagina || asset?.page || 0);
  const pageWidth = Number(asset?.page_width || item?.page_width || 0);
  const pageHeight = Number(asset?.page_height || item?.page_height || 0);
  const layoutRule = cropLayoutRule(job, codigoQuestao, horizontalPadding, verticalPadding);

  await addBancaCropLearning(banca, {
    sourcePdf: job.filename,
    page: Number.isFinite(page) ? page : 0,
    assetId,
    codigoQuestao,
    oldBbox: oldBbox.map(roundedNumber),
    newBbox: newBbox.map(roundedNumber),
    pageWidth: Number.isFinite(pageWidth) ? roundedNumber(pageWidth) : 0,
    pageHeight: Number.isFinite(pageHeight) ? roundedNumber(pageHeight) : 0,
    deltaLeft: roundedNumber(deltaLeft),
    deltaTop: roundedNumber(deltaTop),
    deltaRight: roundedNumber(deltaRight),
    deltaBottom: roundedNumber(deltaBottom),
    horizontalPadding: roundedNumber(horizontalPadding),
    verticalPadding: roundedNumber(verticalPadding),
    layoutRule,
  });
  addJobLog(job, {
    source: "system",
    level: "info",
    message: "Corte aprendido",
    detail: `${banca}; ${codigoQuestao || assetId}; bbox ${formatBbox(oldBbox)} -> ${formatBbox(newBbox)}`,
  });
}

async function readAssetManifest(runDir: string): Promise<AssetManifestRow[]> {
  try {
    const raw = await fs.readFile(path.join(runDir, "assets_manifest.csv"), "utf8");
    return parse(raw, {
      bom: true,
      columns: true,
      delimiter: ";",
      skip_empty_lines: true,
    }) as AssetManifestRow[];
  } catch {
    return [];
  }
}

function parseBbox(value: unknown): number[] {
  if (Array.isArray(value)) {
    return value.map((item) => Number(item)).filter((item) => Number.isFinite(item));
  }
  if (typeof value !== "string" || !value.trim()) {
    return [];
  }
  try {
    const parsed = JSON.parse(value);
    return Array.isArray(parsed) ? parsed.map((item) => Number(item)).filter((item) => Number.isFinite(item)) : [];
  } catch {
    return value
      .split(",")
      .map((item) => Number(item.trim()))
      .filter((item) => Number.isFinite(item));
  }
}

function safeReviewPath(job: PdfJob, filePath: string, allowedSubdir = "") {
  if (!job.result || !filePath) {
    return "";
  }
  const resolved = path.resolve(filePath);
  const allowedRoot = path.resolve(job.result.runDir, allowedSubdir);
  return resolved.startsWith(allowedRoot) ? resolved : "";
}

function parseJobPageOptions(body: Record<string, unknown>) {
  const startPage = Number.parseInt(String(body.startPage || ""), 10);
  const limitPages = Number.parseInt(String(body.limitPages || ""), 10);
  return {
    startPage: Number.isFinite(startPage) ? startPage : undefined,
    limitPages: Number.isFinite(limitPages) ? limitPages : undefined,
  };
}

function logPdfJobRuntimeStatus(job: PdfJob) {
  const cloudinary = getCloudinaryStatus();
  const vision = getVisionStatus();
  const documentAi = getDocumentAiStatus();
  const geminiConfigured = Boolean(process.env.GEMINI_API_KEY?.trim());
  const openaiConfigured = Boolean(process.env.OPENAI_API_KEY?.trim());
  const geminiModel = process.env.GEMINI_MODEL?.trim() || "gemini-3.1-flash-lite";
  const openaiModel = process.env.OPENAI_MODEL?.trim() || "gpt-5.4-nano";

  addJobLog(job, {
    source: "cloudinary",
    level: cloudinary.configured ? "info" : "error",
    message: "Credenciais Cloudinary",
    detail: cloudinary.configured ? `modo ${cloudinary.mode}` : "nao configurado",
  });
  addJobLog(job, {
    source: "google",
    level: geminiConfigured ? "info" : "error",
    message: "Credenciais Gemini",
    detail: geminiConfigured
      ? `modelo ${geminiModel}; limite local ${process.env.GEMINI_REQUESTS_PER_MINUTE || 4} rpm; workers ${process.env.GEMINI_WORKERS || 1}; timeout ${process.env.GEMINI_TIMEOUT_SECONDS || 90}s; retries ${process.env.GEMINI_RETRY_DELAYS_SECONDS || "20,45,90"}s`
      : "GEMINI_API_KEY ausente",
  });
  addJobLog(job, {
    source: "openai",
    level: openaiConfigured ? "info" : "warn",
    message: "Credenciais OpenAI",
    detail: openaiConfigured
      ? `modelo ${openaiModel}; limite local ${process.env.OPENAI_REQUESTS_PER_MINUTE || 60} rpm; workers ${process.env.OPENAI_WORKERS || 1}; timeout ${process.env.OPENAI_TIMEOUT_SECONDS || 90}s`
      : "OPENAI_API_KEY ausente",
  });
  addJobLog(job, {
    source: "documentai",
    level: documentAi.configured ? "info" : "warn",
    message: "Google Document AI",
    detail: documentAi.configured
      ? `processor ${documentAi.processorId}; regiao ${documentAi.location}; auth ${documentAi.authMode}`
      : `faltam ${documentAi.missing.join(", ") || "configuracao"}`,
  });
  addJobLog(job, {
    source: "google",
    level: vision.configured ? "info" : "warn",
    message: "Google Vision",
    detail: `OCR dedicado em modo ${vision.authMode}`,
  });
}

function updateJobProgressFromExtractionEvent(job: PdfJob, event: PdfExtractionLogEvent): void {
  if (event.source === "python") {
    job.progress = Math.max(job.progress, 35);
  }
  if (event.source === "google") {
    job.progress = Math.max(job.progress, 45);
  }
  if (event.source === "cloudinary") {
    job.progress = Math.max(job.progress, 85);
  }
  // Progresso real durante enriquecimento: "IA Gemini: enriquecendo questoes 1-4 de 90"
  if ((event.source === "python" || event.source === "google" || event.source === "openai") && event.message) {
    const match = event.message.match(/enriquecendo questoes (\d+)-\d+ de (\d+)/);
    if (match) {
      const start = parseInt(match[1], 10);
      const total = parseInt(match[2], 10);
      if (total > 0) {
        const enrichProgress = Math.round(45 + 40 * (start / total));
        job.progress = Math.max(job.progress, enrichProgress);
      }
    }
  }
}

function finishPdfJobWithResult(job: PdfJob, result: PdfExtractionResult) {
  job.result = result;
  job.status = result.published ? "completed" : "review";
  job.progress = result.published ? 100 : 92;
  addJobLog(job, {
    source: "system",
    level: "info",
    message: result.published ? "CSV pronto" : "Aguardando revisao",
    detail: result.published
      ? "Arquivo disponivel para download"
      : "Confira os cortes locais antes de salvar o CSV cru",
  });
}

function shouldSkipAutomaticBancaLearning() {
  return process.env.NODE_ENV === "test" || process.env.PROVAS_AI_DISABLE_AUTOMATIC_BANCA_LEARNING === "1";
}

function scheduleAutomaticBancaLearning(job: PdfJob) {
  if (shouldSkipAutomaticBancaLearning()) {
    return;
  }

  setImmediate(() => {
    runAutomaticBancaLearning(job).catch((error) => {
      addJobLog(job, {
        source: "system",
        level: "warn",
        message: "Aprendizado automatico da banca falhou",
        detail: error instanceof Error ? error.message : String(error),
      });
    });
  });
}

async function runPdfJob(job: PdfJob, file: Express.Multer.File, body: Record<string, unknown>) {
  if (job.status !== "queued") {
    return;
  }

  const { startPage, limitPages } = parseJobPageOptions(body);

  try {
    job.status = "running";
    job.progress = 8;
    job.updatedAt = nowIso();
    addJobLog(job, {
      source: "system",
      level: "info",
      message: "Processo iniciado",
      detail: job.filename,
    });
    logPdfJobRuntimeStatus(job);

    const result = await extractPdfToCsv({
      pdfBuffer: file.buffer,
      originalName: file.originalname,
      jobId: job.id,
      startPage,
      limitPages,
      logger: (event) => {
        updateJobProgressFromExtractionEvent(job, event);
        addJobLog(job, event);
      },
    });

    finishPdfJobWithResult(job, result);
    scheduleAutomaticBancaLearning(job);
  } catch (error) {
    logInternalError(`Falha no job ${job.id}`, error);
    setFailedJobState(job, error);
  }
}

function startPdfJob(job: PdfJob, file: Express.Multer.File, body: Record<string, unknown>) {
  setImmediate(() => {
    if (job.status !== "queued") {
      return;
    }
    runPdfJob(job, file, body).catch((error) => {
      setFailedJobState(job, error);
    });
  });
}

export function clearJobsForTests() {
  jobs.clear();
}

export function setJobForTests(job: PdfJob) {
  jobs.set(job.id, job);
}

export function getJobForTests(jobId: string) {
  return jobs.get(jobId);
}

app.use(express.json());
app.use(express.urlencoded({ extended: true }));
app.use((_request, response, next) => {
  response.setHeader("Cache-Control", "no-store");
  next();
});
app.use(express.static(publicDir));
app.use("/vendor/lucide", express.static(lucideDir));
app.use("/brand", express.static(brandDir));

app.get("/theme/logo.png", (_request, response) => {
  response.sendFile(themeLogoPath);
});

app.get("/theme/palette.png", (_request, response) => {
  response.sendFile(themePalettePath);
});

app.get("/api/banca-patterns", async (_request, response) => {
  response.json({ patterns: await listBancaPatterns() });
});

app.get("/api/banca-patterns/:banca", async (request, response) => {
  const pattern = await getBancaPattern(request.params.banca);
  if (!pattern) {
    response.status(404).json({ message: "Padrao de banca ainda nao treinado." });
    return;
  }
  response.json(pattern);
});

app.post("/api/banca-patterns", async (request, response) => {
  try {
    const pattern = await saveBancaPattern(request.body as Record<string, unknown>);
    response.json(pattern);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(400).json({ message });
  }
});

app.post("/api/banca-patterns/:banca/images", patternImageUpload.single("image"), async (request, response) => {
  if (!request.file) {
    response.status(400).json({ message: "Envie uma imagem para anexar ao treino." });
    return;
  }
  try {
    const banca = String(request.params.banca || "");
    const pattern = await addBancaPatternImage(banca, request.file, {
      role: typeof request.body.role === "string" ? request.body.role : "",
      label: typeof request.body.label === "string" ? request.body.label : "",
      notes: typeof request.body.notes === "string" ? request.body.notes : "",
    });
    response.json(pattern);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(400).json({ message });
  }
});

app.get("/api/banca-patterns/:banca/images/:filename", async (request, response) => {
  const filePath = visualExampleFilePath(String(request.params.banca || ""), String(request.params.filename || ""));
  try {
    await fs.access(filePath);
    response.sendFile(filePath);
  } catch {
    response.status(404).json({ message: "Imagem de treino nao encontrada." });
  }
});

app.get("/api/status", (_request, response) => {
  response.json({
    cloudinary: getCloudinaryStatus(),
    documentAi: getDocumentAiStatus(),
    vision: getVisionStatus(),
    gemini: {
      configured: Boolean(process.env.GEMINI_API_KEY?.trim()),
      model: process.env.GEMINI_MODEL?.trim() || "gemini-3.1-flash-lite",
      requestsPerMinute: Number(process.env.GEMINI_REQUESTS_PER_MINUTE || 4),
      workers: Number(process.env.GEMINI_WORKERS || 1),
      timeoutSeconds: Number(process.env.GEMINI_TIMEOUT_SECONDS || 90),
      retryDelaysSeconds: process.env.GEMINI_RETRY_DELAYS_SECONDS || "20,45,90",
    },
    openai: {
      configured: Boolean(process.env.OPENAI_API_KEY?.trim()),
      model: process.env.OPENAI_MODEL?.trim() || "gpt-5.4-nano",
      requestsPerMinute: Number(process.env.OPENAI_REQUESTS_PER_MINUTE || 60),
      workers: Number(process.env.OPENAI_WORKERS || 1),
      timeoutSeconds: Number(process.env.OPENAI_TIMEOUT_SECONDS || 90),
    },
    jobStore: {
      configured: true,
      path: jobStorePath(),
      loadedJobs: jobs.size,
    },
  });
});

app.get("/api/review-statuses", (_request, response) => {
  response.json(statusCatalogPayload());
});

app.post("/api/process-csv", upload.single("csv"), async (request, response) => {
  if (!request.file) {
    response.status(400).json({ message: "Envie um arquivo CSV." });
    return;
  }

  try {
    const result = await processCsvBuffer(request.file.buffer, {
      baseDir: projectRoot,
      logger: (message) => console.log(message),
    });
    const safeBaseName = path.basename(request.file.originalname, path.extname(request.file.originalname));

    response.json({
      filename: `${safeBaseName || "template"}_atualizado.csv`,
      stats: result.stats,
      csv: result.csv,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(500).json({ message });
  }
});

app.post("/api/pdf-to-csv", upload.single("pdf"), async (request, response) => {
  if (!request.file) {
    response.status(400).json({ message: "Envie um PDF." });
    return;
  }

  if (!request.file.originalname.toLowerCase().endsWith(".pdf")) {
    response.status(400).json({ message: "O arquivo precisa ser PDF." });
    return;
  }

  const startPage = Number.parseInt(String(request.body.startPage || ""), 10);
  const limitPages = Number.parseInt(String(request.body.limitPages || ""), 10);

  try {
    const result = await extractPdfToCsv({
      pdfBuffer: request.file.buffer,
      originalName: request.file.originalname,
      startPage: Number.isFinite(startPage) ? startPage : undefined,
      limitPages: Number.isFinite(limitPages) ? limitPages : undefined,
    });

    response.json(result);
  } catch (error) {
    logInternalError("Falha em /api/pdf-to-csv", error);
    response.status(httpStatusForError(error)).json({ message: publicMessageForError(error) });
  }
});

app.post("/api/pdf-jobs", upload.single("pdf"), async (request, response) => {
  if (!request.file) {
    response.status(400).json({ message: "Envie um PDF." });
    return;
  }

  if (!request.file.originalname.toLowerCase().endsWith(".pdf")) {
    response.status(400).json({ message: "O arquivo precisa ser PDF." });
    return;
  }

  const job: PdfJob = {
    id: crypto.randomUUID(),
    status: "queued",
    progress: 0,
    filename: request.file.originalname,
    createdAt: nowIso(),
    updatedAt: nowIso(),
    logs: [],
  };

  jobs.set(job.id, job);
  addJobLog(job, {
    source: "system",
    level: "info",
    message: "PDF entrou na fila",
    detail: `${request.file.originalname} (${(request.file.size / 1024 / 1024).toFixed(1)} MB)`,
  });
  if (process.env.VERCEL) {
    await runPdfJob(job, request.file, request.body as Record<string, unknown>);
    response.status(job.status === "failed" ? job.errorStatus || 500 : 200).json(publicJob(job));
    return;
  }

  startPdfJob(job, request.file, request.body as Record<string, unknown>);
  response.status(202).json(publicJob(job));
});

app.get("/api/jobs/:id", (request, response) => {
  const job = jobs.get(request.params.id);

  if (!job) {
    response.status(404).json({ message: "Processo nao encontrado." });
    return;
  }

  response.json(publicJob(job));
});

app.post("/api/jobs/:id/cancel", (request, response) => {
  const job = jobs.get(request.params.id);

  if (!job) {
    response.status(404).json({ message: "Processo nao encontrado." });
    return;
  }

  if (job.status !== "queued" && job.status !== "running") {
    response.status(409).json({ message: "Este processo nao esta em execucao." });
    return;
  }

  const detail = "Processamento cancelado pelo usuario.";
  const cancellation = cancelPythonProcess(job.id, detail);
  job.status = "failed";
  job.progress = 100;
  job.error = cancellation.active ? detail : "Cancelamento solicitado antes do subprocesso Python iniciar.";
  addJobLog(job, {
    source: "system",
    level: "warn",
    message: "Processo cancelado",
    detail: job.error,
  });
  response.json(publicJob(job));
});

app.get("/api/jobs/:id/review", (request, response) => {
  const job = jobs.get(request.params.id);

  if (!job?.result) {
    response.status(404).json({ message: "Revisao ainda nao esta pronta." });
    return;
  }

  response.json({
    summary: job.result.reviewSummary,
    items: sortedReviewItems(job),
  });
});

app.get("/api/jobs/:id/questions", async (request, response) => {
  const job = jobs.get(request.params.id);
  if (!job?.result) {
    response.status(404).json({ message: "Questoes ainda nao estao prontas." });
    return;
  }

  try {
    const { records } = await readPreferredQuestions(job.result.runDir);
    response.json({
      questions: records.map((record, index) => ({
        index,
        code: questionCode(record),
        ready: questionReadyForExport(record),
        row: questionToPlatformRow(record),
        csvLine: csvLineForRecord(record),
        question: record,
      })),
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(500).json({ message });
  }
});

app.get("/api/jobs/:id/questions/:code", async (request, response) => {
  const job = jobs.get(request.params.id);
  if (!job?.result) {
    response.status(404).json({ message: "Questoes ainda nao estao prontas." });
    return;
  }

  try {
    const { records } = await readPreferredQuestions(job.result.runDir);
    const code = String(request.params.code || "");
    const record = records.find((item) => questionCode(item) === code);
    if (!record) {
      response.status(404).json({ message: "Questao nao encontrada." });
      return;
    }
    response.json({
      code,
      ready: questionReadyForExport(record),
      row: questionToPlatformRow(record),
      csvLine: csvLineForRecord(record),
      question: record,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(500).json({ message });
  }
});

app.patch("/api/jobs/:id/questions/:code", async (request, response) => {
  const job = jobs.get(request.params.id);
  if (!job?.result) {
    response.status(404).json({ message: "Questoes ainda nao estao prontas." });
    return;
  }

  if (job.status !== "review" && job.status !== "completed") {
    response.status(409).json({ message: "A questao so pode ser editada depois da revisao ficar pronta." });
    return;
  }

  try {
    const code = String(request.params.code || "");
    const updated = await persistEditedQuestion(job, code, request.body as QuestionJson);
    addJobLog(job, {
      source: "system",
      level: "info",
      message: "Questao editada",
      detail: code,
    });
    response.json({
      job: publicJob(job),
      code,
      ready: questionReadyForExport(updated),
      row: questionToPlatformRow(updated),
      csvLine: csvLineForRecord(updated),
      question: updated,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(400).json({ message });
  }
});

app.post("/api/jobs/:id/banca-memory", async (request, response) => {
  const job = jobs.get(request.params.id);

  if (!job?.result) {
    response.status(404).json({ message: "Suba e processe um PDF antes de salvar a memoria da banca." });
    return;
  }

  try {
    const body = request.body && typeof request.body === "object" ? (request.body as Record<string, unknown>) : {};
    const incomingPattern = body.pattern && typeof body.pattern === "object" ? (body.pattern as Record<string, unknown>) : {};
    const bancaFromBody = typeof body.banca === "string" ? body.banca.trim() : "";
    const bancaFromPattern = typeof incomingPattern.banca === "string" ? incomingPattern.banca.trim() : "";
    const banca = sanitizeExportName(bancaFromBody || bancaFromPattern || (await inferBancaName(job)), "NOVA_BANCA");

    const basePattern = Object.keys(incomingPattern).length ? incomingPattern : (await getBancaPattern(banca)) || { banca };
    const savedPattern = await saveBancaPattern({
      ...basePattern,
      banca,
      status: "treinado_manual",
      examples: uniqueTextLines([...(Array.isArray((basePattern as { examples?: unknown }).examples) ? ((basePattern as { examples: string[] }).examples) : []), jobPatternMemoryLine(job, banca)]),
    });

    let updatedPattern = savedPattern;
    let addedImages = 0;
    const reviewItems = job.result.reviewItems || [];
    const existingLabels = new Set((savedPattern.visualExamples || []).map((item) => item.label.toLowerCase()));

    for (const item of reviewItems) {
      if (addedImages >= 8) {
        break;
      }
      const filePath = firstRecordString(item, ["review_local_path"]);
      const resolved = safeReviewPath(job, filePath, "revisao_pre_export");
      if (!resolved) {
        continue;
      }
      const code = firstRecordString(item, ["codigo_questao", "codigo", "question_code"]);
      const assetId = firstRecordString(item, ["asset_id"]);
      const label = `${code || assetId || `imagem ${addedImages + 1}`} - revisao`;
      if (existingLabels.has(label.toLowerCase())) {
        continue;
      }
      updatedPattern = await addBancaPatternImageFromFile(banca, resolved, {
        role: "imagem_cloudinary",
        label,
        notes: "Imagem observada na revisao deste PDF; usar como exemplo visual desta banca.",
      });
      existingLabels.add(label.toLowerCase());
      addedImages += 1;
    }

    addJobLog(job, {
      source: "system",
      level: "info",
      message: "Memoria da banca salva",
      detail: `${banca}; ${addedImages} imagem(ns) de revisao anexada(s)`,
    });

    response.json({ pattern: updatedPattern, addedImages });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(400).json({ message });
  }
});

app.get("/api/jobs/:id/review-image/:index", (request, response) => {
  const job = jobs.get(request.params.id);
  const index = Number.parseInt(request.params.index, 10);
  const item = sortedReviewItems(job)[index];
  const filePath = typeof item?.review_local_path === "string" ? item.review_local_path : "";

  if (!job?.result || !filePath) {
    response.status(404).json({ message: "Imagem de revisao nao encontrada." });
    return;
  }

  const resolved = safeReviewPath(job, filePath, "revisao_pre_export");
  if (!resolved) {
    response.status(403).json({ message: "Caminho de imagem invalido." });
    return;
  }

  response.sendFile(resolved);
});

app.get("/api/jobs/:id/page-image/:page", async (request, response) => {
  const job = jobs.get(request.params.id);
  const page = Number.parseInt(request.params.page, 10);

  if (!job?.result || !Number.isFinite(page)) {
    response.status(404).json({ message: "Pagina de revisao nao encontrada." });
    return;
  }

  const rows = await readAssetManifest(job.result.runDir);
  const pageRaster = rows.find((row) => row.kind === "page_raster" && Number(row.page || 0) === page);
  const filePath = pageRaster?.local_path || "";
  const resolved = safeReviewPath(job, filePath, job.result.runDir);
  if (!resolved) {
    response.status(404).json({ message: "Raster da pagina nao encontrado." });
    return;
  }

  response.sendFile(resolved);
});

app.get("/api/jobs/:id/editor/:index", async (request, response) => {
  const job = jobs.get(request.params.id);
  const index = Number.parseInt(request.params.index, 10);
  const item = sortedReviewItems(job)[index];

  if (!job?.result || !item) {
    response.status(404).json({ message: "Item de edicao nao encontrado." });
    return;
  }

  const assetId = typeof item.asset_id === "string" ? item.asset_id : "";
  const rows = await readAssetManifest(job.result.runDir);
  const asset = rows.find((row) => row.asset_id === assetId);
  const page = Number(item.pagina || asset?.page || 0);
  const pageRaster = rows.find((row) => row.kind === "page_raster" && Number(row.page || 0) === page);
  const bbox = parseBbox(asset?.bbox || item.bbox);
  const pageWidth = Number(asset?.page_width || item.page_width || 0);
  const pageHeight = Number(asset?.page_height || item.page_height || 0);

  if (!assetId || !asset || bbox.length !== 4 || !pageRaster || !pageWidth || !pageHeight) {
    response.status(409).json({
      message: "Este asset ainda nao tem pagina rasterizada ou bbox editavel.",
      assetId,
      page,
    });
    return;
  }

  response.json({
    index,
    assetId,
    codigoQuestao: item.codigo_questao || "",
    page,
    bbox,
    pageWidth,
    pageHeight,
    assetWidth: Number(asset.width || item.width || 0),
    assetHeight: Number(asset.height || item.height || 0),
    pageImageUrl: `/api/jobs/${job.id}/page-image/${page}`,
    cropImageUrl: `/api/jobs/${job.id}/review-image/${index}`,
  });
});

app.get("/api/jobs/:id/add-image-editor/:code", async (request, response) => {
  const job = jobs.get(request.params.id);

  if (!job?.result) {
    response.status(404).json({ message: "Questoes ainda nao estao prontas." });
    return;
  }

  try {
    const code = String(request.params.code || "");
    const { records } = await readPreferredQuestions(job.result.runDir);
    const question = records.find((item) => questionCode(item) === code);
    if (!question) {
      response.status(404).json({ message: "Questao nao encontrada." });
      return;
    }

    const requestedPage = Number(request.query.page || 0);
    const page = Number.isFinite(requestedPage) && requestedPage > 0 ? requestedPage : Number(question.pagina || 0);
    const rows = await readAssetManifest(job.result.runDir);
    const pageRaster = rows.find((row) => row.kind === "page_raster" && Number(row.page || 0) === page);
    const pageAsset = pageRaster || rows.find((row) => Number(row.page || 0) === page && Number(row.page_width || 0) && Number(row.page_height || 0));
    const pageWidth = Number(pageAsset?.page_width || 0);
    const pageHeight = Number(pageAsset?.page_height || 0);

    if (!page || !pageRaster || !pageWidth || !pageHeight) {
      response.status(409).json({
        message: "Nao encontrei a imagem rasterizada da pagina desta questao.",
        code,
        page,
      });
      return;
    }

    response.json({
      mode: "add-image",
      codigoQuestao: code,
      page,
      bbox: [
        Math.round(pageWidth * 0.18 * 100) / 100,
        Math.round(pageHeight * 0.18 * 100) / 100,
        Math.round(pageWidth * 0.82 * 100) / 100,
        Math.round(pageHeight * 0.52 * 100) / 100,
      ],
      pageWidth,
      pageHeight,
      pageImageUrl: `/api/jobs/${job.id}/page-image/${page}`,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(500).json({ message });
  }
});

app.post("/api/jobs/:id/publish", async (request, response) => {
  const job = jobs.get(request.params.id);

  if (!job?.result) {
    response.status(404).json({ message: "Processo nao encontrado ou revisao ausente." });
    return;
  }

  if (job.status !== "review" && job.status !== "completed") {
    response.status(409).json({ message: "O processo ainda nao esta pronto para salvar." });
    return;
  }

  const criticalIssues = reviewCriticalIssueCount(job.result);
  if (criticalIssues > 0) {
    addJobLog(job, {
      source: "system",
      level: "error",
      message: "Salvamento bloqueado",
      detail: `${criticalIssues} pendencia(s) critica(s) na revisao pre-salvamento`,
    });
    response.status(409).json({
      ...publicJob(job),
      message: "Corrija as pendencias criticas da revisao antes de salvar o CSV cru.",
    });
    return;
  }

  if (!job.result.published) {
    try {
      job.status = "publishing";
      job.progress = Math.max(job.progress, 94);
      addJobLog(job, {
        source: "cloudinary",
        level: "info",
        message: "Aprovacao recebida",
        detail: "Publicando imagens revisadas no Cloudinary",
      });
      const published = await publishReviewedCsv(job.result.runDir, (event) => addJobLog(job, event));
      job.result = {
        ...job.result,
        ...published,
      };
    } catch (error) {
      job.status = "failed";
      job.progress = 100;
      job.error = error instanceof Error ? error.message : String(error);
      addJobLog(job, {
        source: "system",
        level: "error",
        message: "Salvamento falhou",
        detail: job.error,
      });
      response.status(500).json(publicJob(job));
      return;
    }
  }

  // CSV ja esta pronto a partir daqui; a copia local e best-effort e nao reprova o job.
  const banca = await inferBancaName(job);

  let localExport: { path?: string; folder?: string; error?: string } | undefined;
  const localExportRoot = process.env.CSV_LOCAL_EXPORT_DIR?.trim();
  if (localExportRoot) {
    try {
      const exportDir = path.join(localExportRoot, banca);
      await fs.mkdir(exportDir, { recursive: true });
      const exportPath = path.join(exportDir, job.result.filename);
      await fs.copyFile(path.join(job.result.runDir, "questoes_para_banco.csv"), exportPath);
      localExport = { path: exportPath, folder: exportDir };
      job.result = {
        ...job.result,
        localExport,
      };
      addJobLog(job, {
        source: "system",
        level: "info",
        message: "CSV cru salvo",
        detail: exportPath,
      });
    } catch (error) {
      localExport = { error: error instanceof Error ? error.message : String(error) };
      job.result = {
        ...job.result,
        localExport,
      };
      addJobLog(job, {
        source: "system",
        level: "warn",
        message: "Falha ao salvar CSV cru",
        detail: localExport.error,
      });
    }
  } else {
    localExport = { error: "CSV_LOCAL_EXPORT_DIR nao configurado" };
    job.result = {
      ...job.result,
      localExport,
    };
    addJobLog(job, {
      source: "system",
      level: "warn",
      message: "Pasta CSV cru nao configurada",
      detail: "Defina CSV_LOCAL_EXPORT_DIR para salvar uma copia local automaticamente.",
    });
  }

  addJobLog(job, {
    source: "system",
    level: localExport?.path ? "info" : "warn",
    message: "Processo concluido",
    detail: localExport?.path ? `CSV cru salvo em ${localExport.path}` : "CSV pronto para download",
  });

  job.status = "completed";
  job.progress = 100;
  persistJobSnapshot(job);
  response.json(publicJob(job));
});

app.post("/api/jobs/:id/add-image", async (request, response) => {
  const job = jobs.get(request.params.id);
  const codigoQuestao = typeof request.body.codigoQuestao === "string" ? request.body.codigoQuestao.trim() : "";
  const page = Number(request.body.page || 0);
  const bbox = Array.isArray(request.body.bbox)
    ? request.body.bbox.map((value: unknown) => Number(value)).filter((value: number) => Number.isFinite(value))
    : undefined;

  if (!job?.result) {
    response.status(404).json({ message: "Processo nao encontrado ou revisao ausente." });
    return;
  }

  if (job.status !== "review") {
    response.status(409).json({ message: "Imagem so pode ser adicionada antes de salvar o CSV cru." });
    return;
  }

  if (!codigoQuestao) {
    response.status(400).json({ message: "codigoQuestao obrigatorio." });
    return;
  }

  if (!Number.isFinite(page) || page <= 0) {
    response.status(400).json({ message: "Pagina obrigatoria." });
    return;
  }

  if (!bbox || bbox.length !== 4) {
    response.status(400).json({ message: "bbox obrigatorio." });
    return;
  }

  try {
    addJobLog(job, {
      source: "python",
      level: "info",
      message: "Imagem manual adicionada",
      detail: `${codigoQuestao}; pagina ${page}`,
    });
    const updated = await addReviewAssetImage(job.result.runDir, codigoQuestao, page, bbox, (event) => addJobLog(job, event));
    job.result = {
      ...job.result,
      ...updated,
      published: false,
    };
    job.status = "review";
    addJobLog(job, {
      source: "system",
      level: "info",
      message: "Revisao atualizada",
      detail: "Nova imagem local vinculada a questao antes do Cloudinary",
    });
    response.json(publicJob(job));
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    addJobLog(job, {
      source: "system",
      level: "error",
      message: "Adicao de imagem falhou",
      detail: message,
    });
    response.status(500).json({ message });
  }
});

app.post("/api/jobs/:id/recrop", async (request, response) => {
  const job = jobs.get(request.params.id);
  const assetId = typeof request.body.assetId === "string" ? request.body.assetId.trim() : "";
  const padding = Number(request.body.padding || 16);
  const bbox = Array.isArray(request.body.bbox)
    ? request.body.bbox.map((value: unknown) => Number(value)).filter((value: number) => Number.isFinite(value))
    : undefined;
  const originalBbox = Array.isArray(request.body.originalBbox)
    ? request.body.originalBbox.map((value: unknown) => Number(value)).filter((value: number) => Number.isFinite(value))
    : undefined;
  const learnFromCrop = request.body.learnFromCrop !== false && request.body.learnFromCrop !== "false";

  if (!job?.result) {
    response.status(404).json({ message: "Processo nao encontrado ou revisao ausente." });
    return;
  }

  if (job.status !== "review") {
    response.status(409).json({ message: "Recorte so pode ser ajustado antes da publicacao." });
    return;
  }

  if (!assetId) {
    response.status(400).json({ message: "assetId obrigatorio." });
    return;
  }

  try {
    const rowsBefore = await readAssetManifest(job.result.runDir);
    const assetBefore = rowsBefore.find((row) => row.asset_id === assetId);
    const itemBefore = job.result.reviewItems.find((item) => firstRecordString(item, ["asset_id"]) === assetId);
    const oldBbox = parseBbox(assetBefore?.bbox || originalBbox);
    addJobLog(job, {
      source: "python",
      level: "info",
      message: "Ajuste manual de crop",
      detail: `${assetId}; padding ${Number.isFinite(padding) ? padding : 16}`,
    });
    const recrop = await recropReviewAsset(
      job.result.runDir,
      assetId,
      Number.isFinite(padding) ? padding : 16,
      bbox?.length === 4 ? bbox : undefined,
      (event) => addJobLog(job, event),
    );
    job.result = {
      ...job.result,
      ...recrop,
    };
    if (learnFromCrop && bbox?.length === 4 && oldBbox.length === 4) {
      await saveCropLearning(job, itemBefore, assetBefore, assetId, oldBbox, bbox);
    }
    addJobLog(job, {
      source: "system",
      level: "info",
      message: "Revisao atualizada",
      detail: "Novo recorte local gerado antes do Cloudinary",
    });
    response.json(publicJob(job));
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    addJobLog(job, {
      source: "system",
      level: "error",
      message: "Ajuste de crop falhou",
      detail: message,
    });
    response.status(500).json({ message });
  }
});

app.post("/api/jobs/:id/remove-image", async (request, response) => {
  const job = jobs.get(request.params.id);
  const assetId = typeof request.body.assetId === "string" ? request.body.assetId.trim() : "";
  const codigoQuestao = typeof request.body.codigoQuestao === "string" ? request.body.codigoQuestao.trim() : "";

  if (!job?.result) {
    response.status(404).json({ message: "Processo nao encontrado ou revisao ausente." });
    return;
  }

  if (job.status !== "review") {
    response.status(409).json({ message: "Imagem so pode ser removida antes de salvar o CSV cru." });
    return;
  }

  if (!assetId) {
    response.status(400).json({ message: "assetId obrigatorio." });
    return;
  }

  try {
    addJobLog(job, {
      source: "python",
      level: "warn",
      message: "Imagem removida da questao",
      detail: codigoQuestao ? `${codigoQuestao}; ${assetId}` : assetId,
    });
    const updated = await removeReviewAssetImage(
      job.result.runDir,
      assetId,
      codigoQuestao,
      (event) => addJobLog(job, event),
    );
    job.result = {
      ...job.result,
      ...updated,
      published: false,
    };
    addJobLog(job, {
      source: "system",
      level: "info",
      message: "Revisao atualizada",
      detail: "Imagem removida da revisao",
    });
    response.json(publicJob(job));
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    addJobLog(job, {
      source: "system",
      level: "error",
      message: "Remocao de imagem falhou",
      detail: message,
    });
    response.status(500).json({ message });
  }
});

app.get("/api/jobs/:id/download", (request, response) => {
  const job = jobs.get(request.params.id);

  if (!job?.result?.csv) {
    response.status(404).json({ message: "CSV ainda nao esta pronto." });
    return;
  }

  if (job.status === "queued" || job.status === "running" || job.status === "publishing") {
    response.status(409).json({ message: "CSV ainda esta sendo preparado." });
    return;
  }

  response.setHeader("Content-Type", "text/csv; charset=utf-8");
  response.setHeader("Content-Disposition", `attachment; filename="${job.result.filename}"`);
  response.send(job.result.csv.startsWith("\uFEFF") ? job.result.csv : `\uFEFF${job.result.csv}`);
});

app.post("/api/vision/ocr", upload.single("image"), async (request, response) => {
  const imageUrl = typeof request.body.imageUrl === "string" ? request.body.imageUrl.trim() : "";
  const requestedFeature = request.body.featureType === "TEXT_DETECTION" ? "TEXT_DETECTION" : "DOCUMENT_TEXT_DETECTION";

  try {
    const result = await annotateImageWithVision({
      imageBuffer: request.file?.buffer,
      imageUrl: request.file ? undefined : imageUrl,
      featureType: requestedFeature,
    });

    response.json(result);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    response.status(500).json({ message });
  }
});

app.use((request, response) => {
  if (request.path.startsWith("/api/")) {
    response.status(404).json({ message: "Rota da API nao encontrada. Reinicie o servidor para carregar a versao mais nova." });
    return;
  }

  if (process.env.VERCEL) {
    response.redirect(302, "/index.html");
    return;
  }

  response.sendFile(path.join(publicDir, "index.html"));
});

const port = Number(process.env.PORT || 3000);

export default app;

if (require.main === module) {
  app.listen(port, () => {
    console.log(`Interface CSV Cloudinary em http://localhost:${port}`);
  });
}
