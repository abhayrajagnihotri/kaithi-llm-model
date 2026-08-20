export interface UploadInput {
  buffer: Buffer;
  originalName: string;
  mimeType: string;
}

export interface StorageProvider {
  upload(input: UploadInput): Promise<string>;
  delete(relativePath: string): Promise<void>;
}

export type StorageProviderType = "local" | "s3";
