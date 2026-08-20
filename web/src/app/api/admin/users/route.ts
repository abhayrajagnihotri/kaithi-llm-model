import { apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { listAdminUsers } from "@/services/admin-user.service";

export async function GET() {
  try {
    await requireAdmin();
    const users = await listAdminUsers();
    return apiSuccess({ users });
  } catch (error) {
    return handleApiError(error);
  }
}
