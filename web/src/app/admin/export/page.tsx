"use client";

import { useEffect, useState } from "react";
import { Download, FileJson, FileSpreadsheet, FileText, ImageIcon } from "lucide-react";
import { toast } from "sonner";

import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import type { ExportStatistics } from "@/types/export";

const exportOptions = [
  {
    id: "json",
    label: "Export JSON",
    description: "Array of { image, translation } objects — ideal for ML pipelines.",
    href: "/api/admin/export/json",
    icon: FileJson,
    filename: "kaithi-training-dataset.json",
  },
  {
    id: "jsonl",
    label: "Export JSONL",
    description: "One JSON object per line — standard for LLM fine-tuning.",
    href: "/api/admin/export/jsonl",
    icon: FileText,
    filename: "kaithi-training-dataset.jsonl",
  },
  {
    id: "csv",
    label: "Export CSV",
    description: "Spreadsheet-friendly format with image path and translation columns.",
    href: "/api/admin/export/csv",
    icon: FileSpreadsheet,
    filename: "kaithi-training-dataset.csv",
  },
] as const;

async function downloadExport(url: string, fallbackFilename: string) {
  const response = await fetch(url, { credentials: "include" });

  if (!response.ok) {
    const data = (await response.json().catch(() => null)) as { error?: string } | null;
    throw new Error(data?.error ?? "Export failed.");
  }

  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition");
  const filenameMatch = disposition?.match(/filename="(.+)"/);
  const filename = filenameMatch?.[1] ?? fallbackFilename;

  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(objectUrl);
}

export default function AdminExportPage() {
  const [stats, setStats] = useState<ExportStatistics | null>(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/admin/export/stats", { credentials: "include" })
      .then(async (response) => {
        if (!response.ok) {
          throw new Error("Failed to load export statistics.");
        }
        const data = (await response.json()) as { stats: ExportStatistics };
        setStats(data.stats);
      })
      .catch((error) => {
        toast.error(error instanceof Error ? error.message : "Failed to load stats.");
      })
      .finally(() => setLoading(false));
  }, []);

  const handleDownload = async (option: (typeof exportOptions)[number]) => {
    setDownloading(option.id);

    try {
      await downloadExport(option.href, option.filename);
      toast.success(`${option.label} downloaded successfully.`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Download failed.");
    } finally {
      setDownloading(null);
    }
  };

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading export data..." />;
  }

  const statCards = [
    {
      label: "Training-Ready Records",
      value: stats?.totalReady ?? 0,
      icon: FileJson,
      color: "text-indigo-600 dark:text-indigo-400",
      bg: "bg-indigo-50 dark:bg-indigo-950/30",
    },
    {
      label: "Image Files",
      value: stats?.totalImages ?? 0,
      icon: ImageIcon,
      color: "text-emerald-600 dark:text-emerald-400",
      bg: "bg-emerald-50 dark:bg-emerald-950/30",
    },
    {
      label: "Text Files",
      value: stats?.totalTextFiles ?? 0,
      icon: FileText,
      color: "text-amber-600 dark:text-amber-400",
      bg: "bg-amber-50 dark:bg-amber-950/30",
    },
  ];

  return (
    <AdminShell
      title="Export Training Data"
      description="Download validated Kaithi datasets that passed automatic processing."
    >
      <div className="space-y-8">
        <div className="grid gap-4 sm:grid-cols-3">
          {statCards.map(({ label, value, icon: Icon, color, bg }) => (
            <Card key={label}>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle className="text-sm font-medium text-slate-500 dark:text-slate-400">
                  {label}
                </CardTitle>
                <div className={`rounded-lg p-2 ${bg}`}>
                  <Icon className={`h-4 w-4 ${color}`} />
                </div>
              </CardHeader>
              <CardContent>
                <p className={`text-3xl font-bold ${color}`}>{value}</p>
              </CardContent>
            </Card>
          ))}
        </div>

        {(stats?.totalReady ?? 0) === 0 ? (
          <Card className="border-dashed">
            <CardContent className="py-12 text-center">
              <p className="text-lg font-medium text-slate-900 dark:text-white">
                No training-ready datasets yet
              </p>
              <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                Datasets are promoted automatically after upload validation completes.
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-3">
            {exportOptions.map((option) => {
              const Icon = option.icon;
              const isDownloading = downloading === option.id;

              return (
                <Card key={option.id} className="flex flex-col">
                  <CardHeader>
                    <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 dark:bg-indigo-950/40">
                      <Icon className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
                    </div>
                    <CardTitle>{option.label}</CardTitle>
                  </CardHeader>
                  <CardContent className="flex flex-1 flex-col justify-between gap-4">
                    <p className="text-sm text-slate-600 dark:text-slate-400">
                      {option.description}
                    </p>
                    <Button
                      className="w-full"
                      loading={isDownloading}
                      onClick={() => handleDownload(option)}
                    >
                      <Download className="h-4 w-4" />
                      Download
                    </Button>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Export format reference</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm text-slate-600 dark:text-slate-400">
            <div>
              <p className="font-medium text-slate-900 dark:text-white">JSON</p>
              <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-800/50">
{`[
  {
    "fileUrl": "https://.../training-ready/abc.jsonl",
    "fileName": "manuscript.png",
    "language": "kaithi",
    "validationScore": 0.95,
    "status": "READY_FOR_TRAINING"
  }
]`}
              </pre>
            </div>
            <div>
              <p className="font-medium text-slate-900 dark:text-white">JSONL</p>
              <pre className="mt-2 overflow-x-auto rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-800/50">
{`{"fileUrl":"https://.../training-ready/abc.jsonl","fileName":"manuscript.png","language":"kaithi","validationScore":0.95,"status":"READY_FOR_TRAINING"}`}
              </pre>
            </div>
          </CardContent>
        </Card>
      </div>
    </AdminShell>
  );
}
