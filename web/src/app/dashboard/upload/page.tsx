"use client";

import { useState } from "react";
import { toast } from "sonner";

import { DashboardShell } from "@/components/layout/DashboardShell";
import { ImageUploadZone } from "@/components/upload/ImageUploadZone";
import { TextFileUpload } from "@/components/upload/TextFileUpload";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/context/AuthContext";
import { uploadDatasetApi } from "@/lib/api/dataset-client";

export default function UploadPage() {
  const { user, loading: authLoading } = useAuth();

  const [scriptFile, setScriptFile] = useState<File>();
  const [imagePreview, setImagePreview] = useState<string>();
  const [scriptTextPreview, setScriptTextPreview] = useState<string>();
  const [scriptTextFileName, setScriptTextFileName] = useState<string>();
  const [optionalKaithiText, setOptionalKaithiText] = useState("");
  const [hindiText, setHindiText] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{
    scriptFile?: string;
    hindiText?: string;
  }>({});
  const [uploadError, setUploadError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [lastUploadId, setLastUploadId] = useState<string>();

  const handleImageSelect = (file: File | undefined) => {
    setScriptFile(file);
    setScriptTextPreview(undefined);
    setScriptTextFileName(undefined);
    setFieldErrors((prev) => ({ ...prev, scriptFile: undefined }));

    if (file) {
      setImagePreview(URL.createObjectURL(file));
    } else {
      setImagePreview(undefined);
    }
  };

  const handleScriptTextFileChange = (
    content: string | undefined,
    name: string | undefined,
  ) => {
    setScriptTextPreview(content);
    setScriptTextFileName(name);
    setImagePreview(undefined);
    setFieldErrors((prev) => ({ ...prev, scriptFile: undefined }));

    if (content && name) {
      setScriptFile(new File([content], name, { type: "text/plain" }));
    } else {
      setScriptFile(undefined);
    }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setUploadError("");

    const errors: { scriptFile?: string; hindiText?: string } = {};

    if (!scriptFile) {
      errors.scriptFile = "Upload a Kaithi script image or text file.";
    }

    if (!hindiText.trim()) {
      errors.hindiText = "Hindi translation is required.";
    }

    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors);
      return;
    }

    if (!user) {
      toast.error("You must be logged in to upload.");
      return;
    }

    setFieldErrors({});
    setSubmitting(true);

    try {
      const result = await uploadDatasetApi({
        file: scriptFile!,
        hindiText: hindiText.trim(),
        kaithiText: optionalKaithiText.trim() || undefined,
      });

      setLastUploadId(result.datasetId ?? undefined);
      toast.success(result.message ?? "Dataset uploaded. Validation started.");

      setScriptFile(undefined);
      setImagePreview(undefined);
      setScriptTextPreview(undefined);
      setScriptTextFileName(undefined);
      setOptionalKaithiText("");
      setHindiText("");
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
      description="Provide a Kaithi script file, optional transcript text, and the required Hindi reference translation."
    >
      <form onSubmit={handleSubmit} className="mx-auto max-w-2xl space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>
              Kaithi Script Upload <span className="text-red-500">*</span>
            </CardTitle>
            <CardDescription>
              Upload a Kaithi manuscript image or a text file containing the script.
            </CardDescription>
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
              value={scriptTextPreview}
              fileName={scriptTextFileName}
              onChange={handleScriptTextFileChange}
              onError={(message) => toast.error(message)}
              label="Or upload a text script file"
              description="TXT or JSON file as an alternative to an image upload."
            />
            {fieldErrors.scriptFile ? (
              <p className="text-sm text-red-600 dark:text-red-400">
                {fieldErrors.scriptFile}
              </p>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Kaithi Text</CardTitle>
            <CardDescription>
              Optionally paste the Kaithi transcript if you have it separately from the file.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            <Label htmlFor="optional-kaithi-text">Kaithi transcript (optional)</Label>
            <Textarea
              id="optional-kaithi-text"
              value={optionalKaithiText}
              onChange={(event) => setOptionalKaithiText(event.target.value)}
              placeholder="Paste Kaithi text here (optional)…"
              className="min-h-[140px] font-mono text-sm"
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              Hindi Text <span className="text-red-500">*</span>
            </CardTitle>
            <CardDescription>
              Provide the Hindi translation or reference output for this Kaithi sample.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            <Label htmlFor="hindi-text">Hindi translation (required)</Label>
            <Textarea
              id="hindi-text"
              value={hindiText}
              onChange={(event) => {
                setHindiText(event.target.value);
                setFieldErrors((prev) => ({ ...prev, hindiText: undefined }));
              }}
              placeholder="Enter the Hindi translation…"
              className="min-h-[140px] text-sm"
              required
            />
            {fieldErrors.hindiText ? (
              <p className="text-sm text-red-600 dark:text-red-400">
                {fieldErrors.hindiText}
              </p>
            ) : null}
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
