import type { UserRole } from "@/types/user";

export type AccountStatus = "active";

export interface AdminUserListItem {
  id: string;
  name: string;
  email: string;
  createdAt: string;
  accountStatus: AccountStatus;
  role: UserRole;
}

export interface AdminUserUpload {
  id: string;
  fileName: string;
  uploadDate: string;
  status: string;
  processingStatus: string | null;
}

export interface AdminUserActivity {
  totalUploads: number;
  processing: number;
  readyForTraining: number;
  failed: number;
  usedForTraining: number;
  trainingJobsCreated: number;
  lastActivity: string | null;
}

export interface AdminUserDetail extends AdminUserListItem {
  activity: AdminUserActivity;
  uploads: AdminUserUpload[];
}
