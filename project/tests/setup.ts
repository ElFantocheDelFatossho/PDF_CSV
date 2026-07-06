import fs from "fs";
import os from "os";
import path from "path";

const testRoot = path.join(os.tmpdir(), "provas-ai-vitest", String(process.pid));
fs.mkdirSync(testRoot, { recursive: true });

const defaultJobsDbPath = path.join(testRoot, "jobs.sqlite");
process.env.VITEST_DEFAULT_JOBS_DB_PATH = defaultJobsDbPath;
process.env.JOBS_DB_PATH = defaultJobsDbPath;
process.env.PROVAS_AI_DISABLE_AUTOMATIC_BANCA_LEARNING = "1";
