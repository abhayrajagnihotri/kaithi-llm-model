"use client";

import { useEffect, useState } from "react";
import { FileText, Loader2, User as UserIcon } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { fetchAdminUserDetail } from "@/lib/api/admin-user-client";
import type { AdminUserDetail } from "@/types/admin-user";

function uploadStatusVariant(
  status: string,
): "approved" | "pending" | "rejected" | "secondary" | "default" {
  const normalized = status.toUpperCase();
  if (normalized.includes("READY") || normalized.includes("COMPLETED") || normalized.includes("USED")) {
    return "approved";
  }
  if (normalized.includes("FAIL")) {
    return "rejected";
  }
  if (normalized.includes("PROCESS") || normalized.includes("UPLOAD")) {
    return "pending";
  }
  return "secondary";
}

function formatDate(value: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString();
}

interface UserDetailModalProps {
  userId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function UserDetailModal({ userId, open, onOpenChange }: UserDetailModalProps) {
  const [user, setUser] = useState<AdminUserDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open || !userId) {
      return;
    }

    setLoading(true);
    setError(null);
    setUser(null);

    fetchAdminUserDetail(userId)
      .then(setUser)
      .catch((fetchError) => {
        const message =
          fetchError instanceof Error ? fetchError.message : "Failed to load user details.";
        setError(message);
        toast.error(message);
      })
      .finally(() => setLoading(false));
  }, [open, userId]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <UserIcon className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
            User Profile
          </DialogTitle>
          <DialogDescription>
            Detailed account and activity information for this registered user.
          </DialogDescription>
        </DialogHeader>

        {loading ? (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="h-8 w-8 animate-spin text-indigo-600 dark:text-indigo-400" />
          </div>
        ) : error ? (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-6 text-center text-sm text-red-700 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
            {error}
          </div>
        ) : user ? (
          <div className="space-y-6">
            <section className="space-y-3">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Basic Information
              </h3>
              <dl className="grid gap-3 sm:grid-cols-2">
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">User ID</dt>
                  <dd className="mt-0.5 font-mono text-sm text-slate-900 dark:text-white">{user.id}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Full name</dt>
                  <dd className="mt-0.5 text-sm font-medium text-slate-900 dark:text-white">{user.name}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Email address</dt>
                  <dd className="mt-0.5 text-sm text-slate-900 dark:text-white">{user.email}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Registration date</dt>
                  <dd className="mt-0.5 text-sm text-slate-900 dark:text-white">
                    {formatDate(user.createdAt)}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Account status</dt>
                  <dd className="mt-0.5">
                    <Badge variant="approved">Active</Badge>
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Role</dt>
                  <dd className="mt-0.5">
                    <Badge variant={user.role === "admin" ? "default" : "secondary"}>
                      {user.role}
                    </Badge>
                  </dd>
                </div>
              </dl>
            </section>

            <section className="space-y-3">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Activity Information
              </h3>
              <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Total uploads</dt>
                  <dd className="mt-0.5 text-lg font-semibold text-indigo-600 dark:text-indigo-400">
                    {user.activity.totalUploads}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Processing</dt>
                  <dd className="mt-0.5 text-lg font-semibold text-amber-600 dark:text-amber-400">
                    {user.activity.processing}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Ready for training</dt>
                  <dd className="mt-0.5 text-lg font-semibold text-emerald-600 dark:text-emerald-400">
                    {user.activity.readyForTraining}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Failed</dt>
                  <dd className="mt-0.5 text-lg font-semibold text-red-600 dark:text-red-400">
                    {user.activity.failed}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Training jobs created</dt>
                  <dd className="mt-0.5 text-lg font-semibold text-slate-900 dark:text-white">
                    {user.activity.trainingJobsCreated}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Last activity</dt>
                  <dd className="mt-0.5 text-sm text-slate-900 dark:text-white">
                    {formatDate(user.activity.lastActivity)}
                  </dd>
                </div>
              </dl>
            </section>

            <section className="space-y-3">
              <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Dataset Information
              </h3>
              {user.uploads.length === 0 ? (
                <div className="rounded-lg border border-dashed border-slate-200 py-8 text-center dark:border-slate-700">
                  <FileText className="mx-auto h-8 w-8 text-slate-400" />
                  <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                    No uploads yet.
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  <p className="text-sm text-slate-600 dark:text-slate-300">
                    {user.uploads.length} uploaded file{user.uploads.length === 1 ? "" : "s"}
                  </p>
                  <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-slate-200 bg-slate-50 text-left text-slate-500 dark:border-slate-700 dark:bg-slate-800/50 dark:text-slate-400">
                          <th className="px-3 py-2 font-medium">File name</th>
                          <th className="px-3 py-2 font-medium">Upload date</th>
                          <th className="px-3 py-2 font-medium">Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {user.uploads.map((upload) => (
                          <tr
                            key={upload.id}
                            className="border-b border-slate-100 last:border-0 dark:border-slate-800"
                          >
                            <td className="px-3 py-2.5 font-medium text-slate-900 dark:text-white">
                              {upload.fileName}
                            </td>
                            <td className="px-3 py-2.5 text-xs text-slate-500 dark:text-slate-400">
                              {formatDate(upload.uploadDate)}
                            </td>
                            <td className="px-3 py-2.5">
                              <Badge variant={uploadStatusVariant(upload.status)}>
                                {upload.processingStatus ?? upload.status}
                              </Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </section>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
