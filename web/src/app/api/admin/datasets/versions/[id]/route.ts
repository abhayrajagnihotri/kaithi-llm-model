import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function GET(_request: Request, context: RouteContext) {
  try {
    await requireAdmin();
    const { id } = await context.params;
    const response = await backendFetch(`/api/datasets/versions/${id}`);
    const data = await response.json();

    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Dataset version not found.", response.status);
    }

    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}

export async function DELETE(_request: Request, context: RouteContext) {
  try {
    await requireAdmin();
    const { id } = await context.params;
    const response = await backendFetch(`/api/datasets/versions/${id}`, { method: "DELETE" });
    const data = await response.json();

    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Failed to delete dataset version.", response.status);
    }

    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
