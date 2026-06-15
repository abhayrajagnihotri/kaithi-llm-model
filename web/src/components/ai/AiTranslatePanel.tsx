"use client";

import { Languages, ScanText, Sparkles } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ImageUploadZone } from "@/components/upload/ImageUploadZone";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { translateImageApi } from "@/lib/api/ai-client";
import type { TranslateImageResult } from "@/types/ai";

export function AiTranslatePanel() {
  const [imageFile, setImageFile] = useState<File>();
  const [imagePreview, setImagePreview] = useState<string>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<TranslateImageResult>();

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

  const handleTranslate = async () => {
    setError("");

    if (!imageFile) {
      setError("Please upload a Kaithi manuscript image first.");
      return;
    }

    setLoading(true);

    try {
      const translation = await translateImageApi(imageFile);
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
              Upload a manuscript image. The AI pipeline will extract Kaithi text with
              TrOCR and translate it to Hindi with Llama.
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
            {error ? <Alert message={error} /> : null}
            <Button
              type="button"
              className="w-full btn-glow sm:w-auto"
              loading={loading}
              disabled={!imageFile}
              onClick={handleTranslate}
            >
              <Sparkles className="h-4 w-4" />
              Run AI Translation
            </Button>
          </CardContent>
        </Card>
      </div>

      <div className="space-y-6 lg:sticky lg:top-8 lg:self-start">
        {loading ? (
          <Card>
            <CardContent className="flex min-h-[320px] items-center justify-center py-12">
              <LoadingSpinner label="Running OCR and translation…" />
            </CardContent>
          </Card>
        ) : result ? (
          <>
            <Card className="card-hover">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <ScanText className="h-4 w-4 text-indigo-500" />
                  Original OCR Text
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="whitespace-pre-wrap rounded-xl bg-slate-50 p-4 font-serif text-lg leading-relaxed text-slate-900 dark:bg-slate-800/60 dark:text-slate-100">
                  {result.ocrText}
                </p>
              </CardContent>
            </Card>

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
                Upload an image and run AI translation to see OCR output and Hindi
                results here.
              </p>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
