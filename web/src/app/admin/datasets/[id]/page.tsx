"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, Download } from "lucide-react";
import { toast } from "sonner";

import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { fetchDatasetVersion } from "@/lib/api/dataset-version-client";
import type { DatasetVersionDetail } from "@/types/dataset-version";

export default function DatasetVersionDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [version, setVersion] = useState<DatasetVersionDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchDatasetVersion(id)
      .then(setVersion)
      .catch((error) => toast.error(error instanceof Error ? error.message : "Failed to load."))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading version..." />;
  }

  if (!version) {
    return (
      <AdminShell title="Dataset version" description="Not found">
        <Link href="/admin/datasets">
          <Button variant="secondary">
            <ArrowLeft className="h-4 w-4" />
            Back to datasets
          </Button>
        </Link>
      </AdminShell>
    );
  }

  const summary = [
    { label: "Total records", value: version.totalRecords },
    { label: "Valid records", value: version.validRecords },
    { label: "Rejected records", value: version.rejectedRecords },
    { label: "Duplicate records", value: version.duplicateRecords },
    { label: "Quality score", value: version.qualityScore ?? "—" },
    { label: "Train / Val / Test", value: `${version.trainCount} / ${version.validationCount} / ${version.testCount}` },
  ];

  return (
    <AdminShell
      title={version.name}
      description={`Version ${version.version} — ${version.description ?? "no description"}`}
    >
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <Link href="/admin/datasets">
            <Button variant="secondary" size="sm">
              <ArrowLeft className="h-4 w-4" />
              Back
            </Button>
          </Link>
          <Badge variant={version.status === "READY" ? "approved" : "pending"}>
            {version.status}
          </Badge>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Processing summary</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {summary.map((item) => (
                <div key={item.label}>
                  <dt className="text-sm text-slate-500 dark:text-slate-400">{item.label}</dt>
                  <dd className="text-lg font-semibold text-slate-900 dark:text-white">
                    {item.value}
                  </dd>
                </div>
              ))}
            </dl>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Storage location</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <p className="font-mono text-xs text-slate-600 dark:text-slate-400">
              {version.storagePath}
            </p>
            <div className="flex flex-wrap gap-2">
              {Object.entries(version.downloadLinks).map(([split, url]) =>
                url ? (
                  <a key={split} href={url} target="_blank" rel="noopener noreferrer">
                    <Button variant="secondary" size="sm">
                      <Download className="h-4 w-4" />
                      {split}.jsonl
                    </Button>
                  </a>
                ) : (
                  <Button key={split} variant="ghost" size="sm" disabled>
                    {split}.jsonl unavailable
                  </Button>
                ),
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Source uploads ({version.sourceUploadIds.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {version.sourceUploadIds.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400">No source uploads recorded.</p>
            ) : (
              <ul className="space-y-1 font-mono text-xs text-slate-600 dark:text-slate-400">
                {version.sourceUploadIds.map((sourceId) => (
                  <li key={sourceId}>{sourceId}</li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </AdminShell>
  );
}
