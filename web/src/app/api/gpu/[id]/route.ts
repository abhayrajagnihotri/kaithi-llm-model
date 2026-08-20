import { backendFetch } from "@/lib/api/backend-proxy";
import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function GET(request: Request, context: RouteContext) {
  try {
    await requireAdmin();
    const { id } = await context.params;
    const { searchParams } = new URL(request.url);
    const refresh = searchParams.get("refresh") !== "false";
    const response = await backendFetch(
      `/api/gpu/${encodeURIComponent(id)}?refresh=${refresh ? "true" : "false"}`,
    );
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Failed to load GPU.", response.status);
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
    const response = await backendFetch(`/api/gpu/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Failed to delete GPU.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
