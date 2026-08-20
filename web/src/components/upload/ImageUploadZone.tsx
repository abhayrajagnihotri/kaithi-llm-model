"use client";

import { useCallback, useEffect, useState } from "react";
import { Upload, X, ImageIcon } from "lucide-react";

import { Label } from "@/components/ui/label";
import {
  ALLOWED_IMAGE_EXTENSIONS,
  ALLOWED_IMAGE_TYPES,
  MAX_IMAGE_SIZE_BYTES,
} from "@/lib/dataset-constants";
import { cn } from "@/lib/utils";

interface ImageUploadZoneProps {
  previewUrl?: string;
  onFileSelect: (file: File | undefined) => void;
  onError: (message: string) => void;
  maxSizeBytes?: number;
  sizeHint?: string;
  showStorageHint?: boolean;
}

export function ImageUploadZone({
  previewUrl,
  onFileSelect,
  onError,
  maxSizeBytes = MAX_IMAGE_SIZE_BYTES,
  sizeHint,
  showStorageHint = true,
}: ImageUploadZoneProps) {
  const [isDragging, setIsDragging] = useState(false);
  const [localPreview, setLocalPreview] = useState<string>();

  useEffect(() => {
    return () => {
      if (localPreview) {
        URL.revokeObjectURL(localPreview);
      }
    };
  }, [localPreview]);

  const validateAndSelect = useCallback(
    (file: File) => {
      const ext = `.${file.name.split(".").pop()?.toLowerCase() ?? ""}`;

      if (
        !ALLOWED_IMAGE_TYPES.includes(file.type as (typeof ALLOWED_IMAGE_TYPES)[number]) &&
        !ALLOWED_IMAGE_EXTENSIONS.includes(ext)
      ) {
        onError("Unsupported format. Use JPG, JPEG, PNG, or WEBP.");
        return;
      }

      if (file.size > maxSizeBytes) {
        onError(
          `Image must be smaller than ${Math.round(maxSizeBytes / (1024 * 1024))} MB.`,
        );
        return;
      }

      if (localPreview) {
        URL.revokeObjectURL(localPreview);
      }

      const objectUrl = URL.createObjectURL(file);
      setLocalPreview(objectUrl);
      onFileSelect(file);
    },
    [localPreview, maxSizeBytes, onError, onFileSelect],
  );

  const handleDrop = (event: React.DragEvent) => {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files[0];
    if (file) {
      validateAndSelect(file);
    }
  };

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      validateAndSelect(file);
    }
    event.target.value = "";
  };

  const handleRemove = () => {
    if (localPreview) {
      URL.revokeObjectURL(localPreview);
    }
    setLocalPreview(undefined);
    onFileSelect(undefined);
  };

  const displayPreview = previewUrl ?? localPreview;

  return (
    <div className="space-y-2">
      <Label>Kaithi Image</Label>

      {displayPreview ? (
        <div className="relative rounded-xl border border-slate-200 p-2 dark:border-slate-700">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={displayPreview}
            alt="Uploaded Kaithi"
            className="max-h-56 w-full rounded-lg object-contain"
          />
          <button
            type="button"
            onClick={handleRemove}
            className="absolute right-3 top-3 rounded-full bg-white p-1.5 shadow-md hover:bg-slate-50 dark:bg-slate-800 dark:hover:bg-slate-700"
            aria-label="Remove image"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : (
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={cn(
            "flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 transition-all duration-200",
            isDragging
              ? "scale-[1.01] border-indigo-500 bg-gradient-to-br from-indigo-50 to-violet-50 shadow-lg shadow-indigo-500/10 dark:from-indigo-950/40 dark:to-violet-950/30"
              : "border-slate-300 bg-slate-50/80 hover:border-indigo-400 hover:bg-indigo-50/50 hover:shadow-md dark:border-slate-600 dark:bg-slate-800/50 dark:hover:border-indigo-500",
          )}
        >
          <Upload className={cn("mb-3 h-8 w-8 transition", isDragging ? "text-indigo-500 animate-float" : "text-slate-400")} />
          <p className="text-sm font-medium text-slate-700 dark:text-slate-300">
            Drag & drop or click to upload
          </p>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {sizeHint ?? "JPG, JPEG, PNG, WEBP — max 5 MB"}
          </p>
          <input
            type="file"
            accept={ALLOWED_IMAGE_EXTENSIONS.join(",")}
            className="sr-only"
            onChange={handleFileChange}
          />
        </label>
      )}

      {!displayPreview && showStorageHint ? (
        <p className="flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400">
          <ImageIcon className="h-3 w-3" />
          Saved to /public/uploads/kaithi/ on submit
        </p>
      ) : null}
    </div>
  );
}
