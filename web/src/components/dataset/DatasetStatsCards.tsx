import { Database, CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { DatasetStats } from "@/types/dataset";
import { cn } from "@/lib/utils";

interface DatasetStatsCardsProps {
  stats: DatasetStats;
}

const cards = [
  {
    key: "total" as const,
    label: "Total Uploads",
    icon: Database,
    color: "text-indigo-600 dark:text-indigo-400",
    bg: "bg-gradient-to-br from-indigo-50 to-indigo-100/50 dark:from-indigo-950/40 dark:to-indigo-900/20",
    ring: "ring-indigo-500/10",
  },
  {
    key: "processing" as const,
    label: "Processing",
    icon: Loader2,
    color: "text-amber-600 dark:text-amber-400",
    bg: "bg-gradient-to-br from-amber-50 to-amber-100/50 dark:from-amber-950/40 dark:to-amber-900/20",
    ring: "ring-amber-500/10",
  },
  {
    key: "ready" as const,
    label: "Training Ready",
    icon: CheckCircle2,
    color: "text-emerald-600 dark:text-emerald-400",
    bg: "bg-gradient-to-br from-emerald-50 to-emerald-100/50 dark:from-emerald-950/40 dark:to-emerald-900/20",
    ring: "ring-emerald-500/10",
  },
  {
    key: "failed" as const,
    label: "Failed",
    icon: XCircle,
    color: "text-red-600 dark:text-red-400",
    bg: "bg-gradient-to-br from-red-50 to-red-100/50 dark:from-red-950/40 dark:to-red-900/20",
    ring: "ring-red-500/10",
  },
];

export function DatasetStatsCards({ stats }: DatasetStatsCardsProps) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map(({ key, label, icon: Icon, color, bg, ring }, index) => (
        <Card
          key={key}
          className={cn("animate-fade-in-up overflow-hidden", `stagger-${index + 1}`)}
        >
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium text-slate-500 dark:text-slate-400">
              {label}
            </CardTitle>
            <div className={cn("rounded-xl p-2.5 ring-1", bg, ring)}>
              <Icon className={cn("h-4 w-4", color, key === "processing" && "animate-spin")} />
            </div>
          </CardHeader>
          <CardContent>
            <p className={cn("text-3xl font-bold tabular-nums", color)}>{stats[key]}</p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
