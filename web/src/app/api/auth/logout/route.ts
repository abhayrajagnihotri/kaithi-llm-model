import { apiSuccess, handleApiError } from "@/lib/api/errors";
import { logoutUser } from "@/services/auth.service";

export async function POST() {
  try {
    await logoutUser();
    return apiSuccess({ success: true });
  } catch (error) {
    return handleApiError(error);
  }
}
