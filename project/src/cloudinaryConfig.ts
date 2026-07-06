import { v2 as cloudinary } from "cloudinary";
import "./env";

export type CloudinaryStatus = {
  configured: boolean;
  mode: "CLOUDINARY_URL" | "split_vars" | "missing";
  cloudNameConfigured: boolean;
  apiKeyConfigured: boolean;
  apiSecretConfigured: boolean;
};

function getValue(...names: string[]) {
  for (const name of names) {
    const value = process.env[name]?.trim();

    if (value) {
      return value;
    }
  }

  return "";
}

export function getCloudinaryStatus(): CloudinaryStatus {
  const hasUrl = Boolean(getValue("CLOUDINARY_URL"));
  const cloudName = getValue("CLOUDINARY_CLOUD_NAME", "CLOUD_NAME");
  const apiKey = getValue("CLOUDINARY_API_KEY", "API_KEY");
  const apiSecret = getValue("CLOUDINARY_API_SECRET", "API_SECRET");

  if (hasUrl) {
    return {
      configured: true,
      mode: "CLOUDINARY_URL",
      cloudNameConfigured: true,
      apiKeyConfigured: true,
      apiSecretConfigured: true,
    };
  }

  return {
    configured: Boolean(cloudName && apiKey && apiSecret),
    mode: cloudName || apiKey || apiSecret ? "split_vars" : "missing",
    cloudNameConfigured: Boolean(cloudName),
    apiKeyConfigured: Boolean(apiKey),
    apiSecretConfigured: Boolean(apiSecret),
  };
}

export function configureCloudinary() {
  const status = getCloudinaryStatus();

  if (!status.configured) {
    throw new Error("Configure CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY e CLOUDINARY_API_SECRET em project/.env.");
  }

  if (status.mode === "CLOUDINARY_URL") {
    cloudinary.config({ secure: true });
    return;
  }

  cloudinary.config({
    cloud_name: getValue("CLOUDINARY_CLOUD_NAME", "CLOUD_NAME"),
    api_key: getValue("CLOUDINARY_API_KEY", "API_KEY"),
    api_secret: getValue("CLOUDINARY_API_SECRET", "API_SECRET"),
    secure: true,
  });
}

export { cloudinary };
