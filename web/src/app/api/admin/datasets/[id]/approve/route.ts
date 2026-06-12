import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { updateDatasetStatus } from "@/services/dataset.service";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function PATCH(_request: Request, context: RouteContext) {
  try {
    await requireAdmin();

    const { id } = await context.params;
    const dataset = await updateDatasetStatus(id, "approved");

    if (!dataset) {
      return apiError("Dataset not found.", 404);
    }

    return apiSuccess({ success: true, dataset });
  } catch (error) {
    return handleApiError(error);
  }
}
