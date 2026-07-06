import { GoogleAuth } from "google-auth-library";
import { execFile } from "child_process";
import { promisify } from "util";
import { getDocumentAiStatus } from "./documentAiStatus";

const execFileAsync = promisify(execFile);

type DocumentAiProcessResponse = {
  document?: {
    text?: string;
    pages?: unknown[];
  };
  error?: {
    message?: string;
    status?: string;
  };
};

function getServiceAccountJson() {
  const raw =
    process.env.GOOGLE_SERVICE_ACCOUNT_JSON?.trim() ||
    process.env.GOOGLE_APPLICATION_CREDENTIALS_JSON?.trim() ||
    process.env.DOCUMENTAI_SERVICE_ACCOUNT_JSON?.trim() ||
    "";
  if (!raw) {
    return null;
  }
  return JSON.parse(raw);
}

async function getGcloudAccessToken(gcloudPath: string, projectId: string) {
  const args = ["auth", "print-access-token"];
  if (projectId) {
    args.push(`--project=${projectId}`);
  }
  const { stdout } = await execFileAsync(gcloudPath, args, { windowsHide: true, timeout: 30000 });
  const token = stdout.trim();
  if (!token) {
    throw new Error("gcloud retornou token vazio para Document AI.");
  }
  return token;
}

async function getAccessToken(status: ReturnType<typeof getDocumentAiStatus>) {
  if (status.authMode === "gcloud") {
    return getGcloudAccessToken(status.gcloudPath, status.projectId);
  }
  const credentials = getServiceAccountJson();
  const auth = new GoogleAuth({
    credentials: credentials || undefined,
    scopes: ["https://www.googleapis.com/auth/cloud-platform"],
  });
  const client = await auth.getClient();
  const token = await client.getAccessToken();
  if (!token.token) {
    throw new Error("Document AI nao retornou token de acesso.");
  }
  return token.token;
}

export async function processPdfWithDocumentAi(pdfBuffer: Buffer) {
  const status = getDocumentAiStatus();
  if (!status.configured) {
    return null;
  }

  const token = await getAccessToken(status);
  const endpoint = `https://${status.location}-documentai.googleapis.com/v1/${status.resourceName}:process`;
  const response = await fetch(endpoint, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      rawDocument: {
        content: pdfBuffer.toString("base64"),
        mimeType: "application/pdf",
      },
    }),
  });
  const payload = (await response.json()) as DocumentAiProcessResponse;
  if (!response.ok || payload.error) {
    throw new Error(payload.error?.message || `Document AI retornou HTTP ${response.status}.`);
  }

  return {
    text: payload.document?.text || "",
    pages: payload.document?.pages?.length || 0,
  };
}
