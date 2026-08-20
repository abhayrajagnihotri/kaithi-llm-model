import type { UserRole } from "@/types/user";

export const USERS_STORAGE_KEY = "kaithi_users";
export const SESSION_STORAGE_KEY = "kaithi_session";

export function getDashboardPathForRole(role: UserRole): string {
  return role === "admin" ? "/admin" : "/dashboard";
}
