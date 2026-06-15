"use client";

import { useState } from "react";
import { toast } from "sonner";

import { DashboardShell } from "@/components/layout/DashboardShell";
import { ImageUploadZone } from "@/components/upload/ImageUploadZone";
import { TextFileUpload } from "@/components/upload/TextFileUpload";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { useAuth } from "@/context/AuthContext";
import { uploadDatasetApi } from "@/lib/api/dataset-client";

export default function UploadPage() {
  const { user, loading: authLoading } = useAuth();

  const [imageFile, setImageFile] = useState<File>();
  const [imagePreview, setImagePreview] = useState<string>();
  const [kaithiText, setKaithiText] = useState<string>();
  const [textFileName, setTextFileName] = useState<string>();
  const [textFile, setTextFile] = useState<File>();
  const [uploadError, setUploadError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [lastUploadId, setLastUploadId] = useState<string>();

  const handleImageSelect = (file: File | undefined) => {
    setImageFile(file);
    setTextFile(undefined);
    setKaithiText(undefined);
    setTextFileName(undefined);
    if (file) {
      setImagePreview(URL.createObjectURL(file));
    } else {
      setImagePreview(undefined);
    }
  };

  const handleTextChange = (content: string | undefined, name: string | undefined) => {
    setKaithiText(content);
    setTextFileName(name);
    setImageFile(undefined);
    setImagePreview(undefined);
    if (content && name) {
      setTextFile(new File([content], name, { type: "text/plain" }));
    } else {
      setTextFile(undefined);
    }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setUploadError("");

    const file = imageFile ?? textFile;
    if (!file) {
      setUploadError("Upload a Kaithi image or text file.");
      return;
    }

    if (!user) {
      toast.error("You must be logged in to upload.");
      return;
    }

    setSubmitting(true);

    try {
      const result = await uploadDatasetApi(file);
      setLastUploadId(result.datasetId ?? undefined);
      toast.success(result.message ?? "Dataset uploaded. Validation started.");

      setImageFile(undefined);
      setImagePreview(undefined);
      setTextFile(undefined);
      setKaithiText(undefined);
      setTextFileName(undefined);
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Failed to upload dataset.";
      setUploadError(message);
      toast.error(message);
    } finally {
      setSubmitting(false);
    }
  };

  if (authLoading) {
    return <LoadingSpinner fullScreen label="Loading..." />;
  }

  return (
    <DashboardShell
      title="Upload Dataset"
      description="Files are stored in object storage, validated automatically, and promoted to training-ready without admin approval."
    >
      <form onSubmit={handleSubmit} className="mx-auto max-w-2xl space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>Kaithi Source File</CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            <ImageUploadZone
              previewUrl={imagePreview}
              onFileSelect={handleImageSelect}
              onError={(message) => {
                setUploadError(message);
                toast.error(message);
              }}
              maxSizeBytes={20 * 1024 * 1024}
              sizeHint="JPEG, PNG, WebP, TIFF, BMP — max 20 MB"
              showStorageHint={false}
            />
            <TextFileUpload
              value={kaithiText}
              fileName={textFileName}
              onChange={handleTextChange}
              onError={(message) => toast.error(message)}
            />
          </CardContent>
        </Card>

        {uploadError ? <Alert message={uploadError} /> : null}

        {lastUploadId ? (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">
            Upload queued for validation. Dataset ID: <strong>{lastUploadId}</strong>
          </div>
        ) : null}

        <Button type="submit" className="w-full btn-glow" loading={submitting}>
          Upload & Validate
        </Button>
      </form>
    </DashboardShell>
  );
}
