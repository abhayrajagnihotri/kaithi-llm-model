import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function POST(_request: Request, context: RouteContext) {
  try {
    await requireAdmin();
    const { id } = await context.params;
    const response = await backendFetch(`/api/training/jobs/${encodeURIComponent(id)}/resume`, {
      method: "POST",
    });
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Resume failed.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
