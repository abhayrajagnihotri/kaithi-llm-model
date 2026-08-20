import { ArrowRight, Languages, ScanText, Sparkles } from "lucide-react";

import { cn } from "@/lib/utils";

interface KaithiHeroPanelProps {
  className?: string;
  compact?: boolean;
}

const features = [
  { icon: ScanText, label: "OCR extraction from Kaithi manuscripts" },
  { icon: Languages, label: "AI-powered translation to Hindi" },
  { icon: Sparkles, label: "Community dataset contributions" },
];

export function KaithiHeroPanel({ className, compact = false }: KaithiHeroPanelProps) {
  return (
    <div
      className={cn(
        "relative flex flex-col justify-center overflow-hidden rounded-3xl border border-indigo-200/50 bg-gradient-to-br from-indigo-600 via-violet-600 to-indigo-800 p-8 text-white shadow-2xl shadow-indigo-500/20 dark:border-indigo-500/20 dark:from-indigo-950 dark:via-violet-950 dark:to-indigo-900",
        className,
      )}
    >
      <div className="absolute -right-16 -top-16 h-48 w-48 rounded-full bg-white/10 blur-2xl animate-pulse-glow" />
      <div className="absolute -bottom-12 -left-12 h-40 w-40 rounded-full bg-cyan-400/20 blur-2xl animate-float-slow" />

      <div className="relative animate-fade-in-up">
        <p className="mb-4 inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-xs font-medium uppercase tracking-wider backdrop-blur-sm">
          <Sparkles className="h-3.5 w-3.5" />
          Preserving heritage scripts
        </p>

        <div className="mb-6 flex items-center gap-4">
          <div className="rounded-2xl bg-white/10 px-5 py-4 text-center backdrop-blur-sm">
            <p className="text-xs font-medium uppercase tracking-wider text-indigo-200">Kaithi</p>
            <p className="mt-1 text-3xl font-serif leading-tight sm:text-4xl">𑂢𑂹𑂩𑂰𑂥𑂰</p>
          </div>

          <div className="flex flex-col items-center gap-1">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-white/20 backdrop-blur-sm animate-pulse-glow">
              <ArrowRight className="h-5 w-5" />
            </div>
            <span className="text-[10px] uppercase tracking-widest text-indigo-200">AI</span>
          </div>

          <div className="rounded-2xl bg-white/10 px-5 py-4 text-center backdrop-blur-sm">
            <p className="text-xs font-medium uppercase tracking-wider text-indigo-200">Hindi</p>
            <p className="mt-1 text-3xl font-serif leading-tight sm:text-4xl">नमस्ते</p>
          </div>
        </div>

        {!compact ? (
          <>
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
              Bridge centuries of script
              <br />
              <span className="text-indigo-200">with modern AI</span>
            </h2>
            <p className="mt-3 max-w-sm text-sm leading-relaxed text-indigo-100/90">
              Upload Kaithi documents, contribute translations, and help train models that
              keep endangered scripts alive for future generations.
            </p>

            <ul className="mt-8 space-y-3">
              {features.map(({ icon: Icon, label }, index) => (
                <li
                  key={label}
                  className={cn(
                    "flex items-center gap-3 text-sm text-indigo-100/90 animate-fade-in-up",
                    `stagger-${index + 1}`,
                  )}
                >
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white/15">
                    <Icon className="h-4 w-4" />
                  </span>
                  {label}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p className="text-sm leading-relaxed text-indigo-100/90">
            Transform ancient Kaithi manuscripts into accessible Hindi with AI-assisted OCR
            and translation.
          </p>
        )}
      </div>
    </div>
  );
}
