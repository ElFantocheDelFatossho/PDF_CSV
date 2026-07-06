import "./env";
import { existsSync } from "fs";
import path from "path";

type DocumentAiStatus = {
  configured: boolean;
  projectId: string;
  location: string;
  processorId: string;
  processorVersionId: string;
  adcPath: string;
  gcloudPath: string;
  authMode: "service_account_json" | "adc" | "gcloud" | "missing";
  resourceName: string;
  missing: string[];
};

function defaultAdcPath() {
  if (process.env.APPDATA) {
    return path.join(process.env.APPDATA, "gcloud", "application_default_credentials.json");
  }
  return path.join(process.env.HOME || "", ".config", "gcloud", "application_default_credentials.json");
}

function firstExistingPath(values: string[]) {
  return values.find((value) => value && existsSync(value)) || "";
}

export function getDocumentAiStatus(): DocumentAiStatus {
  const projectId =
    process.env.DOCUMENTAI_PROJECT_ID?.trim() ||
    process.env.GOOGLE_CLOUD_PROJECT?.trim() ||
    process.env.GOOGLE_PROJECT_ID?.trim() ||
    "";
  const location = process.env.DOCUMENTAI_LOCATION?.trim() || "us";
  const processorId = process.env.DOCUMENTAI_PROCESSOR_ID?.trim() || "";
  const processorVersionId = process.env.DOCUMENTAI_PROCESSOR_VERSION_ID?.trim() || "";
  const serviceAccountJson =
    process.env.GOOGLE_SERVICE_ACCOUNT_JSON?.trim() ||
    process.env.GOOGLE_APPLICATION_CREDENTIALS_JSON?.trim() ||
    process.env.DOCUMENTAI_SERVICE_ACCOUNT_JSON?.trim() ||
    "";
  const adcPath = firstExistingPath([process.env.GOOGLE_APPLICATION_CREDENTIALS?.trim() || "", defaultAdcPath()]);
  const gcloudPath = firstExistingPath([
    process.env.GCLOUD_CMD?.trim() || "",
    path.join(
      process.env.LOCALAPPDATA || "",
      "Programs",
      "google-cloud-cli-portable",
      "google-cloud-sdk",
      "bin",
      "gcloud.cmd",
    ),
    "C:\\Program Files (x86)\\Google\\Cloud SDK\\google-cloud-sdk\\bin\\gcloud.cmd",
    "C:\\Program Files\\Google\\Cloud SDK\\google-cloud-sdk\\bin\\gcloud.cmd",
  ]);
  const authMode = serviceAccountJson ? "service_account_json" : adcPath ? "adc" : gcloudPath ? "gcloud" : "missing";
  const resourceName =
    projectId && processorId
      ? `projects/${projectId}/locations/${location}/processors/${processorId}${
          processorVersionId ? `/processorVersions/${processorVersionId}` : ""
        }`
      : "";
  const missing = [
    projectId ? "" : "DOCUMENTAI_PROJECT_ID",
    processorId ? "" : "DOCUMENTAI_PROCESSOR_ID",
    authMode !== "missing" ? "" : "GOOGLE_SERVICE_ACCOUNT_JSON, ADC ou gcloud",
  ].filter(Boolean);

  return {
    configured: missing.length === 0,
    projectId,
    location,
    processorId,
    processorVersionId,
    adcPath,
    gcloudPath,
    authMode,
    resourceName,
    missing,
  };
}
