import { apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { getAdminUserDetail } from "@/services/admin-user.service";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function GET(_request: Request, context: RouteContext) {
  try {
    await requireAdmin();
    const { id } = await context.params;
    const user = await getAdminUserDetail(id);
    return apiSuccess({ user });
  } catch (error) {
    return handleApiError(error);
  }
}
