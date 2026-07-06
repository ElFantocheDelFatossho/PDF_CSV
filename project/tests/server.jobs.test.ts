import fs from "fs/promises";
import http from "http";
import os from "os";
import path from "path";
import { afterAll, afterEach, beforeAll, describe, expect, it, vi } from "vitest";

const workspaceRoot = path.resolve(process.cwd(), "..");
const uiPdfFixture = path.join(workspaceRoot, "saida", "ui_pdf", "UNICAMP_2026_F1_PROVA_1783271139782_591c62a8");
const duplicateCodeFixture = path.join(workspaceRoot, "saida", "full_pdf_test_20260705_205042");

type PublicJob = {
  id: string;
  status: string;
  error?: string;
  logs?: Array<{ message?: string; detail?: string }>;
  result?: {
    runDir?: string;
    reviewItems?: Array<Record<string, unknown>>;
  } | null;
};

let server: http.Server;
let baseUrl = "";
let originalPythonPath = process.env.PYTHONPATH;
let originalOutputDir = process.env.PROVAS_AI_OUTPUT_DIR;
let originalTimeout = process.env.PDF_JOB_TIMEOUT_MS;
let originalFixture = process.env.PDF_EXTRACTOR_FIXTURE_RUN_DIR;

function restoreEnv(name: string, value: string | undefined) {
  if (value === undefined) {
    delete process.env[name];
    return;
  }
  process.env[name] = value;
}

async function copyIfExists(source: string, target: string) {
  try {
    await fs.mkdir(path.dirname(target), { recursive: true });
    await fs.copyFile(source, target);
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== "ENOENT") {
      throw error;
    }
  }
}

async function copyFixtureSubset(sourceRunDir: string) {
  const targetRunDir = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-fixture-run-"));
  for (const fileName of [
    "questoes_para_banco.csv",
    "audit.json",
    "asset_question_map.json",
    "layout_manifest.json",
    "pre_export_review.json",
    "questions_enriched.jsonl",
    "questions_platform.jsonl",
    "questions_published.jsonl",
    "questions.jsonl",
  ]) {
    await copyIfExists(path.join(sourceRunDir, fileName), path.join(targetRunDir, fileName));
  }
  await copyIfExists(
    path.join(sourceRunDir, "revisao_pre_export", "manifesto_revisao.json"),
    path.join(targetRunDir, "revisao_pre_export", "manifesto_revisao.json"),
  );
  return targetRunDir;
}

function pdfForm(filename = "fixture.pdf") {
  const form = new FormData();
  form.append("pdf", new Blob([Buffer.from("%PDF-1.4\n% fixture\n")], { type: "application/pdf" }), filename);
  return form;
}

async function waitForJobStatus(jobId: string, statuses: string[], timeoutMs = 6000): Promise<PublicJob> {
  const deadline = Date.now() + timeoutMs;
  let lastJob: PublicJob | null = null;
  while (Date.now() < deadline) {
    const response = await fetch(`${baseUrl}/api/jobs/${jobId}`);
    expect(response.status).toBe(200);
    lastJob = (await response.json()) as PublicJob;
    if (statuses.includes(lastJob.status)) {
      return lastJob;
    }
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  throw new Error(`Job ${jobId} nao chegou em ${statuses.join(", ")}. Ultimo status: ${lastJob?.status || "desconhecido"}`);
}

async function postPdfJob(filename = "fixture.pdf") {
  const response = await fetch(`${baseUrl}/api/pdf-jobs`, {
    method: "POST",
    body: pdfForm(filename),
  });
  expect(response.status).toBe(202);
  return (await response.json()) as PublicJob;
}

async function createHangingPythonModule() {
  const moduleRoot = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-hanging-python-"));
  const packageDir = path.join(moduleRoot, "provas_ai");
  await fs.mkdir(packageDir, { recursive: true });
  await fs.writeFile(path.join(packageDir, "__init__.py"), "", "utf8");
  await fs.writeFile(
    path.join(packageDir, "__main__.py"),
    [
      "import sys",
      "import time",
      "print('fake provas_ai pipeline started', flush=True)",
      "sys.stderr.write('fake provas_ai still running\\n')",
      "sys.stderr.flush()",
      "time.sleep(60)",
    ].join("\n"),
    "utf8",
  );
  return moduleRoot;
}

async function createProgressPythonModule() {
  const moduleRoot = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-progress-python-"));
  const packageDir = path.join(moduleRoot, "provas_ai");
  await fs.mkdir(packageDir, { recursive: true });
  await fs.writeFile(path.join(packageDir, "__init__.py"), "", "utf8");
  await fs.writeFile(
    path.join(packageDir, "__main__.py"),
    [
      "import time",
      "print('IA Gemini: enriquecendo questoes 45-48 de 90', flush=True)",
      "time.sleep(60)",
    ].join("\n"),
    "utf8",
  );
  return moduleRoot;
}

beforeAll(async () => {
  vi.resetModules();
  const app = (await import("../src/server")).default;
  await new Promise<void>((resolve) => {
    server = app.listen(0, "127.0.0.1", () => {
      const address = server.address();
      if (address && typeof address === "object") {
        baseUrl = `http://127.0.0.1:${address.port}`;
      }
      resolve();
    });
  });
});

afterEach(() => {
  restoreEnv("PYTHONPATH", originalPythonPath);
  restoreEnv("PROVAS_AI_OUTPUT_DIR", originalOutputDir);
  restoreEnv("PDF_JOB_TIMEOUT_MS", originalTimeout);
  restoreEnv("PDF_EXTRACTOR_FIXTURE_RUN_DIR", originalFixture);
});

afterAll(async () => {
  await new Promise<void>((resolve, reject) => {
    server.close((error) => (error ? reject(error) : resolve()));
  });
});

describe("server job lifecycle with real extraction fixtures", () => {
  it("cria job por upload e permite aprovar uma questao via endpoint de revisao", async () => {
    const fixtureRunDir = await copyFixtureSubset(uiPdfFixture);
    process.env.PDF_EXTRACTOR_FIXTURE_RUN_DIR = fixtureRunDir;

    const created = await postPdfJob("UNICAMP_2026_F1_PROVA.pdf");
    expect(created.status).toBe("queued");

    const reviewJob = await waitForJobStatus(created.id, ["review"]);
    expect(reviewJob.result?.runDir).toBe(fixtureRunDir);

    const questionsResponse = await fetch(`${baseUrl}/api/jobs/${created.id}/questions`);
    expect(questionsResponse.status).toBe(200);
    const questionsBody = (await questionsResponse.json()) as {
      questions: Array<{ code: string; ready: boolean; question: Record<string, unknown> }>;
    };
    const target = questionsBody.questions.find((item) => item.code === "UNCP2026-F1-Q05") || questionsBody.questions[0];
    expect(target?.code).toBeTruthy();

    const patchResponse = await fetch(`${baseUrl}/api/jobs/${created.id}/questions/${encodeURIComponent(target.code)}`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        status_validacao: "pronta_para_exportacao",
        resposta_correta: "D",
        dificuldade: "Média",
      }),
    });
    expect(patchResponse.status).toBe(200);
    const patchBody = (await patchResponse.json()) as { ready: boolean; question: Record<string, unknown>; csvLine: string };

    expect(patchBody.ready).toBe(true);
    expect(patchBody.question.status_validacao).toBe("pronta_para_exportacao");
    expect(patchBody.csvLine).toContain(target.code);
  });

  it("bloqueia publish quando a revisao real contem codigo_duplicado critico", async () => {
    const fixtureRunDir = await copyFixtureSubset(duplicateCodeFixture);
    process.env.PDF_EXTRACTOR_FIXTURE_RUN_DIR = fixtureRunDir;

    const created = await postPdfJob("UNICAMP_2026_F1_PROVA_DUPLICADOS.pdf");
    await waitForJobStatus(created.id, ["review"]);

    const reviewResponse = await fetch(`${baseUrl}/api/jobs/${created.id}/review`);
    expect(reviewResponse.status).toBe(200);
    const reviewBody = (await reviewResponse.json()) as { items: Array<Record<string, unknown>> };
    expect(reviewBody.items.some((item) => String(item.issues || "").includes("codigo_duplicado"))).toBe(true);

    const publishResponse = await fetch(`${baseUrl}/api/jobs/${created.id}/publish`, { method: "POST" });
    expect(publishResponse.status).toBe(409);
    const publishBody = (await publishResponse.json()) as PublicJob & { message?: string };

    expect(publishBody.message || "").toContain("pendencias criticas");
    expect(publishBody.logs?.some((log) => log.message === "Salvamento bloqueado")).toBe(true);
  });
});

describe("server cancellation and Python timeout", () => {
  it("cancela um job em execucao usando o endpoint /cancel", async () => {
    const fakePythonRoot = await createHangingPythonModule();
    delete process.env.PDF_EXTRACTOR_FIXTURE_RUN_DIR;
    process.env.PYTHONPATH = [fakePythonRoot, originalPythonPath || ""].filter(Boolean).join(path.delimiter);
    process.env.PROVAS_AI_OUTPUT_DIR = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-cancel-output-"));
    process.env.PDF_JOB_TIMEOUT_MS = "60000";

    const created = await postPdfJob("cancelavel.pdf");
    await waitForJobStatus(created.id, ["running"]);
    await new Promise((resolve) => setTimeout(resolve, 150));

    const cancelResponse = await fetch(`${baseUrl}/api/jobs/${created.id}/cancel`, { method: "POST" });
    expect(cancelResponse.status).toBe(200);
    const cancelled = (await cancelResponse.json()) as PublicJob;
    expect(cancelled.status).toBe("failed");
    expect(cancelled.error || "").toContain("cancel");

    const finalJob = await waitForJobStatus(created.id, ["failed"]);
    expect(finalJob.logs?.some((log) => log.message === "Processo cancelado")).toBe(true);
  });

  it("marca o job como failed quando o subprocesso Python excede PDF_JOB_TIMEOUT_MS", async () => {
    const fakePythonRoot = await createHangingPythonModule();
    delete process.env.PDF_EXTRACTOR_FIXTURE_RUN_DIR;
    process.env.PYTHONPATH = [fakePythonRoot, originalPythonPath || ""].filter(Boolean).join(path.delimiter);
    process.env.PROVAS_AI_OUTPUT_DIR = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-timeout-output-"));
    process.env.PDF_JOB_TIMEOUT_MS = "200";

    const created = await postPdfJob("timeout.pdf");
    const failed = await waitForJobStatus(created.id, ["failed"], 8000);

    expect(failed.error || "").toContain("timeout");
    expect(failed.logs?.some((log) => String(log.detail || log.message || "").includes("timeout"))).toBe(true);
  });

  it("atualiza progresso durante logs de enriquecimento da IA", async () => {
    const fakePythonRoot = await createProgressPythonModule();
    delete process.env.PDF_EXTRACTOR_FIXTURE_RUN_DIR;
    process.env.PYTHONPATH = [fakePythonRoot, originalPythonPath || ""].filter(Boolean).join(path.delimiter);
    process.env.PROVAS_AI_OUTPUT_DIR = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-progress-output-"));
    process.env.PDF_JOB_TIMEOUT_MS = "60000";

    const created = await postPdfJob("progresso.pdf");
    const deadline = Date.now() + 5000;
    let observedProgress = 0;
    while (Date.now() < deadline) {
      const response = await fetch(`${baseUrl}/api/jobs/${created.id}`);
      expect(response.status).toBe(200);
      const job = (await response.json()) as PublicJob & { progress?: number };
      observedProgress = Math.max(observedProgress, Number(job.progress || 0));
      if (observedProgress >= 65) {
        break;
      }
      await new Promise((resolve) => setTimeout(resolve, 50));
    }

    await fetch(`${baseUrl}/api/jobs/${created.id}/cancel`, { method: "POST" });
    expect(observedProgress).toBeGreaterThanOrEqual(65);
  });
});

describe("server error mapping for invalid PDFs", () => {
  it("retorna 422 amigavel quando o subprocesso Python sinaliza PdfUnprocessableError", async () => {
    const form = new FormData();
    form.append("pdf", new Blob([Buffer.from("arquivo corrompido", "utf8")], { type: "application/pdf" }), "corrompido.pdf");

    const response = await fetch(`${baseUrl}/api/pdf-to-csv`, {
      method: "POST",
      body: form,
    });
    const body = (await response.json()) as { message?: string };
    expect(response.status).toBe(422);
    expect(body.message || "").toContain("Nao foi possivel abrir o PDF");
  });
});
