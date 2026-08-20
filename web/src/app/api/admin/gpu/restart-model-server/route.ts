import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function POST() {
  try {
    await requireAdmin();
    const response = await backendFetch("/admin/gpu/restart-model-server", { method: "POST" });
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? "Model server restart failed.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
