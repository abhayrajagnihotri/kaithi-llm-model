"use client";

import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

interface HindiTranslationInputProps {
  value: string;
  onChange: (value: string) => void;
  error?: string;
  maxLength?: number;
}

export function HindiTranslationInput({
  value,
  onChange,
  error,
  maxLength = 2000,
}: HindiTranslationInputProps) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <Label htmlFor="hindi-translation">
          Hindi Translation <span className="text-red-500">*</span>
        </Label>
        <span
          className={cn(
            "text-xs",
            value.length > maxLength
              ? "text-red-500"
              : "text-slate-500 dark:text-slate-400",
          )}
        >
          {value.length} / {maxLength}
        </span>
      </div>
      <Textarea
        id="hindi-translation"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Enter the Hindi translation of the Kaithi text..."
        rows={6}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? "hindi-translation-error" : undefined}
        className={error ? "border-red-400 dark:border-red-500" : undefined}
      />
      {error ? (
        <p id="hindi-translation-error" className="text-sm text-red-600 dark:text-red-400">
          {error}
        </p>
      ) : null}
    </div>
  );
}
