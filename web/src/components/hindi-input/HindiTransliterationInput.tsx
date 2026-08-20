"use client";

import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";

import { Button } from "@/components/ui/Button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { romanToDevanagari } from "@/lib/transliteration";
import { cn } from "@/lib/utils";

type TransliterationMode = "english" | "hindi";

interface HindiTransliterationInputProps {
  onApplyToTranslation?: (text: string) => void;
}

export function HindiTransliterationInput({
  onApplyToTranslation,
}: HindiTransliterationInputProps) {
  const [mode, setMode] = useState<TransliterationMode>("english");
  const [romanText, setRomanText] = useState("");
  const [hindiText, setHindiText] = useState("");

  useEffect(() => {
    if (mode === "hindi") {
      setHindiText(romanToDevanagari(romanText));
    }
  }, [mode, romanText]);

  const handleModeChange = (nextMode: TransliterationMode) => {
    if (nextMode === "hindi") {
      setHindiText(romanToDevanagari(romanText));
    }
    setMode(nextMode);
  };

  const displayValue = mode === "english" ? romanText : hindiText;

  const handleInputChange = (value: string) => {
    if (mode === "english") {
      setRomanText(value);
    } else {
      setHindiText(value);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <Label>Hindi Transliteration</Label>
        <div className="flex rounded-lg border border-slate-200 p-0.5 dark:border-slate-700">
          {(["english", "hindi"] as const).map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => handleModeChange(option)}
              className={cn(
                "rounded-md px-3 py-1 text-xs font-medium capitalize transition",
                mode === option
                  ? "bg-indigo-600 text-white"
                  : "text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200",
              )}
            >
              {option}
            </button>
          ))}
        </div>
      </div>

      <Textarea
        value={displayValue}
        onChange={(e) => handleInputChange(e.target.value)}
        placeholder={
          mode === "english"
            ? 'e.g. "mera naam ram hai"'
            : "मेरा नाम राम है"
        }
        rows={3}
        aria-label="Hindi transliteration input"
      />

      {mode === "english" && romanText ? (
        <div className="flex items-center gap-2 rounded-lg bg-slate-50 px-3 py-2 text-sm dark:bg-slate-800/50">
          <span className="text-slate-500 dark:text-slate-400">{romanText}</span>
          <ArrowRight className="h-4 w-4 shrink-0 text-slate-400" />
          <span className="font-medium text-indigo-700 dark:text-indigo-300">
            {romanToDevanagari(romanText)}
          </span>
        </div>
      ) : null}

      {onApplyToTranslation && (mode === "hindi" ? hindiText : romanToDevanagari(romanText)) ? (
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() =>
            onApplyToTranslation(
              mode === "hindi" ? hindiText : romanToDevanagari(romanText),
            )
          }
        >
          Apply to Hindi translation
        </Button>
      ) : null}
    </div>
  );
}
