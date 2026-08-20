import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function POST(request: Request) {
  try {
    await requireAdmin();
    const { searchParams } = new URL(request.url);
    const configId = searchParams.get("config_id");
    const path = configId
      ? `/admin/gpu/validate?config_id=${encodeURIComponent(configId)}`
      : "/admin/gpu/validate";
    const response = await backendFetch(path, { method: "POST" });
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? "GPU validation failed.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
