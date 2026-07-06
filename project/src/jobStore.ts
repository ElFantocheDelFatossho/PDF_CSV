import fs from "fs";
import path from "path";
import { workspaceRoot } from "./env";

type DatabaseStatement = {
  run: (...values: unknown[]) => unknown;
  all: (...values: unknown[]) => unknown[];
};

type DatabaseSyncLike = {
  exec: (sql: string) => void;
  prepare: (sql: string) => DatabaseStatement;
  close?: () => void;
};

type DatabaseSyncConstructor = new (filePath: string) => DatabaseSyncLike;

const { DatabaseSync } = require("node:sqlite") as { DatabaseSync: DatabaseSyncConstructor };

export type StoredJob = {
  id: string;
  status: string;
  progress: number;
  filename: string;
  createdAt: string;
  updatedAt: string;
  logs: unknown[];
  result?: unknown;
  bancaLearning?: unknown;
  error?: string;
};

let database: DatabaseSyncLike | null = null;

function databasePath() {
  return process.env.JOBS_DB_PATH?.trim() || path.join(workspaceRoot, "saida", "jobs.sqlite");
}

function safeJson(value: unknown) {
  return JSON.stringify(value ?? null);
}

function parseJson<T>(value: unknown, fallback: T): T {
  if (typeof value !== "string" || !value.trim()) {
    return fallback;
  }
  try {
    return JSON.parse(value) as T;
  } catch {
    return fallback;
  }
}

function db() {
  if (database) {
    return database;
  }
  const filePath = databasePath();
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  database = new DatabaseSync(filePath);
  database.exec(`
    CREATE TABLE IF NOT EXISTS job_store_meta (
      key TEXT PRIMARY KEY,
      value TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS jobs (
      id TEXT PRIMARY KEY,
      status TEXT NOT NULL,
      progress INTEGER NOT NULL DEFAULT 0,
      filename TEXT NOT NULL,
      created_at TEXT NOT NULL,
      updated_at TEXT NOT NULL,
      logs_json TEXT NOT NULL DEFAULT '[]',
      result_json TEXT,
      banca_learning_json TEXT,
      error TEXT
    );

    CREATE INDEX IF NOT EXISTS idx_jobs_updated_at ON jobs(updated_at DESC);
  `);
  database
    .prepare("INSERT OR REPLACE INTO job_store_meta (key, value) VALUES ('schema_version', '1')")
    .run();
  return database;
}

export function persistJob(job: StoredJob) {
  db()
    .prepare(
      `
        INSERT INTO jobs (
          id, status, progress, filename, created_at, updated_at,
          logs_json, result_json, banca_learning_json, error
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
          status = excluded.status,
          progress = excluded.progress,
          filename = excluded.filename,
          created_at = excluded.created_at,
          updated_at = excluded.updated_at,
          logs_json = excluded.logs_json,
          result_json = excluded.result_json,
          banca_learning_json = excluded.banca_learning_json,
          error = excluded.error
      `,
    )
    .run(
      job.id,
      job.status,
      Math.round(Number(job.progress) || 0),
      job.filename,
      job.createdAt,
      job.updatedAt,
      safeJson(job.logs || []),
      safeJson(job.result ?? null),
      safeJson(job.bancaLearning ?? null),
      job.error || "",
    );
}

export function loadStoredJobs(limit = 200): StoredJob[] {
  const rows = db()
    .prepare(
      `
        SELECT id, status, progress, filename, created_at, updated_at,
               logs_json, result_json, banca_learning_json, error
        FROM jobs
        ORDER BY updated_at DESC
        LIMIT ?
      `,
    )
    .all(limit) as Array<Record<string, unknown>>;

  return rows.map((row) => ({
    id: String(row.id || ""),
    status: String(row.status || "failed"),
    progress: Number(row.progress || 0),
    filename: String(row.filename || ""),
    createdAt: String(row.created_at || ""),
    updatedAt: String(row.updated_at || ""),
    logs: parseJson<unknown[]>(row.logs_json, []),
    result: parseJson<unknown>(row.result_json, null) || undefined,
    bancaLearning: parseJson<unknown>(row.banca_learning_json, null) || undefined,
    error: String(row.error || ""),
  }));
}

export function jobStorePath() {
  return databasePath();
}

export function resetJobStoreForTests() {
  if (process.env.NODE_ENV !== "test") {
    throw new Error("resetJobStoreForTests so pode ser usado em ambiente de teste.");
  }
  database?.close?.();
  database = null;
}
