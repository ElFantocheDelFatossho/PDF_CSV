import path from "path";
import { config as loadDotenv } from "dotenv";

function inferProjectRoot() {
  if (process.env.PROJECT_ROOT?.trim()) {
    return path.resolve(process.env.PROJECT_ROOT);
  }

  if (process.env.VERCEL) {
    return process.cwd();
  }

  return path.resolve(__dirname, "..");
}

export const projectRoot = inferProjectRoot();
export const workspaceRoot = path.resolve(
  process.env.WORKSPACE_ROOT?.trim() || (process.env.VERCEL ? projectRoot : path.resolve(projectRoot, "..")),
);

loadDotenv({ path: path.join(projectRoot, ".env"), override: true });
if (!process.env.VERCEL) {
  loadDotenv({ path: path.join(projectRoot, ".env.local"), override: true });
}
if (workspaceRoot !== projectRoot) {
  loadDotenv({ path: path.join(workspaceRoot, ".env"), override: false });
  if (!process.env.VERCEL) {
    loadDotenv({ path: path.join(workspaceRoot, ".env.local"), override: false });
  }
}
