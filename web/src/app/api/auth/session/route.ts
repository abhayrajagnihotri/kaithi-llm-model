import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { getCurrentUser } from "@/services/auth.service";

export async function GET() {
  try {
    const user = await getCurrentUser();

    if (!user) {
      return apiError("Not authenticated.", 401);
    }

    return apiSuccess({ user });
  } catch (error) {
    return handleApiError(error);
  }
}
