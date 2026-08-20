"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { DatasetStatsCards } from "@/components/dataset/DatasetStatsCards";
import { DashboardShell } from "@/components/layout/DashboardShell";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/context/AuthContext";
import { fetchDatasetStats } from "@/lib/api/dataset-client";
import type { DatasetStats } from "@/types/dataset";

export default function DashboardPage() {
  const { user } = useAuth();
  const [stats, setStats] = useState<DatasetStats>({
    total: 0,
    uploaded: 0,
    processing: 0,
    ready: 0,
    failed: 0,
    usedForTraining: 0,
  });

  useEffect(() => {
    fetchDatasetStats().then(setStats).catch(() => {
      // Stats remain at zero on error.
    });
  }, []);

  return (
    <DashboardShell
      title={`Welcome, ${user?.name ?? "User"}`}
      description="Upload Kaithi documents and track your translation contributions."
    >
      <div className="space-y-8">
        <DatasetStatsCards stats={stats} />

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <Card className="border-indigo-200/60 dark:border-indigo-500/20">
            <CardHeader>
              <CardTitle>AI Translate</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Upload a Kaithi image, enter text directly, or use both for instant Hindi translation.
              </p>
              <Link href="/dashboard/translate">
                <Button className="btn-glow">Try AI Translate</Button>
              </Link>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Contribute Data</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Upload Kaithi images and Hindi translations to help train the
                AI model.
              </p>
              <Link href="/dashboard/upload">
                <Button>Upload Dataset</Button>
              </Link>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>My Uploads</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm text-slate-600 dark:text-slate-400">
                View automatic validation status and training-ready datasets.
              </p>
              <Link href="/dashboard/my-uploads">
                <Button variant="secondary">View Uploads</Button>
              </Link>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>User Information</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div>
                <dt className="font-medium text-slate-500 dark:text-slate-400">Name</dt>
                <dd className="mt-1 text-slate-900 dark:text-slate-100">{user?.name}</dd>
              </div>
              <div>
                <dt className="font-medium text-slate-500 dark:text-slate-400">Email</dt>
                <dd className="mt-1 text-slate-900 dark:text-slate-100">{user?.email}</dd>
              </div>
              <div>
                <dt className="font-medium text-slate-500 dark:text-slate-400">Role</dt>
                <dd className="mt-1 capitalize text-slate-900 dark:text-slate-100">{user?.role}</dd>
              </div>
            </dl>
          </CardContent>
        </Card>
      </div>
    </DashboardShell>
  );
}
