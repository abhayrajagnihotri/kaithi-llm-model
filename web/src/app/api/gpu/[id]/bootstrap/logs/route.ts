import { backendFetch } from "@/lib/api/backend-proxy";
import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function GET(_request: Request, context: RouteContext) {
  try {
    await requireAdmin();
    const { id } = await context.params;
    const response = await backendFetch(`/api/gpu/${encodeURIComponent(id)}/bootstrap/logs`);
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Failed to load bootstrap logs.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
