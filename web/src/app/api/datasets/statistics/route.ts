import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAuth } from "@/lib/auth/require-auth";

export async function GET() {
  try {
    await requireAuth();
    const response = await backendFetch("/api/datasets/statistics");
    const data = await response.json();

    if (!response.ok) {
      return apiError(data.error ?? "Failed to load statistics.", response.status);
    }

    return apiSuccess({ stats: data });
  } catch (error) {
    return handleApiError(error);
  }
}
