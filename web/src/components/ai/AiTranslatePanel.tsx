"use client";

import { Languages, PenLine, ScanText, Sparkles } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ImageUploadZone } from "@/components/upload/ImageUploadZone";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Textarea } from "@/components/ui/textarea";
import { translateApi } from "@/lib/api/ai-client";
import type { TranslateImageResult, TranslationInputType } from "@/types/ai";

const MAX_KAITHI_TEXT_LENGTH = 8000;

function getSourceLabel(inputType: TranslationInputType): string {
  switch (inputType) {
    case "IMAGE":
      return "Translated from uploaded image";
    case "TEXT":
      return "Translated from entered Kaithi text";
    case "BOTH":
      return "Translated from uploaded image and entered Kaithi text";
  }
}

function getLoadingLabel(hasImage: boolean, hasText: boolean): string {
  if (hasImage && hasText) {
    return "Running OCR and translating combined text…";
  }
  if (hasImage) {
    return "Running OCR and translation…";
  }
  return "Translating Kaithi text…";
}

export function AiTranslatePanel() {
  const [imageFile, setImageFile] = useState<File>();
  const [imagePreview, setImagePreview] = useState<string>();
  const [kaithiText, setKaithiText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<TranslateImageResult>();

  const hasImage = Boolean(imageFile);
  const hasText = Boolean(kaithiText.trim());
  const canSubmit = hasImage || hasText;

  const handleImageSelect = (file: File | undefined) => {
    setImageFile(file);
    setError("");
    setResult(undefined);

    if (file) {
      setImagePreview(URL.createObjectURL(file));
    } else {
      setImagePreview(undefined);
    }
  };

  const handleKaithiTextChange = (value: string) => {
    setKaithiText(value);
    setError("");
    setResult(undefined);
  };

  const handleTranslate = async () => {
    setError("");

    if (!canSubmit) {
      setError("Please upload an image or enter Kaithi text.");
      return;
    }

    setLoading(true);

    try {
      const translation = await translateApi({
        image: imageFile,
        kaithiText: kaithiText.trim() || undefined,
      });
      setResult(translation);
      toast.success("Translation completed");
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Translation failed. Please try again.";
      setError(message);
      toast.error(message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid gap-8 lg:grid-cols-2">
      <div className="space-y-6">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ScanText className="h-5 w-5 text-indigo-500" />
              Upload Kaithi Image
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Optionally upload a manuscript image. The AI pipeline will extract Kaithi
              text with TrOCR before translation.
            </p>
            <ImageUploadZone
              previewUrl={imagePreview}
              onFileSelect={handleImageSelect}
              onError={(message) => {
                setError(message);
                toast.error(message);
              }}
              maxSizeBytes={20 * 1024 * 1024}
              sizeHint="JPEG, PNG, WebP, TIFF, BMP — max 20 MB"
              showStorageHint={false}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <PenLine className="h-5 w-5 text-violet-500" />
              Enter Kaithi Text
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Optionally type or paste Kaithi Unicode text directly for translation
              without an image.
            </p>
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <Label htmlFor="kaithi-text-input">Kaithi text</Label>
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  {kaithiText.length} / {MAX_KAITHI_TEXT_LENGTH}
                </span>
              </div>
              <Textarea
                id="kaithi-text-input"
                value={kaithiText}
                onChange={(e) => handleKaithiTextChange(e.target.value)}
                placeholder="Enter Kaithi text here..."
                rows={8}
                maxLength={MAX_KAITHI_TEXT_LENGTH}
                className="font-serif text-base leading-relaxed"
              />
            </div>
          </CardContent>
        </Card>

        <div className="space-y-4">
          {error ? <Alert message={error} /> : null}
          <Button
            type="button"
            className="w-full btn-glow sm:w-auto"
            loading={loading}
            disabled={!canSubmit}
            onClick={handleTranslate}
          >
            <Sparkles className="h-4 w-4" />
            Run AI Translation
          </Button>
        </div>
      </div>

      <div className="space-y-6 lg:sticky lg:top-8 lg:self-start">
        {loading ? (
          <Card>
            <CardContent className="flex min-h-[320px] items-center justify-center py-12">
              <LoadingSpinner label={getLoadingLabel(hasImage, hasText)} />
            </CardContent>
          </Card>
        ) : result ? (
          <>
            <p className="text-sm font-medium text-indigo-600 dark:text-indigo-400">
              {getSourceLabel(result.inputType)}
            </p>

            {result.ocrText ? (
              <Card className="card-hover">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <ScanText className="h-4 w-4 text-indigo-500" />
                    OCR Extracted Text
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="whitespace-pre-wrap rounded-xl bg-slate-50 p-4 font-serif text-lg leading-relaxed text-slate-900 dark:bg-slate-800/60 dark:text-slate-100">
                    {result.ocrText}
                  </p>
                </CardContent>
              </Card>
            ) : null}

            {result.kaithiText ? (
              <Card className="card-hover">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <PenLine className="h-4 w-4 text-violet-500" />
                    Entered Kaithi Text
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="whitespace-pre-wrap rounded-xl bg-slate-50 p-4 font-serif text-lg leading-relaxed text-slate-900 dark:bg-slate-800/60 dark:text-slate-100">
                    {result.kaithiText}
                  </p>
                </CardContent>
              </Card>
            ) : null}

            <Card className="card-hover border-indigo-200/60 dark:border-indigo-500/20">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Languages className="h-4 w-4 text-violet-500" />
                  Hindi Translation
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="whitespace-pre-wrap rounded-xl bg-gradient-to-br from-indigo-50 to-violet-50 p-4 font-serif text-xl leading-relaxed text-slate-900 dark:from-indigo-950/40 dark:to-violet-950/30 dark:text-slate-100">
                  {result.translatedText || "—"}
                </p>
              </CardContent>
            </Card>
          </>
        ) : (
          <Card>
            <CardContent className="flex min-h-[320px] flex-col items-center justify-center gap-3 py-12 text-center">
              <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-lg shadow-indigo-500/30">
                <Languages className="h-7 w-7" />
              </div>
              <p className="max-w-sm text-sm text-slate-600 dark:text-slate-400">
                Upload an image, enter Kaithi text, or use both — then run AI translation
                to see results here.
              </p>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
