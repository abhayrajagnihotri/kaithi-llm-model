import { ApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { createRoleChangeAudit } from "@/repositories/role-audit.repository";
import {
  findAllUsers,
  findPublicUserById,
  updateUserRole,
  type PublicUserRecord,
} from "@/repositories/user.repository";
import type {
  AdminUserActivity,
  AdminUserDetail,
  AdminUserListItem,
  AdminUserUpload,
} from "@/types/admin-user";
import type { SessionUser, UserRole } from "@/types/user";

function toListItem(user: PublicUserRecord): AdminUserListItem {
  return {
    id: user.id,
    name: user.name,
    email: user.email,
    createdAt: user.createdAt.toISOString(),
    accountStatus: "active",
    role: user.role,
  };
}

interface BackendActivityResponse {
  total_uploads: number;
  processing: number;
  ready_for_training: number;
  failed: number;
  used_for_training: number;
  training_jobs_created: number;
  last_activity: string | null;
  uploads: Array<{
    id: string;
    file_name: string;
    upload_date: string;
    status: string;
    processing_status: string | null;
  }>;
}

function mapActivity(data: BackendActivityResponse): {
  activity: AdminUserActivity;
  uploads: AdminUserUpload[];
} {
  return {
    activity: {
      totalUploads: data.total_uploads,
      processing: data.processing,
      readyForTraining: data.ready_for_training,
      failed: data.failed,
      usedForTraining: data.used_for_training,
      trainingJobsCreated: data.training_jobs_created,
      lastActivity: data.last_activity,
    },
    uploads: data.uploads.map((upload) => ({
      id: upload.id,
      fileName: upload.file_name,
      uploadDate: upload.upload_date,
      status: upload.status,
      processingStatus: upload.processing_status,
    })),
  };
}

async function fetchUserActivity(userId: string): Promise<{
  activity: AdminUserActivity;
  uploads: AdminUserUpload[];
}> {
  const response = await backendFetch(`/api/admin/users/${userId}/activity`);
  const data = (await response.json()) as BackendActivityResponse & {
    detail?: string;
    error?: string;
  };

  if (!response.ok) {
    throw new ApiError(
      response.status,
      data.detail ?? data.error ?? "Failed to load user activity.",
    );
  }

  return mapActivity(data);
}

export async function listAdminUsers(): Promise<AdminUserListItem[]> {
  const users = await findAllUsers();
  return users.map(toListItem);
}

export async function getAdminUserDetail(userId: string): Promise<AdminUserDetail> {
  const user = await findPublicUserById(userId);

  if (!user) {
    throw new ApiError(404, "User not found.");
  }

  const { activity, uploads } = await fetchUserActivity(userId);

  return {
    ...toListItem(user),
    activity,
    uploads,
  };
}

export async function updateAdminUserRole(
  admin: SessionUser,
  userId: string,
  newRole: UserRole,
): Promise<AdminUserListItem> {
  if (admin.id === userId && admin.role === "admin" && newRole === "user") {
    throw new ApiError(403, "You cannot remove your own admin access.");
  }

  const existing = await findPublicUserById(userId);

  if (!existing) {
    throw new ApiError(404, "User not found.");
  }

  if (existing.role === newRole) {
    throw new ApiError(400, `User is already assigned the ${newRole.toUpperCase()} role.`);
  }

  const updated = await updateUserRole(userId, newRole);

  await createRoleChangeAudit({
    targetUserId: updated.id,
    targetEmail: updated.email,
    adminUserId: admin.id,
    adminEmail: admin.email,
    previousRole: existing.role,
    newRole: updated.role,
  });

  console.info("[admin/users/role] Role updated", {
    adminUserId: admin.id,
    adminEmail: admin.email,
    targetUserId: updated.id,
    targetEmail: updated.email,
    previousRole: existing.role,
    newRole: updated.role,
    timestamp: new Date().toISOString(),
  });

  return toListItem(updated);
}
