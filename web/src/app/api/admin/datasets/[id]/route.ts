import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { deleteDataset } from "@/services/dataset.service";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function DELETE(_request: Request, context: RouteContext) {
  try {
    await requireAdmin();

    const { id } = await context.params;
    const deleted = await deleteDataset(id);

    if (!deleted) {
      return apiError("Dataset not found.", 404);
    }

    return apiSuccess({ success: true });
  } catch (error) {
    return handleApiError(error);
  }
}
