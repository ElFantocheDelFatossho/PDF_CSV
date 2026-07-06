import fs from "fs";
import path from "path";
import { Readable } from "stream";
import { parse } from "csv-parse";
import { createObjectCsvStringifier } from "csv-writer";
import { cloudinary, configureCloudinary } from "./cloudinaryConfig";

export type CsvRecord = Record<string, string>;

export type ProcessCsvStats = {
  rows: number;
  imageFields: number;
  imagesUploaded: number;
  imagesSkipped: number;
  imagesFailed: number;
  failures: Array<{
    row: number;
    source: string;
    message: string;
  }>;
};

export type ProcessCsvResult = {
  csv: string;
  columns: string[];
  records: CsvRecord[];
  stats: ProcessCsvStats;
};

type ProcessCsvOptions = {
  baseDir: string;
  logger?: (message: string) => void;
};

type ProcessCsvFileOptions = ProcessCsvOptions & {
  inputFile: string;
  outputFile: string;
};

const CSV_FORMULA_PREFIXES = new Set(["=", "+", "-", "@"]);

function withUtf8Bom(csv: string) {
  return csv.startsWith("\uFEFF") ? csv : `\uFEFF${csv}`;
}

function createInitialStats(): ProcessCsvStats {
  return {
    rows: 0,
    imageFields: 0,
    imagesUploaded: 0,
    imagesSkipped: 0,
    imagesFailed: 0,
    failures: [],
  };
}

function resolveImageSource(value: string, baseDir: string) {
  const trimmed = value.trim();

  if (/^https?:\/\//i.test(trimmed) || path.isAbsolute(trimmed)) {
    return trimmed;
  }

  return path.join(baseDir, trimmed);
}

function splitImageField(value: string) {
  return value
    .split(/\s+\|\s+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function getErrorMessage(error: unknown) {
  return error instanceof Error ? error.message : String(error);
}

function sanitizeCsvField(value: string) {
  const normalizedLineBreaks = value.replace(/\r\n?/g, "\n");
  const cleanedControls = normalizedLineBreaks.replace(/[\x00-\x08\x0B\x0C\x0E-\x1F]/g, " ");
  const firstCharacter = cleanedControls[0] || "";
  // Neutraliza formula injection antes de regravar o CSV consumido em Excel/Sheets.
  return CSV_FORMULA_PREFIXES.has(firstCharacter) ? `'${cleanedControls}` : cleanedControls;
}

function sanitizeCsvRecord(record: CsvRecord) {
  const sanitized: CsvRecord = {};
  for (const [key, value] of Object.entries(record)) {
    sanitized[key] = sanitizeCsvField(value);
  }
  return sanitized;
}

async function uploadImage(source: string, baseDir: string) {
  const result = await cloudinary.uploader.upload(resolveImageSource(source, baseDir));
  return result.secure_url;
}

async function processImageField(
  value: string,
  rowNumber: number,
  options: ProcessCsvOptions,
  stats: ProcessCsvStats,
) {
  const sources = splitImageField(value);
  const updatedSources: string[] = [];

  stats.imageFields += 1;

  for (const source of sources) {
    if (/^https:\/\/res\.cloudinary\.com\//i.test(source)) {
      updatedSources.push(source);
      stats.imagesSkipped += 1;
      continue;
    }

    try {
      const uploadedUrl = await uploadImage(source, options.baseDir);
      updatedSources.push(uploadedUrl);
      stats.imagesUploaded += 1;
      options.logger?.(`Imagem enviada: ${uploadedUrl}`);
    } catch (error) {
      updatedSources.push(source);
      stats.imagesFailed += 1;
      stats.failures.push({
        row: rowNumber,
        source,
        message: getErrorMessage(error),
      });
      options.logger?.(`Erro ao enviar imagem da linha ${rowNumber}: ${source}`);
    }
  }

  return updatedSources.join(" | ");
}

export async function processCsvStream(stream: Readable, options: ProcessCsvOptions): Promise<ProcessCsvResult> {
  configureCloudinary();

  const records: CsvRecord[] = [];
  const stats = createInitialStats();
  let columns: string[] = [];

  const parser = stream.pipe(
    parse({
      bom: true,
      columns: (header) => {
        columns = header.map((column: string) => column.trim());
        return columns;
      },
      delimiter: ";",
      skip_empty_lines: true,
      trim: true,
    }),
  );

  for await (const record of parser as AsyncIterable<CsvRecord>) {
    stats.rows += 1;
    const sanitizedRecord = sanitizeCsvRecord(record);

    if (sanitizedRecord.imagem_url?.trim()) {
      sanitizedRecord.imagem_url = await processImageField(sanitizedRecord.imagem_url, stats.rows, options, stats);
    }

    records.push(sanitizedRecord);
  }

  if (columns.length === 0) {
    throw new Error("CSV sem cabecalho.");
  }

  const csvStringifier = createObjectCsvStringifier({
    header: columns.map((key) => ({ id: key, title: key })),
    fieldDelimiter: ";",
  });

  const csv = csvStringifier.getHeaderString() + csvStringifier.stringifyRecords(records);
  return {
    csv: withUtf8Bom(csv),
    columns,
    records,
    stats,
  };
}

export async function processCsvBuffer(buffer: Buffer, options: ProcessCsvOptions) {
  return processCsvStream(Readable.from([buffer]), options);
}

export async function processCsvFile(options: ProcessCsvFileOptions) {
  const result = await processCsvStream(fs.createReadStream(options.inputFile), options);
  await fs.promises.writeFile(options.outputFile, result.csv, "utf8");
  return result;
}
