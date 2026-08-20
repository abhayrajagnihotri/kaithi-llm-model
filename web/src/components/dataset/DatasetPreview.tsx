"use client";

import { ImageIcon, FileText } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

interface DatasetPreviewProps {
  kaithiImage?: string;
  kaithiText?: string;
  hindiTranslation: string;
}

export function DatasetPreview({
  kaithiImage,
  kaithiText,
  hindiTranslation,
}: DatasetPreviewProps) {
  const hasContent = kaithiImage || kaithiText || hindiTranslation;

  if (!hasContent) {
    return (
      <Card className="border-dashed">
        <CardContent className="flex min-h-[200px] items-center justify-center p-6">
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Fill in the form to see a live preview
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Dataset Preview</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {kaithiImage ? (
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <ImageIcon className="h-4 w-4" />
              Kaithi Image
            </div>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={kaithiImage}
              alt="Kaithi preview"
              className="max-h-48 w-full rounded-lg border border-slate-200 object-contain dark:border-slate-700"
            />
          </div>
        ) : null}

        {kaithiText ? (
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <FileText className="h-4 w-4" />
              Kaithi Text
            </div>
            <pre className="max-h-32 overflow-auto rounded-lg bg-slate-50 p-3 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
              {kaithiText}
            </pre>
          </div>
        ) : null}

        {hindiTranslation ? (
          <div>
            <p className="mb-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              Hindi Translation
            </p>
            <p className="rounded-lg bg-indigo-50 p-3 text-sm text-indigo-900 dark:bg-indigo-950/40 dark:text-indigo-200">
              {hindiTranslation}
            </p>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
