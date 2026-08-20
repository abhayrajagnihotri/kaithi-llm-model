import { backendFetch } from "@/lib/api/backend-proxy";
import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET() {
  try {
    await requireAdmin();
    const response = await backendFetch("/api/gpu/providers");
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Failed to load providers.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
