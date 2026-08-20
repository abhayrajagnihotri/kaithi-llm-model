"use client";

import { useEffect, useState } from "react";

import { DatasetStatsCards } from "@/components/dataset/DatasetStatsCards";
import { AdminShell } from "@/components/layout/AdminShell";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchDatasetStats } from "@/lib/api/dataset-client";
import type { DatasetStats } from "@/types/dataset";

export default function AdminUploadsPage() {
  const [stats, setStats] = useState<DatasetStats>({
    total: 0,
    uploaded: 0,
    processing: 0,
    ready: 0,
    failed: 0,
    usedForTraining: 0,
  });

  useEffect(() => {
    fetchDatasetStats().catch(() => undefined).then((data) => {
      if (data) setStats(data);
    });
  }, []);

  return (
    <AdminShell
      title="Dataset Pipeline"
      description="Automatic validation replaces manual admin approval. Datasets move to training-ready state without review."
    >
      <DatasetStatsCards stats={stats} />

      <Card className="mt-8">
        <CardHeader>
          <CardTitle>Pipeline Status</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm text-slate-600 dark:text-slate-400">
          <p>Upload → Storage → Validation worker → Processing → Training-ready</p>
          <p>
            When <strong>{process.env.NEXT_PUBLIC_TRAINING_THRESHOLD ?? "50,000"}</strong>{" "}
            datasets are ready, a training job is created automatically.
          </p>
        </CardContent>
      </Card>
    </AdminShell>
  );
}
