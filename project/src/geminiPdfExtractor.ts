import fs from "fs/promises";
import path from "path";
import { createObjectCsvStringifier } from "csv-writer";
import type { PdfExtractionLogEvent, PdfExtractionResult } from "./pdfExtractor";
import { publishPdfPageAssets, type PdfPageAsset } from "./cloudinaryPdfAssets";
import { processPdfWithDocumentAi } from "./documentAiClient";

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
type CsvRow = Record<CsvColumn, string>;

type GeminiQuestion = Partial<CsvRow> & {
  numero?: string | number;
  pagina?: string | number;
  page?: string | number;
};

type GeminiResponse = {
  candidates?: Array<{
    content?: {
      parts?: Array<{ text?: string }>;
    };
    finishReason?: string;
  }>;
  error?: {
    message?: string;
    status?: string;
  };
};

type GeminiRequestOptions = {
  pdfBuffer: Buffer;
  originalName: string;
  startPage?: number;
  limitPages?: number;
  documentAiText?: string;
  logger?: (event: PdfExtractionLogEvent) => void;
};

type ForeignLanguage = "english" | "spanish";

function getGeminiModel() {
  return process.env.GEMINI_MODEL?.trim() || "gemini-3.1-flash-lite";
}

function inferExamInfo(originalName: string) {
  const baseName = path.basename(originalName, path.extname(originalName));
  const banca = baseName.split(/[_\-\s]+/)[0]?.toUpperCase() || "";
  const year = baseName.match(/\b(19|20)\d{2}\b/)?.[0] || "";
  return {
    banca,
    aplicacao: year ? `${banca}_${year}` : banca,
  };
}

function cleanText(value: unknown) {
  return String(value ?? "")
    .replace(/\r?\n/g, "<br>")
    .replace(/\s+<br>/g, "<br>")
    .replace(/<br>\s+/g, "<br>")
    .trim();
}

function normalizeAnswer(value: unknown) {
  const answer = String(value ?? "").trim().toUpperCase();
  return /^[A-E]$/.test(answer) ? answer : "";
}

function normalizeDifficulty(value: unknown) {
  const difficulty = String(value ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase();
  if (["facil", "baixa"].includes(difficulty)) {
    return "facil";
  }
  if (["media", "medio"].includes(difficulty)) {
    return "media";
  }
  if (["dificil", "alta"].includes(difficulty)) {
    return "dificil";
  }
  return difficulty || "media";
}

function normalizeLanguageText(value: string) {
  return value
    .replace(/[‘’]/g, "'")
    .replace(/[“”]/g, '"')
    .replace(/<br\s*\/?>/gi, " ")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function countMatches(text: string, pattern: RegExp) {
  return text.match(pattern)?.length || 0;
}

const ENGLISH_MARKER_RE =
  /\b(according\s+to|advertisement|all\s+i'?m\s+saying|and\s+now|are\s+melting|cartoon|english|first\s+paragraph|glaciers?|illustrates?|mainly\s+about|paragraph|read\s+the|sentence|suggests?|the\s+text|wished\s+for|summer\s+vacation)\b/g;
const ENGLISH_COMMON_WORD_RE =
  /\b(the|and|that|this|with|from|for|about|according|paragraph|text|cartoon|advertisement|summer|vacation|glaciers|melting|wished|saying|mainly|illustrates|suggests|because|between|through|their|there|would|could|should)\b/g;
const SPANISH_MARKER_RE =
  /\b(segun\s+el\s+texto|segun\s+la\s+vineta|en\s+el\s+texto|en\s+la\s+vineta|el\s+texto\s+senala|la\s+frase|el\s+fragmento|texto\s+en\s+espanol|espanol|vineta|senala|lectura)\b/g;
const SPANISH_COMMON_WORD_RE =
  /\b(el|la|los|las|un|una|unos|unas|del|al|segun|texto|fragmento|anuncio|vineta|senala|lectura|pero|mas|tambien|porque|cuando|donde|hay|son|esta|estan|tiene|puede|sobre|mujer|hombre|nino|nina|anos|pais|dice|habla)\b/g;

function detectForeignLanguage(value: string): ForeignLanguage | "" {
  const text = normalizeLanguageText(value);
  if (ENGLISH_MARKER_RE.test(text)) {
    ENGLISH_MARKER_RE.lastIndex = 0;
    return "english";
  }
  ENGLISH_MARKER_RE.lastIndex = 0;
  if (SPANISH_MARKER_RE.test(text)) {
    SPANISH_MARKER_RE.lastIndex = 0;
    return "spanish";
  }
  SPANISH_MARKER_RE.lastIndex = 0;

  const englishWords = countMatches(text, ENGLISH_COMMON_WORD_RE);
  const spanishWords = countMatches(text, SPANISH_COMMON_WORD_RE);
  if (englishWords >= 8 && englishWords >= spanishWords + 3) {
    return "english";
  }
  if (spanishWords >= 9 && spanishWords >= englishWords + 4) {
    return "spanish";
  }
  return "";
}

function questionLanguageText(question: GeminiQuestion) {
  return [
    question.texto_complementar_html,
    question.enunciado,
    question.alternativa_a,
    question.alternativa_b,
    question.alternativa_c,
    question.alternativa_d,
    question.alternativa_e,
  ]
    .map((value) => String(value ?? ""))
    .join(" ");
}

function applyLanguageTaxonomy(row: CsvRow, question: GeminiQuestion): CsvRow {
  const language = detectForeignLanguage(questionLanguageText(question));
  if (!language) {
    return row;
  }
  return {
    ...row,
    categoria: "Linguagens",
    subcategoria: "Inglês ou Espanhol",
    assunto: language === "english" ? "Inglês" : "Espanhol",
    competencia: "Competência 1",
    habilidade: "H1",
  };
}

const CONTEXT_DEPENDENT_RE =
  /\b(the\s+(?:text|passage|article|excerpt|reading)|this\s+(?:text|passage|article|excerpt)|according\s+to\s+(?:the\s+)?(?:text|passage|article|excerpt)|the\s+text\s+(?:discusses|states|suggests|implies|mentions|addresses)|reading\s+of\s+the\s+(?:first|second|third|fourth|fifth|\d+(?:st|nd|rd|th))\s+paragraph|(?:first|second|third|fourth|fifth|\d+(?:st|nd|rd|th))\s+paragraph|o\s+(?:texto|trecho|fragmento|paragrafo)|este\s+(?:texto|trecho|fragmento|paragrafo)|esse\s+(?:texto|trecho|fragmento|paragrafo)|com\s+base\s+no\s+(?:texto|trecho|fragmento)|de\s+acordo\s+com\s+o\s+(?:texto|trecho|fragmento)|segundo\s+o\s+(?:texto|trecho|fragmento)|no\s+(?:texto|trecho|fragmento),|el\s+texto|este\s+texto|segun\s+el\s+texto|en\s+el\s+texto|(?:primer|segundo|tercer|cuarto|quinto)\s+parrafo)\b/;
const INLINE_CONTEXT_QUOTE_RE = /["'\u201c\u201d\u2018\u2019\u00ab\u00bb]([^"'\u201c\u201d\u2018\u2019\u00ab\u00bb]{20,})["'\u201c\u201d\u2018\u2019\u00ab\u00bb]/;

function plainReviewText(value: string) {
  return value
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/g, "'")
    .replace(/&nbsp;/gi, " ")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

function hasInlineContext(value: string) {
  return INLINE_CONTEXT_QUOTE_RE.test(value) || plainReviewText(value).length >= 700;
}

function missingTextContext(row: CsvRow) {
  if (plainReviewText(row.texto_complementar_html)) {
    return false;
  }
  if (hasInlineContext(row.enunciado)) {
    return false;
  }
  return CONTEXT_DEPENDENT_RE.test(plainReviewText(row.enunciado));
}

function standardCodeFromNumber(banca: string, aplicacao: string, value: string) {
  const number = value.match(/^\D*(\d{1,4})\D*$/)?.[1];
  if (!number) {
    return "";
  }
  return [banca || "PROVA", aplicacao || "GERAL", `Q${number.padStart(3, "0")}`]
    .filter(Boolean)
    .join("_")
    .replace(/[^\w.-]+/g, "_");
}

function createQuestionCode(banca: string, aplicacao: string, question: GeminiQuestion, index: number) {
  const explicitCode = cleanText(question.codigo_questao).replace(/<br>/g, " ").trim();
  const numericCode = standardCodeFromNumber(banca, aplicacao, explicitCode);
  if (numericCode) {
    return numericCode;
  }
  if (explicitCode) {
    return explicitCode;
  }
  const rawNumber = String(question.numero ?? "").match(/\d+/)?.[0] || String(index + 1);
  return [banca || "PROVA", aplicacao || "GERAL", `Q${rawNumber.padStart(3, "0")}`]
    .filter(Boolean)
    .join("_")
    .replace(/[^\w.-]+/g, "_");
}

function getQuestionPage(question: GeminiQuestion, fallbackPage = 1) {
  const page = Number(question.pagina || question.page || fallbackPage);
  return Number.isFinite(page) && page > 0 ? Math.floor(page) : fallbackPage;
}

function findPageAsset(pageAssets: PdfPageAsset[], page: number) {
  return pageAssets.find((asset) => asset.page === page)?.url || pageAssets[0]?.url || "";
}

function toCsvRows(questions: GeminiQuestion[], originalName: string, pageAssets: PdfPageAsset[] = []): CsvRow[] {
  const info = inferExamInfo(originalName);
  return questions.map((question, index) => {
    const row: CsvRow = {
      codigo_questao: createQuestionCode(info.banca, info.aplicacao, question, index),
      banca: cleanText(question.banca) || info.banca,
      aplicacao: cleanText(question.aplicacao) || info.aplicacao,
      categoria: cleanText(question.categoria),
      subcategoria: cleanText(question.subcategoria),
      assunto: cleanText(question.assunto),
      competencia: cleanText(question.competencia),
      habilidade: cleanText(question.habilidade),
      dificuldade: normalizeDifficulty(question.dificuldade),
      enunciado: cleanText(question.enunciado),
      texto_complementar_html: cleanText(question.texto_complementar_html),
      resolucao_html: cleanText(question.resolucao_html),
      imagem_url: cleanText(question.imagem_url) || findPageAsset(pageAssets, getQuestionPage(question, index + 1)),
      alternativa_a: cleanText(question.alternativa_a),
      alternativa_b: cleanText(question.alternativa_b),
      alternativa_c: cleanText(question.alternativa_c),
      alternativa_d: cleanText(question.alternativa_d),
      alternativa_e: cleanText(question.alternativa_e),
      alternativa_correta: normalizeAnswer(question.alternativa_correta),
    };
    return applyLanguageTaxonomy(row, question);
  });
}

function buildCsv(rows: CsvRow[]) {
  const csvStringifier = createObjectCsvStringifier({
    header: CSV_COLUMNS.map((key) => ({ id: key, title: key })),
    fieldDelimiter: ";",
  });
  const csv = csvStringifier.getHeaderString() + csvStringifier.stringifyRecords(rows);
  return csv.startsWith("\uFEFF") ? csv : `\uFEFF${csv}`;
}

function extractJson(text: string) {
  const fenced = text.match(/```(?:json)?\s*([\s\S]*?)```/i)?.[1];
  const candidate = fenced || text;
  const firstArray = candidate.indexOf("[");
  const lastArray = candidate.lastIndexOf("]");
  if (firstArray >= 0 && lastArray > firstArray) {
    return candidate.slice(firstArray, lastArray + 1);
  }
  const firstObject = candidate.indexOf("{");
  const lastObject = candidate.lastIndexOf("}");
  if (firstObject >= 0 && lastObject > firstObject) {
    return candidate.slice(firstObject, lastObject + 1);
  }
  return candidate;
}

function parseQuestions(text: string): GeminiQuestion[] {
  const parsed = JSON.parse(extractJson(text));
  if (Array.isArray(parsed)) {
    return parsed;
  }
  if (Array.isArray(parsed.questoes)) {
    return parsed.questoes;
  }
  if (Array.isArray(parsed.questions)) {
    return parsed.questions;
  }
  throw new Error("A IA nao retornou uma lista de questoes em JSON.");
}

function buildPrompt(originalName: string, startPage?: number, limitPages?: number, documentAiText = "") {
  const info = inferExamInfo(originalName);
  return [
    "Voce e um extrator de provas brasileiras para importacao em CSV.",
    "Leia todas as paginas do PDF anexado e extraia todas as questoes objetivas de multipla escolha.",
    "Nao pare nas primeiras questoes, nao resuma e nao retorne apenas exemplos.",
    "Percorra a prova inteira ate a ultima pagina com questoes.",
    "Retorne exclusivamente JSON valido, sem markdown, no formato {\"questoes\":[...]}",
    "Cada item deve ter exatamente estes campos quando possivel:",
    `${CSV_COLUMNS.join(", ")}, pagina`,
    "O campo pagina deve ser o numero real da pagina do PDF em que a questao aparece.",
    "Use alternativa_a ate alternativa_e para as alternativas. Se nao houver E, deixe vazia.",
    "alternativa_correta deve ser somente A, B, C, D ou E. Se nao souber, deixe vazia.",
    "resolucao_html deve explicar a resposta em HTML simples, sem scripts.",
    "enunciado e texto_complementar_html devem preservar textos, tabelas e formulas como HTML simples quando necessario.",
    "Se a questao ou texto-base/cartum/anuncio/trecho estiver em ingles, use exatamente categoria Linguagens, subcategoria Inglês ou Espanhol, assunto Inglês.",
    "Se a questao ou texto-base/cartum/anuncio/trecho estiver em espanhol, use exatamente categoria Linguagens, subcategoria Inglês ou Espanhol, assunto Espanhol.",
    "Essa regra de idioma vale mesmo quando o tema aparente for filosofia, clima, literatura, sociedade ou qualquer outro assunto.",
    "Nao invente imagens; imagem_url deve ficar vazio.",
    "O sistema vai preencher imagem_url com a imagem da pagina publicada no Cloudinary.",
    "Preserve o numero original de cada questao em codigo_questao ou numero.",
    documentAiText ? "Texto OCR auxiliar do Document AI, use apenas para conferir leitura:" : "",
    documentAiText ? documentAiText.slice(0, 12000) : "",
    `Nome do arquivo: ${originalName}`,
    `Banca inferida: ${info.banca}`,
    `Aplicacao inferida: ${info.aplicacao}`,
    startPage && startPage > 1 ? `Comece na pagina ${startPage}.` : "",
    limitPages && limitPages > 0 ? `Extraia no maximo ${limitPages} pagina(s) a partir da pagina inicial.` : "",
  ].join("\n");
}

function sleep(ms: number) {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

function getRetryDelaysMs() {
  const delays = process.env.VERCEL
    ? process.env.GEMINI_WEB_RETRY_DELAYS_SECONDS || "8,20"
    : process.env.GEMINI_RETRY_DELAYS_SECONDS || "8,20";
  return delays
    .split(",")
    .map((value) => Number(value.trim()))
    .filter((value) => Number.isFinite(value) && value > 0)
    .map((value) => value * 1000);
}

async function requestGeminiQuestions(options: GeminiRequestOptions): Promise<GeminiQuestion[]> {
  const apiKey = process.env.GEMINI_API_KEY?.trim();
  if (!apiKey) {
    throw new Error("GEMINI_API_KEY ausente na Vercel.");
  }

  const model = getGeminiModel();
  const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(apiKey)}`;
  const pageLabel = `${options.startPage || 1}-${options.limitPages ? (options.startPage || 1) + options.limitPages - 1 : "fim"}`;

  options.logger?.({
    source: "google",
    level: "info",
    message: "Extracao Gemini",
    detail: `modelo ${model}; paginas ${pageLabel}`,
  });

  const body = JSON.stringify({
    contents: [
      {
        role: "user",
        parts: [
          { text: buildPrompt(options.originalName, options.startPage, options.limitPages, options.documentAiText) },
          {
            inlineData: {
              mimeType: "application/pdf",
              data: options.pdfBuffer.toString("base64"),
            },
          },
        ],
      },
    ],
    generationConfig: {
      temperature: 0.1,
      maxOutputTokens: 65536,
      responseMimeType: "application/json",
    },
  });

  const retryDelays = getRetryDelaysMs();
  let lastError = "";
  for (let attempt = 0; attempt <= retryDelays.length; attempt += 1) {
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
    });

    const payload = (await response.json()) as GeminiResponse;
    if (!response.ok || payload.error) {
      lastError = payload.error?.message || `Gemini retornou HTTP ${response.status}.`;
      const retryable = response.status === 429 || response.status >= 500 || /high demand|try again|temporar/i.test(lastError);
      if (retryable && attempt < retryDelays.length) {
        options.logger?.({
          source: "google",
          level: "warn",
          message: "Gemini ocupado",
          detail: `paginas ${pageLabel}; tentativa ${attempt + 1}; nova tentativa em ${retryDelays[attempt] / 1000}s`,
        });
        await sleep(retryDelays[attempt]);
        continue;
      }
      throw new Error(lastError);
    }

    const text = payload.candidates?.[0]?.content?.parts?.map((part) => part.text || "").join("\n") || "";
    if (!text.trim()) {
      lastError = `Gemini nao retornou texto. finishReason=${payload.candidates?.[0]?.finishReason || "desconhecido"}`;
      if (attempt < retryDelays.length) {
        await sleep(retryDelays[attempt]);
        continue;
      }
      throw new Error(lastError);
    }

    return parseQuestions(text);
  }

  throw new Error(lastError || "Gemini falhou sem mensagem.");
}

function getBatchConfig() {
  const chunkSize = Number(process.env.GEMINI_PAGE_CHUNK_SIZE || 10);
  const maxPages = Number(process.env.GEMINI_MAX_PAGES || 30);
  return {
    chunkSize: Number.isFinite(chunkSize) && chunkSize > 0 ? Math.floor(chunkSize) : 10,
    maxPages: Number.isFinite(maxPages) && maxPages > 0 ? Math.floor(maxPages) : 30,
  };
}

function dedupeRows(rows: CsvRow[]) {
  const seen = new Set<string>();
  const deduped: CsvRow[] = [];
  for (const row of rows) {
    const key = row.codigo_questao || `${row.enunciado.slice(0, 120)}:${row.alternativa_a}`;
    if (seen.has(key)) {
      continue;
    }
    seen.add(key);
    deduped.push(row);
  }
  return deduped;
}

function rowReviewIssues(row: CsvRow) {
  const issues: string[] = [];
  if (!row.enunciado.trim()) {
    issues.push("enunciado_vazio");
  }
  const missingAlternatives = ["a", "b", "c", "d"].filter((letter) => !row[`alternativa_${letter}` as CsvColumn].trim());
  if (missingAlternatives.length) {
    issues.push(`alternativas_obrigatorias_incompletas_${missingAlternatives.join("").toUpperCase()}`);
  }
  if (missingTextContext(row)) {
    issues.push("texto_base_ausente_para_enunciado_dependente");
  }
  if (!row.alternativa_correta.trim()) {
    issues.push("gabarito_ausente");
  }
  if (!row.resolucao_html.trim()) {
    issues.push("resolucao_ausente");
  }
  return issues;
}

function isCriticalIssue(issue: string) {
  return /^(enunciado_vazio|alternativas_obrigatorias_incompletas|texto_base_ausente)/.test(issue);
}

function buildReviewItems(pageAssets: PdfPageAsset[], rows: CsvRow[] = []) {
  const contentItems: Record<string, unknown>[] = rows.flatMap((row) => {
      const issues = rowReviewIssues(row);
      if (!issues.length) {
        return [];
      }
      const critical = issues.some(isCriticalIssue);
      return [{
        codigo_questao: row.codigo_questao,
        pagina: "",
        review_status: critical ? "bloqueio_revisao" : "revisar_ia",
        review_url: "",
        image_url: "",
        issues: issues.join(" | "),
        suggested_action: critical
          ? "corrigir_texto_base_enunciado_ou_alternativas_antes_de_enviar"
          : "conferir_gabarito_resolucao_e_dificuldade_antes_de_enviar",
      }];
    });

  const pageItems = pageAssets.map((asset) => ({
    codigo_questao: `Pagina ${asset.page}`,
    pagina: asset.page,
    review_status: "publicada_cloudinary",
    review_url: asset.url,
    image_url: asset.url,
    issues: "",
    suggested_action: "Imagem de pagina publicada no Cloudinary e usada em imagem_url.",
  }));
  return [...contentItems, ...pageItems];
}

export async function extractPdfToCsvWithGemini(options: GeminiRequestOptions & {
  runDir: string;
}): Promise<PdfExtractionResult> {
  options.logger?.({
    source: "google",
    level: "info",
    message: "Extracao serverless iniciada",
    detail: `PDF ${(options.pdfBuffer.length / 1024 / 1024).toFixed(1)} MB`,
  });

  const { chunkSize, maxPages } = getBatchConfig();
  const requestedMaxPages = options.limitPages && options.limitPages > 0 ? options.limitPages : maxPages;
  const pagePublish = await publishPdfPageAssets({
    pdfBuffer: options.pdfBuffer,
    originalName: options.originalName,
    maxPages: requestedMaxPages,
    logger: options.logger,
  });

  let documentAiText = "";
  let documentAiPages = 0;
  try {
    const documentAi = await processPdfWithDocumentAi(options.pdfBuffer);
    if (documentAi) {
      documentAiText = documentAi.text;
      documentAiPages = documentAi.pages;
      options.logger?.({
        source: "documentai",
        level: "info",
        message: "Document AI processou o PDF",
        detail: `${documentAi.pages} paginas OCR`,
      });
    }
  } catch (error) {
    options.logger?.({
      source: "documentai",
      level: "warn",
      message: "Document AI falhou",
      detail: error instanceof Error ? error.message : String(error),
    });
  }

  let questions: GeminiQuestion[] = [];
  let partialWarning = "";
  if (options.limitPages && options.limitPages > 0) {
    questions = await requestGeminiQuestions({ ...options, documentAiText });
  } else {
    const firstPage = options.startPage && options.startPage > 0 ? options.startPage : 1;
    const effectiveMaxPages = Math.max(1, Math.min(maxPages, documentAiPages || pagePublish.pages || maxPages));
    const lastStart = firstPage + effectiveMaxPages - 1;
    let emptyBatches = 0;

    for (let page = firstPage; page <= lastStart; page += chunkSize) {
      try {
        const batchQuestions = await requestGeminiQuestions({
          ...options,
          startPage: page,
          limitPages: chunkSize,
          documentAiText,
        });
        options.logger?.({
          source: "google",
          level: "info",
          message: "Bloco processado",
          detail: `paginas ${page}-${page + chunkSize - 1}; ${batchQuestions.length} questoes`,
        });
        questions.push(...batchQuestions);

        if (batchQuestions.length === 0) {
          emptyBatches += 1;
          if (emptyBatches >= 2 && questions.length > 0) {
            break;
          }
        } else {
          emptyBatches = 0;
        }
      } catch (error) {
        const message = error instanceof Error ? error.message : String(error);
        if (!questions.length) {
          throw error;
        }
        partialWarning = `Extracao parcial: Gemini falhou no bloco iniciado na pagina ${page}: ${message}`;
        options.logger?.({
          source: "google",
          level: "warn",
          message: "Extracao parcial",
          detail: partialWarning,
        });
        break;
      }
    }
  }

  const rows = toCsvRows(questions, options.originalName, pagePublish.assets).filter((row) => row.enunciado.trim());
  const dedupedRows = dedupeRows(rows);
  if (!dedupedRows.length) {
    throw new Error("Nenhuma questao objetiva foi extraida do PDF.");
  }

  const csv = buildCsv(dedupedRows);
  await fs.mkdir(options.runDir, { recursive: true });
  await fs.writeFile(path.join(options.runDir, "questoes_para_banco.csv"), csv, "utf8");
  const reviewItems = buildReviewItems(pagePublish.assets, dedupedRows);
  const criticalIssues = reviewItems.filter((item) => item.review_status === "bloqueio_revisao").length;
  const contentIssues = reviewItems.filter((item) => String(item.issues || "").trim()).length;

  options.logger?.({
    source: "system",
    level: criticalIssues || partialWarning ? "warn" : "info",
    message: criticalIssues
      ? "CSV bloqueado para revisao"
      : partialWarning
        ? "CSV parcial pronto na Vercel"
        : "CSV pronto na Vercel",
    detail: criticalIssues
      ? `${criticalIssues} pendencia(s) critica(s) antes do envio`
      : partialWarning || `${dedupedRows.length} questoes; ${pagePublish.assets.length} imagens de pagina`,
  });

  return {
    filename: `${path.basename(options.originalName, path.extname(options.originalName))}_questoes_para_banco.csv`,
    csv,
    runDir: options.runDir,
    audit: {
      total_questions: dedupedRows.length,
      auto_valid: dedupedRows.filter((row) => row.alternativa_a && row.alternativa_b && row.alternativa_c && row.alternativa_d).length,
      serverless: true,
      partial: Boolean(partialWarning),
      warning: partialWarning,
      critical_review_issues: criticalIssues,
    },
    layoutSummary: {
      total_assets: pagePublish.assets.length,
      cloudinary_uploaded: pagePublish.uploaded,
      upload_failed: 0,
    },
    assetAssociation: {
      summary: {
        assigned_assets: dedupedRows.filter((row) => row.imagem_url).length,
        public_assets: pagePublish.assets.length,
      },
    },
    reviewSummary: {
      total_questions: dedupedRows.length,
      questions_with_images: dedupedRows.filter((row) => row.imagem_url).length,
      needs_review: contentIssues + (partialWarning ? 1 : 0),
      critical_issues: criticalIssues,
      image_issues: 0,
      serverless: true,
      warning: partialWarning,
    },
    reviewItems,
    published: criticalIssues === 0,
    stdout: JSON.stringify({ extracted_questions: questions.length, csv_rows: dedupedRows.length, partial: Boolean(partialWarning) }),
    stderr: partialWarning,
  };
}
