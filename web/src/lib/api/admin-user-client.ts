import type { AdminUserDetail, AdminUserListItem } from "@/types/admin-user";

async function parseJson<T>(response: Response): Promise<T> {
  const data = (await response.json()) as T & { error?: string };

  if (!response.ok) {
    throw new Error(data.error ?? "Request failed.");
  }

  return data;
}

export async function fetchAdminUsers(): Promise<AdminUserListItem[]> {
  const response = await fetch("/api/admin/users", { credentials: "include" });
  const data = await parseJson<{ users: AdminUserListItem[] }>(response);
  return data.users;
}

export async function fetchAdminUserDetail(userId: string): Promise<AdminUserDetail> {
  const response = await fetch(`/api/admin/users/${userId}`, { credentials: "include" });
  const data = await parseJson<{ user: AdminUserDetail }>(response);
  return data.user;
}
