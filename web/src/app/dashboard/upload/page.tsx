"use client";

import { useState } from "react";
import { toast } from "sonner";

import { DatasetPreview } from "@/components/dataset/DatasetPreview";
import { HindiTransliterationInput } from "@/components/hindi-input/HindiTransliterationInput";
import { HindiTranslationInput } from "@/components/hindi-input/HindiTranslationInput";
import { DashboardShell } from "@/components/layout/DashboardShell";
import { ImageUploadZone } from "@/components/upload/ImageUploadZone";
import { TextFileUpload } from "@/components/upload/TextFileUpload";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { useAuth } from "@/context/AuthContext";
import { createDatasetApi } from "@/lib/api/client";

export default function UploadPage() {
  const { user, loading: authLoading } = useAuth();

  const [imageFile, setImageFile] = useState<File>();
  const [imagePreview, setImagePreview] = useState<string>();
  const [kaithiText, setKaithiText] = useState<string>();
  const [textFileName, setTextFileName] = useState<string>();
  const [hindiTranslation, setHindiTranslation] = useState("");
  const [translationError, setTranslationError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleImageSelect = (file: File | undefined) => {
    setImageFile(file);
    if (file) {
      setImagePreview(URL.createObjectURL(file));
    } else {
      setImagePreview(undefined);
    }
  };

  const handleImageError = (message: string) => toast.error(message);
  const handleTextError = (message: string) => toast.error(message);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setTranslationError("");

    if (!hindiTranslation.trim()) {
      setTranslationError("Hindi translation is required.");
      return;
    }

    if (hindiTranslation.length > 2000) {
      setTranslationError("Translation must be 2000 characters or fewer.");
      return;
    }

    if (!imageFile && !kaithiText) {
      toast.error("Upload at least a Kaithi image or text file.");
      return;
    }

    if (!user) {
      toast.error("You must be logged in to submit.");
      return;
    }

    setSubmitting(true);

    try {
      const formData = new FormData();
      formData.append("hindiTranslation", hindiTranslation.trim());

      if (kaithiText) {
        formData.append("kaithiText", kaithiText);
      }

      if (imageFile) {
        formData.append("kaithiImage", imageFile);
      }

      await createDatasetApi(formData);
      toast.success("Dataset submitted successfully");

      setImageFile(undefined);
      setImagePreview(undefined);
      setKaithiText(undefined);
      setTextFileName(undefined);
      setHindiTranslation("");
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "Failed to submit dataset.",
      );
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
      description="Contribute Kaithi → Hindi training data for the AI model."
    >
      <form onSubmit={handleSubmit} className="grid gap-8 lg:grid-cols-2">
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Kaithi Source</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <ImageUploadZone
                previewUrl={imagePreview}
                onFileSelect={handleImageSelect}
                onError={handleImageError}
              />
              <TextFileUpload
                value={kaithiText}
                fileName={textFileName}
                onChange={(content, name) => {
                  setKaithiText(content);
                  setTextFileName(name);
                }}
                onError={handleTextError}
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Hindi Output</CardTitle>
            </CardHeader>
            <CardContent className="space-y-6">
              <HindiTransliterationInput
                onApplyToTranslation={setHindiTranslation}
              />
              <HindiTranslationInput
                value={hindiTranslation}
                onChange={setHindiTranslation}
                error={translationError}
              />
            </CardContent>
          </Card>

          <Button type="submit" className="w-full sm:w-auto" loading={submitting}>
            Submit Dataset
          </Button>
        </div>

        <div className="lg:sticky lg:top-8 lg:self-start">
          <DatasetPreview
            kaithiImage={imagePreview}
            kaithiText={kaithiText}
            hindiTranslation={hindiTranslation}
          />
        </div>
      </form>
    </DashboardShell>
  );
}
