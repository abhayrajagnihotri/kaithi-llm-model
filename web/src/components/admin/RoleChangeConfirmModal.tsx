"use client";

import { Button } from "@/components/ui/Button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { AdminUserListItem } from "@/types/admin-user";
import type { UserRole } from "@/types/user";

function formatRole(role: UserRole): string {
  return role === "admin" ? "ADMIN" : "USER";
}

interface RoleChangeConfirmModalProps {
  user: AdminUserListItem | null;
  targetRole: UserRole | null;
  open: boolean;
  loading: boolean;
  onOpenChange: (open: boolean) => void;
  onConfirm: () => void;
}

export function RoleChangeConfirmModal({
  user,
  targetRole,
  open,
  loading,
  onOpenChange,
  onConfirm,
}: RoleChangeConfirmModalProps) {
  if (!user || !targetRole) {
    return null;
  }

  const actionLabel = targetRole === "admin" ? "Make Admin" : "Remove Admin";

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Confirm role change</DialogTitle>
          <DialogDescription>
            Review the role change below before applying it to{" "}
            <span className="font-medium text-slate-900 dark:text-white">
              {user.name}
            </span>
            .
          </DialogDescription>
        </DialogHeader>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm dark:border-slate-700 dark:bg-slate-800/50">
          <p className="text-slate-600 dark:text-slate-300">
            <span className="font-medium">User:</span> {user.email}
          </p>
          <p className="mt-2 text-slate-600 dark:text-slate-300">
            <span className="font-medium">Current role:</span>{" "}
            {formatRole(user.role)}
          </p>
          <p className="mt-2 text-slate-600 dark:text-slate-300">
            <span className="font-medium">New role:</span> {formatRole(targetRole)}
          </p>
        </div>

        <DialogFooter>
          <Button variant="secondary" onClick={() => onOpenChange(false)} disabled={loading}>
            Cancel
          </Button>
          <Button onClick={onConfirm} disabled={loading}>
            {loading ? "Updating..." : actionLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
