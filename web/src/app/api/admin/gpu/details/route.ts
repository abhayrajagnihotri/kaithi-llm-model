import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET(request: Request) {
  try {
    await requireAdmin();
    const { searchParams } = new URL(request.url);
    const configId = searchParams.get("config_id");
    const path = configId
      ? `/admin/gpu/details?config_id=${encodeURIComponent(configId)}`
      : "/admin/gpu/details";
    const response = await backendFetch(path);
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? "Failed to load GPU details.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
