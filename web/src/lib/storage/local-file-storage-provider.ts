import { mkdir, unlink, writeFile } from "fs/promises";
import path from "path";
import { randomUUID } from "crypto";

import type { StorageProvider, UploadInput } from "./storage-provider.types";

const MIME_TO_EXT: Record<string, string> = {
  "image/jpeg": ".jpg",
  "image/jpg": ".jpg",
  "image/png": ".png",
  "image/webp": ".webp",
};

export class LocalFileStorageProvider implements StorageProvider {
  private readonly uploadDir = path.join(
    process.cwd(),
    "public",
    "uploads",
    "kaithi",
  );

  async upload(input: UploadInput): Promise<string> {
    const ext =
      path.extname(input.originalName).toLowerCase() ||
      MIME_TO_EXT[input.mimeType] ||
      ".bin";

    const filename = `${randomUUID()}${ext}`;
    await mkdir(this.uploadDir, { recursive: true });
    await writeFile(path.join(this.uploadDir, filename), input.buffer);

    return `/uploads/kaithi/${filename}`;
  }

  async delete(relativePath: string): Promise<void> {
    const normalized = relativePath.replace(/^\/+/, "");
    const fullPath = path.join(process.cwd(), "public", normalized);

    try {
      await unlink(fullPath);
    } catch {
      // File may already be removed.
    }
  }
}
