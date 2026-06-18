"use client";

import { useCallback, useEffect, useState } from "react";
import { Users } from "lucide-react";
import { toast } from "sonner";

import { UserDetailModal } from "@/components/admin/UserDetailModal";
import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { fetchAdminUsers } from "@/lib/api/admin-user-client";
import type { AdminUserListItem } from "@/types/admin-user";

export default function AdminUsersPage() {
  const [users, setUsers] = useState<AdminUserListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const load = useCallback(() => {
    return fetchAdminUsers()
      .then(setUsers)
      .catch((error) => {
        toast.error(error instanceof Error ? error.message : "Failed to load users.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openUserDetail = (userId: string) => {
    setSelectedUserId(userId);
    setModalOpen(true);
  };

  if (loading) {
    return <LoadingSpinner fullScreen label="Loading registered users..." />;
  }

  return (
    <AdminShell
      title="Registered Users"
      description="View all platform users, their account details, and upload activity."
    >
      <div className="space-y-8">
        <Card>
          <CardHeader>
            <CardTitle>All Users ({users.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {users.length === 0 ? (
              <div className="py-10 text-center">
                <Users className="mx-auto h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
                  No registered users yet.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-left text-slate-500 dark:border-slate-700 dark:text-slate-400">
                      <th className="px-3 py-2 font-medium">User ID</th>
                      <th className="px-3 py-2 font-medium">Name</th>
                      <th className="px-3 py-2 font-medium">Email</th>
                      <th className="px-3 py-2 font-medium">Registration date</th>
                      <th className="px-3 py-2 font-medium">Account status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((user) => (
                      <tr
                        key={user.id}
                        className="border-b border-slate-100 last:border-0 dark:border-slate-800"
                      >
                        <td className="px-3 py-3 font-mono text-xs text-slate-600 dark:text-slate-300">
                          {user.id}
                        </td>
                        <td className="px-3 py-3">
                          <button
                            type="button"
                            onClick={() => openUserDetail(user.id)}
                            className="font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                          >
                            {user.name}
                          </button>
                        </td>
                        <td className="px-3 py-3">
                          <button
                            type="button"
                            onClick={() => openUserDetail(user.id)}
                            className="text-indigo-600 hover:underline dark:text-indigo-400"
                          >
                            {user.email}
                          </button>
                        </td>
                        <td className="px-3 py-3 text-xs text-slate-500 dark:text-slate-400">
                          {new Date(user.createdAt).toLocaleString()}
                        </td>
                        <td className="px-3 py-3">
                          <Badge variant="approved">Active</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <UserDetailModal
        userId={selectedUserId}
        open={modalOpen}
        onOpenChange={setModalOpen}
      />
    </AdminShell>
  );
}
