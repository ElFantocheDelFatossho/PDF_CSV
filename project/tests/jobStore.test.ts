import fs from "fs/promises";
import os from "os";
import path from "path";
import { afterEach, describe, expect, it, vi } from "vitest";

type JobStoreModule = typeof import("../src/jobStore");

let loadedStore: JobStoreModule | null = null;

async function loadJobStore() {
  const tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-jobstore-"));
  process.env.JOBS_DB_PATH = path.join(tempDir, "jobs.sqlite");
  vi.resetModules();
  loadedStore = await import("../src/jobStore");
  return loadedStore;
}

afterEach(() => {
  loadedStore?.resetJobStoreForTests();
  loadedStore = null;
  process.env.JOBS_DB_PATH = process.env.VITEST_DEFAULT_JOBS_DB_PATH;
});

describe("jobStore SQLite persistence", () => {
  it("persiste e recarrega snapshots de job, incluindo erro gravado", async () => {
    const { jobStorePath, loadStoredJobs, persistJob } = await loadJobStore();
    const createdAt = "2026-07-05T12:00:00.000Z";

    persistJob({
      id: "job-failed-1",
      status: "failed",
      progress: 100,
      filename: "fixture.pdf",
      createdAt,
      updatedAt: "2026-07-05T12:05:00.000Z",
      logs: [{ source: "system", level: "error", message: "falhou" }],
      result: { runDir: "saida/ui_pdf/fixture" },
      bancaLearning: { banca: "UNICAMP" },
      error: "Pipeline Python falhou: timeout",
    });

    await expect(fs.access(jobStorePath())).resolves.toBeUndefined();
    const jobs = loadStoredJobs();

    expect(jobs).toHaveLength(1);
    expect(jobs[0]).toMatchObject({
      id: "job-failed-1",
      status: "failed",
      progress: 100,
      filename: "fixture.pdf",
      createdAt,
      error: "Pipeline Python falhou: timeout",
    });
    expect(jobs[0].logs).toEqual([{ source: "system", level: "error", message: "falhou" }]);
    expect(jobs[0].result).toEqual({ runDir: "saida/ui_pdf/fixture" });
    expect(jobs[0].bancaLearning).toEqual({ banca: "UNICAMP" });
  });

  it("atualiza o mesmo job sem duplicar linhas", async () => {
    const { loadStoredJobs, persistJob } = await loadJobStore();
    const base = {
      id: "job-update-1",
      filename: "fixture.pdf",
      createdAt: "2026-07-05T12:00:00.000Z",
      logs: [],
    };

    persistJob({
      ...base,
      status: "running",
      progress: 35,
      updatedAt: "2026-07-05T12:01:00.000Z",
    });
    persistJob({
      ...base,
      status: "failed",
      progress: 100,
      updatedAt: "2026-07-05T12:02:00.000Z",
      error: "cancelado",
    });

    const jobs = loadStoredJobs();
    expect(jobs).toHaveLength(1);
    expect(jobs[0].status).toBe("failed");
    expect(jobs[0].progress).toBe(100);
    expect(jobs[0].error).toBe("cancelado");
  });
});
