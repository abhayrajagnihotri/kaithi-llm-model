import { Inbox, Upload } from "lucide-react";

interface EmptyStateProps {
  title?: string;
  description?: string;
}

export function EmptyState({
  title = "No uploads found",
  description = "Try adjusting your search or filters, or upload a new dataset.",
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-indigo-200/60 bg-indigo-50/30 py-16 animate-fade-in-up dark:border-indigo-500/20 dark:bg-indigo-950/10">
      <div className="relative mb-5">
        <div className="absolute inset-0 animate-pulse-glow rounded-full bg-indigo-400/20 blur-xl" />
        <div className="relative flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-lg shadow-indigo-500/30">
          <Inbox className="h-7 w-7" />
        </div>
      </div>
      <h3 className="text-lg font-semibold text-slate-900 dark:text-white">{title}</h3>
      <p className="mt-2 max-w-sm text-center text-sm text-slate-500 dark:text-slate-400">
        {description}
      </p>
      <div className="mt-4 flex items-center gap-1.5 text-xs text-indigo-600 dark:text-indigo-400">
        <Upload className="h-3.5 w-3.5" />
        Upload your first dataset to get started
      </div>
    </div>
  );
}
