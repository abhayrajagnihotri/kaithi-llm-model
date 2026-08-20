import type { StorageProvider, UploadInput } from "./storage-provider.types";

/**
 * Placeholder for future AWS S3 integration.
 * Swap STORAGE_PROVIDER=s3 when ready — business logic stays unchanged.
 */
export class S3StorageProvider implements StorageProvider {
  async upload(_input: UploadInput): Promise<string> {
    throw new Error(
      "S3StorageProvider is not implemented yet. Set STORAGE_PROVIDER=local for development.",
    );
  }

  async delete(_relativePath: string): Promise<void> {
    throw new Error(
      "S3StorageProvider is not implemented yet. Set STORAGE_PROVIDER=local for development.",
    );
  }
}
