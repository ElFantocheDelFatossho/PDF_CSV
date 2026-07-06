import { ChildProcessWithoutNullStreams, spawn } from "child_process";
import crypto from "crypto";
import { existsSync } from "fs";
import fs from "fs/promises";
import path from "path";
import os from "os";
import { extractPdfToCsvWithGemini } from "./geminiPdfExtractor";
import { projectRoot, workspaceRoot } from "./env";

export type PdfExtractionOptions = {
  pdfBuffer: Buffer;
  originalName: string;
  jobId?: string;
  startPage?: number;
  limitPages?: number;
  logger?: (event: PdfExtractionLogEvent) => void;
};

export type PdfExtractionResult = {
  filename: string;
  csv: string;
  runDir: string;
  audit: unknown;
  layoutSummary: unknown;
  assetAssociation: unknown;
  reviewSummary: unknown;
  reviewItems: Array<Record<string, unknown>>;
  published: boolean;
  localExport?: unknown;
  stdout: string;
  stderr: string;
};

export type PdfExtractionLogEvent = {
  source: "system" | "python" | "cloudinary" | "documentai" | "google" | "openai";
  level: "info" | "warn" | "error";
  message: string;
  detail?: string;
};

type PdfExtractorErrorKind = "unprocessable_pdf" | "python_pipeline";

function safeBaseName(value: string) {
  const base = path.basename(value, path.extname(value));
  const safe = base
    .normalize("NFKD")
    .replace(/[^\w.-]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 80);
  return safe || "prova";
}

function getPythonPath() {
  if (process.env.PYTHON_CMD?.trim()) {
    return process.env.PYTHON_CMD.trim();
  }

  const localPython = path.join(workspaceRoot, ".venv", "Scripts", "python.exe");
  return localPython;
}

const DEFAULT_PDF_JOB_TIMEOUT_MS = 45 * 60 * 1000;
const activePythonProcesses = new Map<
  string,
  {
    child: ChildProcessWithoutNullStreams;
    cancel: (reason: string) => void;
  }
>();
const pendingPythonCancellations = new Map<string, string>();

function getPdfJobTimeoutMs() {
  const value = Number(process.env.PDF_JOB_TIMEOUT_MS || "");
  if (Number.isFinite(value) && value > 0) {
    return Math.floor(value);
  }
  return DEFAULT_PDF_JOB_TIMEOUT_MS;
}

function formatTimeout(ms: number) {
  const seconds = Math.round(ms / 1000);
  if (seconds >= 60) {
    return `${Math.round(seconds / 60)} min`;
  }
  return `${seconds} s`;
}

export function cancelPythonProcess(processKey: string, reason = "Processamento cancelado pelo usuario.") {
  const key = processKey.trim();
  if (!key) {
    return { requested: false, active: false };
  }
  const active = activePythonProcesses.get(key);
  if (active) {
    active.cancel(reason);
    return { requested: true, active: true };
  }
  pendingPythonCancellations.set(key, reason);
  return { requested: true, active: false };
}

export function hasActivePythonProcess(processKey: string) {
  return activePythonProcesses.has(processKey.trim());
}

function getRuntimeOutputRoot() {
  if (process.env.PROVAS_AI_OUTPUT_DIR?.trim()) {
    return path.resolve(process.env.PROVAS_AI_OUTPUT_DIR);
  }

  if (process.env.VERCEL) {
    return path.join(os.tmpdir(), "provas-ai-runs");
  }

  return path.join(workspaceRoot, "saida");
}

function getGeminiModel() {
  return process.env.GEMINI_MODEL?.trim() || "gemini-3.1-flash-lite";
}

function shouldUseGeminiOnly() {
  const value = process.env.PDF_EXTRACTOR_MODE?.trim().toLowerCase() || "";
  return process.env.VERCEL === "1" || value === "gemini" || value === "serverless";
}

function getGeminiWorkers() {
  const value = Number(process.env.GEMINI_WORKERS || "1");
  return Number.isFinite(value) && value > 0 ? Math.floor(value) : 1;
}

function getOpenAiModel() {
  return process.env.OPENAI_MODEL?.trim() || "gpt-5.4-nano";
}

function getOpenAiWorkers() {
  const value = Number(process.env.OPENAI_WORKERS || "1");
  return Number.isFinite(value) && value > 0 ? Math.floor(value) : 1;
}

function shouldRunOcrAudit() {
  const value = process.env.PDF_OCR_AUDIT?.trim().toLowerCase() || "";
  return ["1", "true", "yes", "sim", "on"].includes(value);
}

function getTaxonomyDir() {
  return process.env.TAXONOMY_DIR?.trim() || "D:\\PC\\ANALISE2\\outputs\\taxonomias_admin";
}

function getTesseractInfo() {
  const executableCandidates = [
    process.env.TESSERACT_CMD?.trim() || "",
    "C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
    "C:\\Program Files (x86)\\Tesseract-OCR\\tesseract.exe",
    path.join(process.env.LOCALAPPDATA || "", "Programs", "Tesseract-OCR", "tesseract.exe"),
  ].filter(Boolean);
  const executable = executableCandidates.find((candidate) => existsSync(candidate)) || "";
  const tessdata = process.env.TESSDATA_PREFIX?.trim() || path.join(workspaceRoot, "vendor", "tesseract", "tessdata");
  const portugueseData = path.join(tessdata, "por.traineddata");
  return {
    configured: Boolean(executable) && existsSync(portugueseData),
    executable,
    portugueseData,
  };
}

async function readJsonIfExists(filePath: string) {
  try {
    return JSON.parse(await fs.readFile(filePath, "utf8"));
  } catch {
    return null;
  }
}

function getReviewRows(value: unknown): Array<Record<string, unknown>> {
  if (!value || typeof value !== "object" || !("rows" in value)) {
    return [];
  }
  const rows = (value as { rows?: unknown }).rows;
  return Array.isArray(rows) ? (rows.filter((row) => row && typeof row === "object") as Array<Record<string, unknown>>) : [];
}

function redactPath(value: string) {
  return value.replaceAll(workspaceRoot, "{workspace}");
}

function extractPdfUnprocessableMessage(value: string) {
  const match = value.match(/PdfUnprocessableError:\s*(.+)/i);
  if (match) {
    return match[1].trim();
  }
  if (/Nao foi possivel abrir o PDF|protegido por senha|nao contem paginas/i.test(value)) {
    return value.trim();
  }
  return "";
}

class PythonSubprocessError extends Error {
  readonly stdout: string;
  readonly stderr: string;
  readonly exitCode: number | null;

  constructor(message: string, stdout: string, stderr: string, exitCode: number | null = null) {
    super(message);
    this.name = "PythonSubprocessError";
    this.stdout = stdout;
    this.stderr = stderr;
    this.exitCode = exitCode;
  }
}

export class PdfExtractorError extends Error {
  readonly statusCode: number;
  readonly detail: string;
  readonly kind: PdfExtractorErrorKind;

  constructor(kind: PdfExtractorErrorKind, message: string, detail: string, statusCode: number) {
    super(message);
    this.name = "PdfExtractorError";
    this.kind = kind;
    this.detail = detail;
    this.statusCode = statusCode;
  }
}

function normalizePythonPipelineError(error: unknown) {
  const rawDetail =
    error instanceof PythonSubprocessError
      ? [error.stderr, error.stdout].filter(Boolean).join("\n").trim() || error.message
      : error instanceof Error
        ? error.message
        : String(error);
  const redactedDetail = redactPath(rawDetail);
  const unprocessableMessage = extractPdfUnprocessableMessage(rawDetail);
  if (unprocessableMessage) {
    return new PdfExtractorError("unprocessable_pdf", unprocessableMessage, redactedDetail, 422);
  }

  if (!(error instanceof PythonSubprocessError)) {
    return error;
  }

  return new PdfExtractorError(
    "python_pipeline",
    "Nao foi possivel processar este PDF agora. Revise o arquivo e tente novamente.",
    redactedDetail,
    500,
  );
}

function runPython(args: string[], logger?: PdfExtractionOptions["logger"], processKey = "") {
  return new Promise<{ stdout: string; stderr: string }>((resolve, reject) => {
    const key = processKey.trim();
    if (key) {
      const pendingCancel = pendingPythonCancellations.get(key);
      if (pendingCancel) {
        pendingPythonCancellations.delete(key);
        reject(new Error(pendingCancel));
        return;
      }
    }

    const child = spawn(getPythonPath(), args, {
      cwd: workspaceRoot,
      env: process.env,
      windowsHide: true,
    });
    let stdout = "";
    let stderr = "";
    let settled = false;
    let timeout: NodeJS.Timeout | undefined;
    let forceKillTimeout: NodeJS.Timeout | undefined;
    let terminationReason = "";

    const finish = (callback: () => void) => {
      if (settled) {
        return;
      }
      settled = true;
      if (timeout) {
        clearTimeout(timeout);
      }
      if (forceKillTimeout) {
        clearTimeout(forceKillTimeout);
      }
      if (key) {
        activePythonProcesses.delete(key);
      }
      callback();
    };

    const terminate = (reason: string) => {
      if (settled || terminationReason) {
        return;
      }
      terminationReason = reason;
      logger?.({ source: "python", level: "error", message: reason });
      child.kill();
      forceKillTimeout = setTimeout(() => {
        if (!settled) {
          child.kill("SIGKILL");
          finish(() => reject(new Error(reason)));
        }
      }, 5000);
    };

    if (key) {
      activePythonProcesses.set(key, { child, cancel: terminate });
    }

    const timeoutMs = getPdfJobTimeoutMs();
    timeout = setTimeout(() => {
      terminate(`Pipeline Python excedeu o timeout de ${formatTimeout(timeoutMs)} e foi encerrado.`);
    }, timeoutMs);

    const logLines = (source: "python", level: "info" | "warn" | "error", value: string) => {
      value
        .split(/\r?\n/)
        .map((line) => line.trim())
        .filter(Boolean)
        .forEach((line) => {
          const isOpenAiLine = /^IA OpenAI:/i.test(line);
          const isDocumentAiLine = /^Document AI:/i.test(line);
          const isGoogleLine = /^IA(?:\s|:)|^IA extracao:|^IA auto:/i.test(line);
          const isSystemLine = /^CSV:|^Assets:|^questoes aceitas no CSV:|^OCR auditoria:/i.test(line);
          logger?.({
            source: isOpenAiLine
              ? "openai"
              : isDocumentAiLine
                ? "documentai"
                : isGoogleLine
                  ? "google"
                  : isSystemLine
                    ? "system"
                    : source,
            level,
            message: redactPath(line),
          });
        });
    };

    child.stdout.on("data", (chunk) => {
      const value = chunk.toString();
      stdout += value;
      logLines("python", "info", value);
    });
    child.stderr.on("data", (chunk) => {
      const value = chunk.toString();
      stderr += value;
      logLines("python", "warn", value);
    });
    child.on("error", (error) => {
      logger?.({ source: "python", level: "error", message: error.message });
      finish(() => reject(error));
    });
    child.on("close", (code) => {
      if (terminationReason) {
        finish(() => reject(new Error(terminationReason)));
      } else if (code === 0) {
        finish(() => resolve({ stdout, stderr }));
      } else {
        finish(
          () =>
            reject(
              new PythonSubprocessError(
                stderr.trim() || stdout.trim() || `Extracao finalizada com codigo ${code}.`,
                stdout,
                stderr,
                code,
              ),
            ),
        );
      }
    });
  });
}

export async function readPdfExtractionArtifacts(runDir: string, filename = "fixture_questoes_para_banco.csv"): Promise<PdfExtractionResult> {
  const csvPath = path.join(runDir, "questoes_para_banco.csv");
  const csv = await fs.readFile(csvPath, "utf8");
  const audit = await readJsonIfExists(path.join(runDir, "audit.json"));
  const assetAssociation = await readJsonIfExists(path.join(runDir, "asset_question_map.json"));
  const layout = await readJsonIfExists(path.join(runDir, "layout_manifest.json"));
  const reviewSummary = await readJsonIfExists(path.join(runDir, "pre_export_review.json"));
  const reviewManifest = await readJsonIfExists(path.join(runDir, "revisao_pre_export", "manifesto_revisao.json"));
  const layoutSummary =
    layout && typeof layout === "object" && "summary" in layout
      ? (layout as { summary?: { cloudinary_uploaded?: number; upload_failed?: number } }).summary || null
      : null;
  return {
    filename,
    csv,
    runDir,
    audit,
    layoutSummary,
    assetAssociation,
    reviewSummary,
    reviewItems: getReviewRows(reviewManifest),
    published: false,
    stdout: "",
    stderr: "",
  };
}

export async function extractPdfToCsv(options: PdfExtractionOptions): Promise<PdfExtractionResult> {
  const runId = `${Date.now()}_${crypto.randomBytes(4).toString("hex")}`;
  const baseName = safeBaseName(options.originalName);
  const runDir = path.join(getRuntimeOutputRoot(), "ui_pdf", `${baseName}_${runId}`);
  const inputPath = path.join(runDir, `${baseName}.pdf`);

  options.logger?.({
    source: "system",
    level: "info",
    message: "PDF recebido",
    detail: `${options.originalName} (${(options.pdfBuffer.length / 1024 / 1024).toFixed(1)} MB)`,
  });
  await fs.mkdir(runDir, { recursive: true });
  await fs.writeFile(inputPath, options.pdfBuffer);
  options.logger?.({
    source: "system",
    level: "info",
    message: "Arquivo salvo para processamento",
    detail: redactPath(inputPath),
  });

  const testFixtureRunDir =
    process.env.NODE_ENV === "test" && process.env.PDF_EXTRACTOR_FIXTURE_RUN_DIR?.trim()
      ? path.resolve(process.env.PDF_EXTRACTOR_FIXTURE_RUN_DIR.trim())
      : "";
  if (testFixtureRunDir) {
    options.logger?.({
      source: "system",
      level: "info",
      message: "Fixture de extracao carregada",
      detail: redactPath(testFixtureRunDir),
    });
    return readPdfExtractionArtifacts(testFixtureRunDir, `${baseName}_questoes_para_banco.csv`);
  }
  const ocrAudit = shouldRunOcrAudit();
  if (ocrAudit) {
    const tesseract = getTesseractInfo();
    options.logger?.({
      source: "system",
      level: tesseract.configured ? "info" : "warn",
      message: "OCR Tesseract",
      detail: tesseract.configured
        ? `auditoria ativa; idioma por; executavel ${tesseract.executable}`
        : "auditoria solicitada, mas executavel ou por.traineddata nao foi encontrado",
    });
  }

  if (shouldUseGeminiOnly()) {
    options.logger?.({
      source: "system",
      level: "info",
      message: process.env.VERCEL ? "Modo Vercel" : "Modo Gemini direto",
      detail: "usando extracao Gemini direta",
    });
    return extractPdfToCsvWithGemini({
      pdfBuffer: options.pdfBuffer,
      originalName: options.originalName,
      startPage: options.startPage,
      limitPages: options.limitPages,
      runDir,
      logger: options.logger,
    });
  }

  const args = [
    "-m",
    "provas_ai",
    "extract",
    "--input",
    inputPath,
    "--output-dir",
    runDir,
    "--rasterize-pages",
    "--extract-layout-assets",
    "--require-multiple-choice",
    "--document-ai",
    "--enrich-ai",
    "--ai-provider",
    "auto",
    "--ai-model",
    getGeminiModel(),
    "--openai-model",
    getOpenAiModel(),
    "--ai-force",
    "--taxonomy-dir",
    getTaxonomyDir(),
    "--raster-dpi",
    "144",
  ];
  if (ocrAudit) {
    args.push("--ocr-audit");
  }

  if (options.startPage && options.startPage > 1) {
    args.push("--start-page", String(options.startPage));
  }

  if (options.limitPages && options.limitPages > 0) {
    args.push("--limit-pages", String(options.limitPages));
  }

  options.logger?.({
    source: "google",
    level: "info",
    message: "Gemini ativado",
    detail: `${getGeminiModel()} preenchera taxonomia, gabarito e resolucao_html; workers ${getGeminiWorkers()}`,
  });
  options.logger?.({
    source: "openai",
    level: process.env.OPENAI_API_KEY?.trim() ? "info" : "warn",
    message: "OpenAI worker",
    detail: process.env.OPENAI_API_KEY?.trim()
      ? `${getOpenAiModel()} ajudara no enriquecimento; workers ${getOpenAiWorkers()}`
      : "OPENAI_API_KEY ausente; seguindo sem worker OpenAI",
  });
  options.logger?.({
    source: "system",
    level: "info",
    message: "Taxonomias carregadas",
    detail: redactPath(getTaxonomyDir()),
  });
  options.logger?.({
    source: "python",
    level: "info",
    message: "Pipeline iniciado",
    detail: redactPath(args.join(" ")),
  });
  let stdout = "";
  let stderr = "";
  try {
    const completed = await runPython(args, options.logger, options.jobId);
    stdout = completed.stdout;
    stderr = completed.stderr;
  } catch (error) {
    throw normalizePythonPipelineError(error);
  }
  const csvPath = path.join(runDir, "questoes_para_banco.csv");
  const csv = await fs.readFile(csvPath, "utf8");
  const audit = await readJsonIfExists(path.join(runDir, "audit.json"));
  const assetAssociation = await readJsonIfExists(path.join(runDir, "asset_question_map.json"));
  const layout = await readJsonIfExists(path.join(runDir, "layout_manifest.json"));
  const reviewSummary = await readJsonIfExists(path.join(runDir, "pre_export_review.json"));
  const reviewManifest = await readJsonIfExists(path.join(runDir, "revisao_pre_export", "manifesto_revisao.json"));
  const reviewItems = getReviewRows(reviewManifest);
  const layoutSummary =
    layout && typeof layout === "object" && "summary" in layout
      ? (layout as { summary?: { cloudinary_uploaded?: number; upload_failed?: number } }).summary || null
      : null;

  if (layoutSummary) {
    options.logger?.({
      source: "cloudinary",
      level: layoutSummary.upload_failed ? "warn" : "info",
      message: "Cloudinary finalizado",
      detail: `${layoutSummary.cloudinary_uploaded || 0} uploads, ${layoutSummary.upload_failed || 0} falhas`,
    });
  }
  options.logger?.({
    source: "system",
    level: "info",
    message: "Revisao pre-Cloudinary pronta",
    detail: reviewSummary && typeof reviewSummary === "object" && "review_dir" in reviewSummary
      ? redactPath(String((reviewSummary as { review_dir?: unknown }).review_dir || ""))
      : redactPath(csvPath),
  });

  return {
    filename: `${baseName}_questoes_para_banco.csv`,
    csv,
    runDir,
    audit,
    layoutSummary,
    assetAssociation,
    reviewSummary,
    reviewItems,
    published: false,
    stdout,
    stderr,
  };
}

export async function publishReviewedCsv(
  runDir: string,
  logger?: PdfExtractionOptions["logger"],
): Promise<Pick<PdfExtractionResult, "csv" | "audit" | "layoutSummary" | "assetAssociation" | "reviewSummary" | "reviewItems" | "published" | "stdout" | "stderr">> {
  const args = [
    "-m",
    "provas_ai",
    "publish-review",
    "--output-dir",
    runDir,
    "--taxonomy-dir",
    getTaxonomyDir(),
  ];
  logger?.({
    source: "cloudinary",
    level: "info",
    message: "Publicacao Cloudinary iniciada",
    detail: redactPath(runDir),
  });
  const { stdout, stderr } = await runPython(args, logger);
  const csvPath = path.join(runDir, "questoes_para_banco.csv");
  const csv = await fs.readFile(csvPath, "utf8");
  const audit = await readJsonIfExists(path.join(runDir, "audit.json"));
  const assetAssociation = await readJsonIfExists(path.join(runDir, "asset_question_map.json"));
  const layout = await readJsonIfExists(path.join(runDir, "layout_manifest.json"));
  const reviewSummary = await readJsonIfExists(path.join(runDir, "pre_export_review.json"));
  const reviewManifest = await readJsonIfExists(path.join(runDir, "revisao_pre_export", "manifesto_revisao.json"));
  const reviewItems = getReviewRows(reviewManifest);
  const layoutSummary =
    layout && typeof layout === "object" && "summary" in layout
      ? (layout as { summary?: { cloudinary_uploaded?: number; upload_failed?: number } }).summary || null
      : null;

  logger?.({
    source: "system",
    level: "info",
    message: "CSV final publicado",
    detail: redactPath(csvPath),
  });

  return {
    csv,
    audit,
    layoutSummary,
    assetAssociation,
    reviewSummary,
    reviewItems,
    published: true,
    stdout,
    stderr,
  };
}

export async function recropReviewAsset(
  runDir: string,
  assetId: string,
  padding = 16,
  bbox?: number[],
  logger?: PdfExtractionOptions["logger"],
): Promise<Pick<PdfExtractionResult, "audit" | "assetAssociation" | "reviewSummary" | "reviewItems" | "stdout" | "stderr">> {
  const args = [
    "-m",
    "provas_ai",
    "recrop-asset",
    "--output-dir",
    runDir,
    "--asset-id",
    assetId,
    "--padding",
    String(padding),
    "--taxonomy-dir",
    getTaxonomyDir(),
  ];
  if (bbox?.length === 4 && bbox.every((value) => Number.isFinite(value))) {
    args.push("--bbox", bbox.map((value) => String(Math.round(value * 100) / 100)).join(","));
  }
  logger?.({
    source: "python",
    level: "info",
    message: "Recriando recorte local",
    detail: bbox?.length === 4 ? `${assetId}; bbox manual` : `${assetId}; padding ${padding}`,
  });
  const { stdout, stderr } = await runPython(args, logger);
  const audit = await readJsonIfExists(path.join(runDir, "audit.json"));
  const assetAssociation = await readJsonIfExists(path.join(runDir, "asset_question_map.json"));
  const reviewSummary = await readJsonIfExists(path.join(runDir, "pre_export_review.json"));
  const reviewManifest = await readJsonIfExists(path.join(runDir, "revisao_pre_export", "manifesto_revisao.json"));
  const reviewItems = getReviewRows(reviewManifest);
  return {
    audit,
    assetAssociation,
    reviewSummary,
    reviewItems,
    stdout,
    stderr,
  };
}

export async function addReviewAssetImage(
  runDir: string,
  codigoQuestao: string,
  page: number,
  bbox: number[],
  logger?: PdfExtractionOptions["logger"],
): Promise<Pick<PdfExtractionResult, "csv" | "audit" | "assetAssociation" | "reviewSummary" | "reviewItems" | "stdout" | "stderr">> {
  const args = [
    "-m",
    "provas_ai",
    "add-image-asset",
    "--output-dir",
    runDir,
    "--codigo-questao",
    codigoQuestao,
    "--page",
    String(page),
    "--bbox",
    bbox.map((value) => String(Math.round(value * 100) / 100)).join(","),
    "--taxonomy-dir",
    getTaxonomyDir(),
  ];
  logger?.({
    source: "python",
    level: "info",
    message: "Adicionando imagem manual",
    detail: `${codigoQuestao}; pagina ${page}`,
  });
  const { stdout, stderr } = await runPython(args, logger);
  const csvPath = path.join(runDir, "questoes_para_banco.csv");
  const csv = await fs.readFile(csvPath, "utf8");
  const audit = await readJsonIfExists(path.join(runDir, "audit.json"));
  const assetAssociation = await readJsonIfExists(path.join(runDir, "asset_question_map.json"));
  const reviewSummary = await readJsonIfExists(path.join(runDir, "pre_export_review.json"));
  const reviewManifest = await readJsonIfExists(path.join(runDir, "revisao_pre_export", "manifesto_revisao.json"));
  const reviewItems = getReviewRows(reviewManifest);
  return {
    csv,
    audit,
    assetAssociation,
    reviewSummary,
    reviewItems,
    stdout,
    stderr,
  };
}

export async function removeReviewAssetImage(
  runDir: string,
  assetId: string,
  codigoQuestao = "",
  logger?: PdfExtractionOptions["logger"],
): Promise<Pick<PdfExtractionResult, "csv" | "audit" | "assetAssociation" | "reviewSummary" | "reviewItems" | "stdout" | "stderr">> {
  const args = [
    "-m",
    "provas_ai",
    "remove-image-asset",
    "--output-dir",
    runDir,
    "--asset-id",
    assetId,
    "--taxonomy-dir",
    getTaxonomyDir(),
  ];
  if (codigoQuestao.trim()) {
    args.push("--codigo-questao", codigoQuestao.trim());
  }
  logger?.({
    source: "python",
    level: "info",
    message: "Removendo imagem da questao",
    detail: codigoQuestao ? `${codigoQuestao}; ${assetId}` : assetId,
  });
  const { stdout, stderr } = await runPython(args, logger);
  const csvPath = path.join(runDir, "questoes_para_banco.csv");
  const csv = await fs.readFile(csvPath, "utf8");
  const audit = await readJsonIfExists(path.join(runDir, "audit.json"));
  const assetAssociation = await readJsonIfExists(path.join(runDir, "asset_question_map.json"));
  const reviewSummary = await readJsonIfExists(path.join(runDir, "pre_export_review.json"));
  const reviewManifest = await readJsonIfExists(path.join(runDir, "revisao_pre_export", "manifesto_revisao.json"));
  const reviewItems = getReviewRows(reviewManifest);
  return {
    csv,
    audit,
    assetAssociation,
    reviewSummary,
    reviewItems,
    stdout,
    stderr,
  };
}
