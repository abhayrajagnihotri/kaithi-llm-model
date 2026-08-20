"use client";

import { useCallback, useEffect, useState } from "react";
import { Shield, ShieldOff, Users } from "lucide-react";
import { toast } from "sonner";

import { RoleChangeConfirmModal } from "@/components/admin/RoleChangeConfirmModal";
import { UserDetailModal } from "@/components/admin/UserDetailModal";
import { AdminShell } from "@/components/layout/AdminShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { useAuth } from "@/context/AuthContext";
import {
  fetchAdminUsers,
  updateAdminUserRole,
} from "@/lib/api/admin-user-client";
import type { AdminUserListItem } from "@/types/admin-user";
import type { UserRole } from "@/types/user";

function formatRole(role: UserRole): string {
  return role === "admin" ? "ADMIN" : "USER";
}

function roleBadgeVariant(role: UserRole): "default" | "secondary" {
  return role === "admin" ? "default" : "secondary";
}

export default function AdminUsersPage() {
  const { user: currentAdmin } = useAuth();
  const [users, setUsers] = useState<AdminUserListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [roleModalOpen, setRoleModalOpen] = useState(false);
  const [roleChangeUser, setRoleChangeUser] = useState<AdminUserListItem | null>(null);
  const [targetRole, setTargetRole] = useState<UserRole | null>(null);
  const [roleUpdating, setRoleUpdating] = useState(false);
  const [busyUserId, setBusyUserId] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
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

  const openRoleChange = (user: AdminUserListItem, nextRole: UserRole) => {
    setRoleChangeUser(user);
    setTargetRole(nextRole);
    setRoleModalOpen(true);
  };

  const confirmRoleChange = async () => {
    if (!roleChangeUser || !targetRole) {
      return;
    }

    setRoleUpdating(true);
    setBusyUserId(roleChangeUser.id);

    try {
      const updated = await updateAdminUserRole(roleChangeUser.id, targetRole);
      toast.success(
        `${updated.name} is now ${formatRole(updated.role)}.`,
      );
      setRoleModalOpen(false);
      setRoleChangeUser(null);
      setTargetRole(null);
      await load();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Failed to update role.");
    } finally {
      setRoleUpdating(false);
      setBusyUserId(null);
    }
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
                      <th className="px-3 py-2 font-medium">Role</th>
                      <th className="px-3 py-2 font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((user) => {
                      const isSelf = currentAdmin?.id === user.id;
                      const isBusy = busyUserId === user.id;
                      const canPromote = user.role === "user";
                      const canDemote = user.role === "admin" && !isSelf;

                      return (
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
                          <td className="px-3 py-3">
                            <Badge variant={roleBadgeVariant(user.role)}>
                              {formatRole(user.role)}
                            </Badge>
                          </td>
                          <td className="px-3 py-3">
                            <div className="flex flex-wrap gap-2">
                              {canPromote ? (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  disabled={isBusy}
                                  onClick={() => openRoleChange(user, "admin")}
                                >
                                  <Shield className="mr-1 h-3.5 w-3.5" />
                                  Make Admin
                                </Button>
                              ) : null}
                              {canDemote ? (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  disabled={isBusy}
                                  onClick={() => openRoleChange(user, "user")}
                                >
                                  <ShieldOff className="mr-1 h-3.5 w-3.5" />
                                  Remove Admin
                                </Button>
                              ) : null}
                              {isSelf && user.role === "admin" ? (
                                <span className="text-xs text-slate-500 dark:text-slate-400">
                                  You
                                </span>
                              ) : null}
                              {!canPromote && !canDemote && !isSelf ? (
                                <span className="text-xs text-slate-400">—</span>
                              ) : null}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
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

      <RoleChangeConfirmModal
        user={roleChangeUser}
        targetRole={targetRole}
        open={roleModalOpen}
        loading={roleUpdating}
        onOpenChange={(open) => {
          if (!roleUpdating) {
            setRoleModalOpen(open);
            if (!open) {
              setRoleChangeUser(null);
              setTargetRole(null);
            }
          }
        }}
        onConfirm={() => void confirmRoleChange()}
      />
    </AdminShell>
  );
}
