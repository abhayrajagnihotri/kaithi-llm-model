import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { countUsers } from "@/repositories/user.repository";

export async function GET() {
  try {
    await requireAdmin();
    const count = await countUsers();
    return apiSuccess({ count });
  } catch (error) {
    return handleApiError(error);
  }
}
