import { Inbox } from "lucide-react";

interface EmptyStateProps {
  title?: string;
  description?: string;
}

export function EmptyState({
  title = "No uploads found",
  description = "Try adjusting your search or filters, or upload a new dataset.",
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-300 py-16 dark:border-slate-700">
      <Inbox className="mb-4 h-12 w-12 text-slate-300 dark:text-slate-600" />
      <h3 className="text-lg font-medium text-slate-900 dark:text-white">{title}</h3>
      <p className="mt-1 max-w-sm text-center text-sm text-slate-500 dark:text-slate-400">
        {description}
      </p>
    </div>
  );
}
