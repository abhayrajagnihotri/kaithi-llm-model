import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET() {
  try {
    await requireAdmin();
    const response = await backendFetch("/admin/training/status");
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? "Failed to load training status.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
