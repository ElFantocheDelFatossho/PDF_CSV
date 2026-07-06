import fs from "fs/promises";
import os from "os";
import path from "path";
import { afterEach, describe, expect, it, vi } from "vitest";

type JobStoreModule = typeof import("../src/jobStore");

async function loadJobStore(dbPath: string): Promise<JobStoreModule> {
  process.env.JOBS_DB_PATH = dbPath;
  vi.resetModules();
  const jobStore = await import("../src/jobStore");
  jobStore.resetJobStoreForTests();
  return jobStore;
}

afterEach(async () => {
  delete process.env.JOBS_DB_PATH;
});

describe("jobStore persistence", () => {
  it("persists and reloads jobs including stored error payloads", async () => {
    const tempRoot = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-jobstore-"));
    const dbPath = path.join(tempRoot, "jobs.sqlite");
    const jobStore = await loadJobStore(dbPath);

    jobStore.persistJob({
      id: "job-failed",
      status: "failed",
      progress: 100,
      filename: "fixture.pdf",
      createdAt: "2026-07-05T20:00:00.000Z",
      updatedAt: "2026-07-05T20:01:00.000Z",
      logs: [{ id: 1, message: "falhou" }],
      result: { runDir: "D:\\PDF CSV\\saida\\ui_pdf\\fixture" },
      bancaLearning: { banca: "UNICAMP", learnedInsights: ["teste"] },
      error: "Pipeline Python falhou: timeout",
    });

    jobStore.persistJob({
      id: "job-review",
      status: "review",
      progress: 92,
      filename: "fixture-review.pdf",
      createdAt: "2026-07-05T20:02:00.000Z",
      updatedAt: "2026-07-05T20:03:00.000Z",
      logs: [{ id: 1, message: "ok" }],
      result: { reviewSummary: { total_questions: 10 } },
      bancaLearning: { banca: "FUVEST" },
      error: "",
    });

    jobStore.resetJobStoreForTests();
    const reloaded = (await import("../src/jobStore")).loadStoredJobs(10);

    expect(reloaded).toHaveLength(2);
    expect(reloaded[0]).toMatchObject({
      id: "job-review",
      status: "review",
      progress: 92,
      filename: "fixture-review.pdf",
      error: "",
    });
    expect(reloaded[1]).toMatchObject({
      id: "job-failed",
      status: "failed",
      progress: 100,
      filename: "fixture.pdf",
      error: "Pipeline Python falhou: timeout",
    });
    expect(reloaded[1].result).toEqual({ runDir: "D:\\PDF CSV\\saida\\ui_pdf\\fixture" });
    expect(reloaded[1].bancaLearning).toEqual({ banca: "UNICAMP", learnedInsights: ["teste"] });
    expect(Array.isArray(reloaded[1].logs)).toBe(true);
  });
});
