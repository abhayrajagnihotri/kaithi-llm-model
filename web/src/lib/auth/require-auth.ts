import { getCurrentUser } from "@/services/auth.service";
import { ApiError } from "@/lib/api/errors";
import type { SessionUser, UserRole } from "@/types/user";

export async function requireAuth(): Promise<SessionUser> {
  const { user } = await getCurrentUser();

  if (!user) {
    throw new ApiError(401, "Authentication required.");
  }

  return user;
}

export async function requireRole(roles: UserRole[]): Promise<SessionUser> {
  const user = await requireAuth();

  if (!roles.includes(user.role)) {
    throw new ApiError(403, "You do not have permission to perform this action.");
  }

  return user;
}

export async function requireAdmin(): Promise<SessionUser> {
  return requireRole(["admin"]);
}
