"use client";

import { useState } from "react";
import { toast } from "sonner";

import { DashboardShell } from "@/components/layout/DashboardShell";
import { CombinedFileUpload } from "@/components/upload/CombinedFileUpload";
import { ImageUploadZone } from "@/components/upload/ImageUploadZone";
import { TextFileUpload } from "@/components/upload/TextFileUpload";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/context/AuthContext";
import {
  type DatasetUploadMode,
  uploadDatasetApi,
} from "@/lib/api/dataset-client";
import { cn } from "@/lib/utils";

type FieldErrors = {
  kaithi?: string;
  hindi?: string;
  combinedFile?: string;
};

const UPLOAD_MODES: {
  value: DatasetUploadMode;
  title: string;
  description: string;
}[] = [
  {
    value: "separate",
    title: "Separate Kaithi and Hindi Upload",
    description:
      "Provide Kaithi script or text alongside Hindi text or a Hindi file.",
  },
  {
    value: "combined",
    title: "Upload Combined Kaithi + Hindi File",
    description:
      "Upload a single file that already contains both Kaithi and Hindi data.",
  },
];

export default function UploadPage() {
  const { user, loading: authLoading } = useAuth();

  const [uploadMode, setUploadMode] = useState<DatasetUploadMode>("separate");

  const [scriptFile, setScriptFile] = useState<File>();
  const [imagePreview, setImagePreview] = useState<string>();
  const [scriptTextPreview, setScriptTextPreview] = useState<string>();
  const [scriptTextFileName, setScriptTextFileName] = useState<string>();

  const [kaithiText, setKaithiText] = useState("");
  const [kaithiTextPreview, setKaithiTextPreview] = useState<string>();
  const [kaithiTextFileName, setKaithiTextFileName] = useState<string>();

  const [hindiText, setHindiText] = useState("");
  const [hindiFile, setHindiFile] = useState<File>();
  const [hindiFilePreview, setHindiFilePreview] = useState<string>();
  const [hindiFileName, setHindiFileName] = useState<string>();

  const [combinedFile, setCombinedFile] = useState<File>();
  const [combinedPreview, setCombinedPreview] = useState<string>();

  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
  const [uploadError, setUploadError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [lastUploadId, setLastUploadId] = useState<string>();

  const resetSeparateFields = () => {
    setScriptFile(undefined);
    setImagePreview(undefined);
    setScriptTextPreview(undefined);
    setScriptTextFileName(undefined);
    setKaithiText("");
    setKaithiTextPreview(undefined);
    setKaithiTextFileName(undefined);
    setHindiText("");
    setHindiFile(undefined);
    setHindiFilePreview(undefined);
    setHindiFileName(undefined);
  };

  const resetCombinedFields = () => {
    setCombinedFile(undefined);
    setCombinedPreview(undefined);
  };

  const handleModeChange = (mode: DatasetUploadMode) => {
    setUploadMode(mode);
    setFieldErrors({});
    setUploadError("");
    if (mode === "separate") {
      resetCombinedFields();
    } else {
      resetSeparateFields();
    }
  };

  const handleImageSelect = (file: File | undefined) => {
    setScriptFile(file);
    setScriptTextPreview(undefined);
    setScriptTextFileName(undefined);
    setFieldErrors((prev) => ({ ...prev, kaithi: undefined }));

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
    setFieldErrors((prev) => ({ ...prev, kaithi: undefined }));

    if (content && name) {
      setScriptFile(new File([content], name, { type: "text/plain" }));
    } else {
      setScriptFile(undefined);
    }
  };

  const handleKaithiTextFileChange = (
    content: string | undefined,
    name: string | undefined,
  ) => {
    setKaithiTextPreview(content);
    setKaithiTextFileName(name);
    setFieldErrors((prev) => ({ ...prev, kaithi: undefined }));

    if (content) {
      setKaithiText(content);
    } else {
      setKaithiText("");
    }
  };

  const handleHindiFileChange = (
    content: string | undefined,
    name: string | undefined,
  ) => {
    setHindiFilePreview(content);
    setHindiFileName(name);
    setFieldErrors((prev) => ({ ...prev, hindi: undefined }));

    if (content && name) {
      setHindiFile(new File([content], name, { type: "text/plain" }));
    } else {
      setHindiFile(undefined);
    }
  };

  const handleCombinedFileChange = (file: File | undefined, preview?: string) => {
    setCombinedFile(file);
    setCombinedPreview(preview);
    setFieldErrors((prev) => ({ ...prev, combinedFile: undefined }));
  };

  const validateSeparate = (): FieldErrors => {
    const errors: FieldErrors = {};
    const hasKaithi =
      Boolean(scriptFile) ||
      Boolean(kaithiText.trim()) ||
      Boolean(kaithiTextPreview);
    const hasHindi =
      Boolean(hindiText.trim()) || Boolean(hindiFile) || Boolean(hindiFilePreview);

    if (!hasKaithi) {
      errors.kaithi = "Provide Kaithi script or Kaithi text.";
    }
    if (!hasHindi) {
      errors.hindi = "Provide Hindi text or a Hindi file.";
    }
    return errors;
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setUploadError("");

    const errors: FieldErrors =
      uploadMode === "combined"
        ? combinedFile
          ? {}
          : { combinedFile: "Upload a combined Kaithi + Hindi file." }
        : validateSeparate();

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
      const result = await uploadDatasetApi(
        uploadMode === "combined"
          ? {
              uploadMode: "combined",
              file: combinedFile,
            }
          : {
              uploadMode: "separate",
              file: scriptFile,
              hindiFile: hindiFile,
              kaithiText: kaithiText.trim() || undefined,
              hindiText: hindiText.trim() || undefined,
            },
      );

      setLastUploadId(result.datasetId ?? undefined);
      toast.success(result.message ?? "Dataset uploaded. Validation started.");

      if (uploadMode === "combined") {
        resetCombinedFields();
      } else {
        resetSeparateFields();
      }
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
      description="Collect Kaithi–Hindi training data using separate inputs or a single combined file."
    >
      <form onSubmit={handleSubmit} className="mx-auto max-w-2xl space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>Upload Type</CardTitle>
            <CardDescription>
              Choose how you want to provide Kaithi and Hindi data.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {UPLOAD_MODES.map((mode) => (
              <label
                key={mode.value}
                className={cn(
                  "flex cursor-pointer gap-3 rounded-xl border p-4 transition",
                  uploadMode === mode.value
                    ? "border-indigo-500 bg-indigo-50/60 dark:border-indigo-400 dark:bg-indigo-950/30"
                    : "border-slate-200 hover:border-slate-300 dark:border-slate-700 dark:hover:border-slate-600",
                )}
              >
                <input
                  type="radio"
                  name="upload-mode"
                  value={mode.value}
                  checked={uploadMode === mode.value}
                  onChange={() => handleModeChange(mode.value)}
                  className="mt-1 h-4 w-4 accent-indigo-600"
                />
                <span>
                  <span className="block text-sm font-medium text-slate-900 dark:text-slate-100">
                    {mode.title}
                  </span>
                  <span className="mt-1 block text-xs text-slate-500 dark:text-slate-400">
                    {mode.description}
                  </span>
                </span>
              </label>
            ))}
          </CardContent>
        </Card>

        {uploadMode === "separate" ? (
          <>
            <Card>
              <CardHeader>
                <CardTitle>Kaithi Script</CardTitle>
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
                  label="Or upload a Kaithi script text file"
                  description="TXT or JSON file as an alternative to an image upload."
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Kaithi Text</CardTitle>
                <CardDescription>
                  Paste or upload Kaithi text if you have a transcript separate from the script file.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="kaithi-text">Kaithi text input</Label>
                  <Textarea
                    id="kaithi-text"
                    value={kaithiText}
                    onChange={(event) => {
                      setKaithiText(event.target.value);
                      setFieldErrors((prev) => ({ ...prev, kaithi: undefined }));
                    }}
                    placeholder="Paste Kaithi text here…"
                    className="min-h-[140px] font-mono text-sm"
                  />
                </div>
                <TextFileUpload
                  value={kaithiTextPreview}
                  fileName={kaithiTextFileName}
                  onChange={handleKaithiTextFileChange}
                  onError={(message) => toast.error(message)}
                  label="Or upload a Kaithi text file"
                  description="TXT or JSON file containing Kaithi text."
                />
                {fieldErrors.kaithi ? (
                  <p className="text-sm text-red-600 dark:text-red-400">
                    {fieldErrors.kaithi}
                  </p>
                ) : (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    At least one Kaithi source is required: script upload or Kaithi text.
                  </p>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Hindi Data</CardTitle>
                <CardDescription>
                  Provide the Hindi translation using text input or a file upload.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="hindi-text">Hindi text input</Label>
                  <Textarea
                    id="hindi-text"
                    value={hindiText}
                    onChange={(event) => {
                      setHindiText(event.target.value);
                      setFieldErrors((prev) => ({ ...prev, hindi: undefined }));
                    }}
                    placeholder="Enter the Hindi translation…"
                    className="min-h-[140px] text-sm"
                  />
                </div>
                <TextFileUpload
                  value={hindiFilePreview}
                  fileName={hindiFileName}
                  onChange={handleHindiFileChange}
                  onError={(message) => toast.error(message)}
                  label="Or upload a Hindi file"
                  description="TXT or JSON file containing the Hindi translation."
                />
                {fieldErrors.hindi ? (
                  <p className="text-sm text-red-600 dark:text-red-400">
                    {fieldErrors.hindi}
                  </p>
                ) : (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    At least one Hindi source is required: text input or file upload.
                  </p>
                )}
              </CardContent>
            </Card>
          </>
        ) : (
          <Card>
            <CardHeader>
              <CardTitle>Upload Combined Kaithi + Hindi File</CardTitle>
              <CardDescription>
                Upload a single JSON, JSONL, TXT, or PDF file that contains both Kaithi and Hindi data.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <CombinedFileUpload
                file={combinedFile}
                preview={combinedPreview}
                onChange={handleCombinedFileChange}
                onError={(message) => toast.error(message)}
                label="Combined Kaithi + Hindi file"
                description="JSON/JSONL: structured pairs. TXT: line or labeled pairs. PDF: text layer + OCR for scanned books."
              />
              {fieldErrors.combinedFile ? (
                <p className="text-sm text-red-600 dark:text-red-400">
                  {fieldErrors.combinedFile}
                </p>
              ) : null}
            </CardContent>
          </Card>
        )}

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
