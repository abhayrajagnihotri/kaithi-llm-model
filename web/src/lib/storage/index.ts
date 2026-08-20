import { LocalFileStorageProvider } from "./local-file-storage-provider";
import { S3StorageProvider } from "./s3-storage-provider";
import type { StorageProvider } from "./storage-provider.types";

let storageProvider: StorageProvider | null = null;

export function getStorageProvider(): StorageProvider {
  if (!storageProvider) {
    const provider = process.env.STORAGE_PROVIDER ?? "local";

    storageProvider =
      provider === "s3"
        ? new S3StorageProvider()
        : new LocalFileStorageProvider();
  }

  return storageProvider;
}

export function resetStorageProvider(): void {
  storageProvider = null;
}
