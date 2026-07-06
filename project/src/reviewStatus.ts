import fs from "fs";
import path from "path";
import { workspaceRoot } from "./env";

type StatusConfig = {
  label?: string;
  questionStatus?: boolean;
  reviewStatus?: boolean;
  readyForExport?: boolean;
  critical?: boolean;
  legacy?: boolean;
};

type StatusCatalog = {
  statuses?: Record<string, StatusConfig>;
  criticalIssuePrefixes?: string[];
};

let cachedCatalog: StatusCatalog | null = null;

function loadCatalog(): StatusCatalog {
  if (cachedCatalog) {
    return cachedCatalog;
  }
  const filePath = path.join(workspaceRoot, "config", "review_statuses.json");
  try {
    cachedCatalog = JSON.parse(fs.readFileSync(filePath, "utf8")) as StatusCatalog;
  } catch {
    cachedCatalog = { statuses: {}, criticalIssuePrefixes: [] };
  }
  return cachedCatalog;
}

function statusConfig(status: string) {
  return loadCatalog().statuses?.[String(status || "").trim()] || null;
}

export function knownStatus(status: string) {
  return Boolean(statusConfig(status));
}

export function statusReadyForExport(status: string) {
  return Boolean(statusConfig(status)?.readyForExport);
}

export function statusIsCritical(status: string) {
  return Boolean(statusConfig(status)?.critical);
}

export function criticalIssuePrefixes() {
  return (loadCatalog().criticalIssuePrefixes || []).filter(Boolean);
}

export function statusCatalogPayload() {
  return loadCatalog();
}
