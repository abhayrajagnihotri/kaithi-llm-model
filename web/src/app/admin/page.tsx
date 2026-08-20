"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { DatasetStatsCards } from "@/components/dataset/DatasetStatsCards";
import { AdminShell } from "@/components/layout/AdminShell";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/context/AuthContext";
import { fetchUserCount } from "@/lib/api/client";
import { fetchDatasetStats } from "@/lib/api/dataset-client";
import type { DatasetStats } from "@/types/dataset";

export default function AdminPage() {
  const { user } = useAuth();
  const [userCount, setUserCount] = useState(0);
  const [stats, setStats] = useState<DatasetStats>({
    total: 0,
    uploaded: 0,
    processing: 0,
    ready: 0,
    failed: 0,
    usedForTraining: 0,
  });

  useEffect(() => {
    fetchUserCount().then(setUserCount).catch(() => setUserCount(0));
    fetchDatasetStats().then(setStats).catch(() => {
      // Stats remain at zero on error.
    });
  }, []);

  return (
    <AdminShell
      title="Welcome Admin"
      description="Monitor dataset submissions and platform activity."
    >
      <div className="space-y-8">
        <DatasetStatsCards stats={stats} />

        <div className="grid gap-4 sm:grid-cols-2">
          <Link href="/admin/users">
            <Card className="card-hover cursor-pointer transition-shadow hover:shadow-md">
              <CardHeader>
                <CardTitle>Registered Users</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-4xl font-bold text-indigo-600 dark:text-indigo-400">
                  {userCount}
                </p>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
                  Click to view all registered users
                </p>
              </CardContent>
            </Card>
          </Link>

          <Card>
            <CardHeader>
              <CardTitle>Signed in as</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-lg font-semibold text-slate-900 dark:text-white">
                {user?.name}
              </p>
              <p className="text-sm text-slate-500 dark:text-slate-400">{user?.email}</p>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Quick Actions</CardTitle>
          </CardHeader>
          <CardContent>
            <Link href="/admin/uploads">
              <Button>Review All Uploads</Button>
            </Link>
          </CardContent>
        </Card>
      </div>
    </AdminShell>
  );
}
