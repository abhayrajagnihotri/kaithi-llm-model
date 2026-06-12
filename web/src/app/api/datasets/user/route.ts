import { apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAuth } from "@/lib/auth/require-auth";
import { getUserDatasets } from "@/services/dataset.service";

export async function GET() {
  try {
    const user = await requireAuth();
    const datasets = await getUserDatasets(user.id);

    return apiSuccess({ datasets });
  } catch (error) {
    return handleApiError(error);
  }
}
