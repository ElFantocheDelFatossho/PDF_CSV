import "./env";
import { GoogleAuth } from "google-auth-library";

type VisionFeatureType = "DOCUMENT_TEXT_DETECTION" | "TEXT_DETECTION";

type VisionStatus = {
  configured: boolean;
  authMode: "service_account" | "access_token" | "api_key" | "missing";
  apiKeyConfigured: boolean;
  accessTokenConfigured: boolean;
  serviceAccountConfigured: boolean;
};

type VisionAnnotateOptions = {
  imageBuffer?: Buffer;
  imageUrl?: string;
  featureType?: VisionFeatureType;
};

type VisionError = {
  message?: string;
  code?: number;
  status?: string;
};

type VisionAnnotateResponse = {
  responses?: Array<{
    fullTextAnnotation?: {
      text?: string;
      pages?: unknown[];
    };
    textAnnotations?: Array<{
      description?: string;
    }>;
    error?: VisionError;
  }>;
  error?: VisionError;
};

function getApiKey() {
  return process.env.GOOGLE_VISION_API_KEY?.trim() || "";
}

function getAccessToken() {
  return process.env.GOOGLE_VISION_ACCESS_TOKEN?.trim() || "";
}

function getServiceAccountPath() {
  return process.env.GOOGLE_APPLICATION_CREDENTIALS?.trim() || "";
}

function normalizeAuthHeaders(headers: Headers | Record<string, string | string[]>) {
  if (headers instanceof Headers) {
    return Object.fromEntries(headers.entries());
  }

  return Object.fromEntries(Object.entries(headers).map(([key, value]) => [key, Array.isArray(value) ? value.join(",") : value]));
}

async function getVisionRequestAuth() {
  const serviceAccountPath = getServiceAccountPath();
  const accessToken = getAccessToken();
  const apiKey = getApiKey();

  if (serviceAccountPath) {
    const auth = new GoogleAuth({
      scopes: ["https://www.googleapis.com/auth/cloud-vision"],
    });
    const client = await auth.getClient();
    const headers = normalizeAuthHeaders(await client.getRequestHeaders());

    return {
      url: "https://vision.googleapis.com/v1/images:annotate",
      headers,
    };
  }

  if (accessToken) {
    return {
      url: "https://vision.googleapis.com/v1/images:annotate",
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    };
  }

  if (apiKey) {
    return {
      url: `https://vision.googleapis.com/v1/images:annotate?key=${encodeURIComponent(apiKey)}`,
      headers: {},
    };
  }

  throw new Error("Configure GOOGLE_APPLICATION_CREDENTIALS, GOOGLE_VISION_ACCESS_TOKEN ou GOOGLE_VISION_API_KEY em project/.env.");
}

function getVisionErrorMessage(error?: VisionError) {
  if (!error) {
    return "Erro desconhecido na API do Google Vision.";
  }

  return [error.status, error.message].filter(Boolean).join(": ") || "Erro desconhecido na API do Google Vision.";
}

export function getVisionStatus(): VisionStatus {
  const serviceAccountConfigured = Boolean(getServiceAccountPath());
  const accessTokenConfigured = Boolean(getAccessToken());
  const apiKeyConfigured = Boolean(getApiKey());
  const authMode = serviceAccountConfigured
    ? "service_account"
    : accessTokenConfigured
      ? "access_token"
      : apiKeyConfigured
        ? "api_key"
        : "missing";

  return {
    configured: authMode !== "missing",
    authMode,
    apiKeyConfigured,
    accessTokenConfigured,
    serviceAccountConfigured,
  };
}

export async function annotateImageWithVision(options: VisionAnnotateOptions) {
  if (!options.imageBuffer && !options.imageUrl) {
    throw new Error("Envie uma imagem ou informe uma URL de imagem.");
  }

  const auth = await getVisionRequestAuth();
  const image = options.imageBuffer
    ? { content: options.imageBuffer.toString("base64") }
    : { source: { imageUri: options.imageUrl } };
  const response = await fetch(auth.url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...auth.headers,
    },
    body: JSON.stringify({
      requests: [
        {
          image,
          features: [
            {
              type: options.featureType || "DOCUMENT_TEXT_DETECTION",
              model: "builtin/weekly",
            },
          ],
        },
      ],
    }),
  });
  const data = (await response.json()) as VisionAnnotateResponse;

  if (!response.ok) {
    throw new Error(getVisionErrorMessage(data.error));
  }

  const firstResponse = data.responses?.[0];

  if (firstResponse?.error) {
    throw new Error(getVisionErrorMessage(firstResponse.error));
  }

  const text = firstResponse?.fullTextAnnotation?.text || firstResponse?.textAnnotations?.[0]?.description || "";

  return {
    text,
    pages: firstResponse?.fullTextAnnotation?.pages?.length || 0,
    hasText: Boolean(text.trim()),
  };
}
