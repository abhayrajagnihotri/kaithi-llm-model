"use client";

import { useCallback } from "react";
import { FileText, X } from "lucide-react";

import { Label } from "@/components/ui/label";
import { ALLOWED_TEXT_EXTENSIONS } from "@/lib/dataset-constants";

interface TextFileUploadProps {
  value?: string;
  fileName?: string;
  onChange: (content: string | undefined, fileName?: string) => void;
  onError: (message: string) => void;
  label?: string;
  description?: string;
}

export function TextFileUpload({
  value,
  fileName,
  onChange,
  onError,
  label = "Kaithi Text File (Optional)",
  description,
}: TextFileUploadProps) {
  const handleFileChange = useCallback(
    (event: React.ChangeEvent<HTMLInputElement>) => {
      const file = event.target.files?.[0];
      if (!file) {
        return;
      }

      const ext = `.${file.name.split(".").pop()?.toLowerCase() ?? ""}`;

      if (!ALLOWED_TEXT_EXTENSIONS.includes(ext)) {
        onError("Unsupported format. Use TXT, JSON, or JSONL.");
        event.target.value = "";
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

        onChange(content, file.name);
      };
      reader.onerror = () => onError("Failed to read text file.");
      reader.readAsText(file);
      event.target.value = "";
    },
    [onChange, onError],
  );

  return (
    <div className="space-y-2">
      <Label>{label}</Label>
      {description ? (
        <p className="text-xs text-slate-500 dark:text-slate-400">{description}</p>
      ) : null}

      {value ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-700">
          <div className="flex items-center justify-between border-b border-slate-200 px-3 py-2 dark:border-slate-700">
            <span className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
              <FileText className="h-4 w-4" />
              {fileName ?? "Uploaded file"}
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
          <pre className="max-h-32 overflow-auto p-3 text-xs text-slate-700 dark:text-slate-300">
            {value}
          </pre>
        </div>
      ) : (
        <label className="flex cursor-pointer items-center justify-center rounded-xl border border-dashed border-slate-300 bg-slate-50 px-4 py-6 text-sm text-slate-600 transition hover:border-indigo-400 hover:bg-indigo-50/50 dark:border-slate-600 dark:bg-slate-800/50 dark:text-slate-400 dark:hover:border-indigo-500">
          <FileText className="mr-2 h-4 w-4" />
          Upload TXT, JSON, or JSONL file
          <input
            type="file"
            accept=".txt,.json,.jsonl"
            className="sr-only"
            onChange={handleFileChange}
          />
        </label>
      )}
    </div>
  );
}
