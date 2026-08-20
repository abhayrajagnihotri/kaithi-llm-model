"use client";

import { useCallback } from "react";
import { FileText, X } from "lucide-react";

import { Label } from "@/components/ui/label";
import { ALLOWED_COMBINED_EXTENSIONS } from "@/lib/dataset-constants";

interface CombinedFileUploadProps {
  file?: File;
  preview?: string;
  onChange: (file: File | undefined, preview?: string) => void;
  onError: (message: string) => void;
  label?: string;
  description?: string;
}

export function CombinedFileUpload({
  file,
  preview,
  onChange,
  onError,
  label = "Combined Kaithi + Hindi file",
  description,
}: CombinedFileUploadProps) {
  const handleFileChange = useCallback(
    (event: React.ChangeEvent<HTMLInputElement>) => {
      const selected = event.target.files?.[0];
      event.target.value = "";
      if (!selected) {
        return;
      }

      const ext = `.${selected.name.split(".").pop()?.toLowerCase() ?? ""}`;
      if (!ALLOWED_COMBINED_EXTENSIONS.includes(ext)) {
        onError("Unsupported format. Use JSON, JSONL, TXT, or PDF.");
        return;
      }

      if (ext === ".pdf") {
        onChange(selected);
        return;
      }

      const reader = new FileReader();
      reader.onload = () => {
        let content = reader.result as string;

        if (ext === ".json") {
          try {
            const parsed = JSON.parse(content);
            content =
              typeof parsed === "string"
                ? parsed
                : JSON.stringify(parsed, null, 2);
          } catch {
            onError("Invalid JSON file.");
            return;
          }
        }

        onChange(selected, content);
      };
      reader.onerror = () => onError("Failed to read file.");
      reader.readAsText(selected);
    },
    [onChange, onError],
  );

  const isPdf = file?.name.toLowerCase().endsWith(".pdf");

  return (
    <div className="space-y-2">
      <Label>{label}</Label>
      {description ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">{description}</p>
      ) : null}

      {file ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-700">
          <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2 dark:border-slate-700">
            <span className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
              <FileText className="h-4 w-4" />
              {file.name}
            </span>
            <button
              type="button"
              onClick={() => onChange(undefined)}
              className="rounded p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Remove file"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          {isPdf ? (
            <p className="p-3 text-xs text-slate-500 dark:text-slate-400">
              PDF selected. Kaithi and Hindi text will be extracted during processing.
            </p>
          ) : preview ? (
            <pre className="max-h-32 overflow-auto p-3 text-xs text-slate-700 dark:text-slate-300">
              {preview}
            </pre>
          ) : null}
        </div>
      ) : (
        <label className="flex cursor-pointer items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-sm text-slate-600 transition hover:border-indigo-400 hover:bg-indigo-50/50 dark:border-slate-600 dark:bg-slate-800/50 dark:text-slate-400 dark:hover:border-indigo-500">
          <FileText className="mr-2 h-4 w-4" />
          Upload JSON, JSONL, TXT, or PDF file
          <input
            type="file"
            accept=".txt,.json,.jsonl,.pdf,application/pdf"
            className="sr-only"
            onChange={handleFileChange}
          />
        </label>
      )}
    </div>
  );
}
