import { Readable } from "stream";
import crypto from "crypto";
import path from "path";
import { cloudinary, configureCloudinary, getCloudinaryStatus } from "./cloudinaryConfig";
import type { PdfExtractionLogEvent } from "./pdfExtractor";

type CloudinaryUploadResult = {
  public_id: string;
  secure_url: string;
  pages?: number;
};

export type PdfPageAsset = {
  page: number;
  url: string;
  publicId: string;
};

function safeBaseName(value: string) {
  return path
    .basename(value, path.extname(value))
    .normalize("NFKD")
    .replace(/[^\w.-]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 80) || "prova";
}

function uploadBuffer(buffer: Buffer, options: Record<string, unknown>) {
  return new Promise<CloudinaryUploadResult>((resolve, reject) => {
    const stream = cloudinary.uploader.upload_stream(options, (error, result) => {
      if (error) {
        reject(error);
        return;
      }
      resolve(result as CloudinaryUploadResult);
    });
    Readable.from(buffer).pipe(stream);
  });
}

export async function publishPdfPageAssets(options: {
  pdfBuffer: Buffer;
  originalName: string;
  maxPages?: number;
  logger?: (event: PdfExtractionLogEvent) => void;
}) {
  if (!getCloudinaryStatus().configured) {
    options.logger?.({
      source: "cloudinary",
      level: "warn",
      message: "Cloudinary sem credenciais",
      detail: "imagem_url ficara vazio",
    });
    return { assets: [] as PdfPageAsset[], uploaded: 0, pages: 0, publicId: "" };
  }

  configureCloudinary();
  const folder = process.env.CLOUDINARY_FOLDER?.trim() || "provas-ai";
  const publicId = `${folder}/pdf-pages/${safeBaseName(options.originalName)}_${Date.now()}_${crypto.randomBytes(3).toString("hex")}`;

  options.logger?.({
    source: "cloudinary",
    level: "info",
    message: "Publicando PDF no Cloudinary",
    detail: safeBaseName(options.originalName),
  });

  const upload = await uploadBuffer(options.pdfBuffer, {
    resource_type: "image",
    public_id: publicId,
    overwrite: false,
    tags: ["provas-ai", "pdf-page-assets"],
  });

  const pageCount = Math.max(1, Math.min(Number(upload.pages || options.maxPages || 1), Number(options.maxPages || upload.pages || 1)));
  const assets: PdfPageAsset[] = [];
  for (let page = 1; page <= pageCount; page += 1) {
    const url = cloudinary.url(upload.public_id, {
      resource_type: "image",
      secure: true,
      format: "png",
      page,
      transformation: [
        {
          width: 1600,
          crop: "limit",
          quality: "auto",
        },
      ],
    });
    assets.push({ page, url, publicId: upload.public_id });
  }

  options.logger?.({
    source: "cloudinary",
    level: "info",
    message: "Paginas publicadas",
    detail: `${assets.length} imagens de pagina disponiveis`,
  });

  return {
    assets,
    uploaded: assets.length,
    pages: pageCount,
    publicId: upload.public_id,
  };
}
