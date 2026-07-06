import http from "http";
import fs from "fs/promises";
import os from "os";
import path from "path";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";

let server: http.Server;
let baseUrl = "";
let app: (typeof import("../src/server"))["default"];
let clearJobsForTests: (typeof import("../src/server"))["clearJobsForTests"];

describe("server API smoke contract", () => {
  beforeAll(async () => {
    const tempRoot = await fs.mkdtemp(path.join(os.tmpdir(), "provas-ai-server-status-"));
    process.env.JOBS_DB_PATH = path.join(tempRoot, "jobs.sqlite");
    vi.resetModules();
    const serverModule = await import("../src/server");
    app = serverModule.default;
    clearJobsForTests = serverModule.clearJobsForTests;
    clearJobsForTests();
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

  afterAll(async () => {
    clearJobsForTests();
    delete process.env.JOBS_DB_PATH;
    await new Promise<void>((resolve, reject) => {
      server.close((error) => (error ? reject(error) : resolve()));
    });
  });

  it("serves /api/status with job store and provider status fields", async () => {
    const response = await fetch(`${baseUrl}/api/status`);
    expect(response.status).toBe(200);
    const body = (await response.json()) as Record<string, unknown>;

    expect(body.cloudinary).toBeTruthy();
    expect(body.documentAi).toBeTruthy();
    expect(body.gemini).toBeTruthy();
    expect(body.openai).toBeTruthy();
    expect(body.jobStore).toBeTruthy();
  });

  it("returns JSON 404 for unknown API routes", async () => {
    const response = await fetch(`${baseUrl}/api/rota-inexistente`);
    expect(response.status).toBe(404);
    expect(response.headers.get("content-type")).toContain("application/json");
    const body = (await response.json()) as { message?: string };
    expect(body.message || "").toContain("Rota da API");
  });
});
