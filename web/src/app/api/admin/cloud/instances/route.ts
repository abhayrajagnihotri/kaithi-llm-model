import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET() {
  try {
    await requireAdmin();
    const { response, data } = await backendFetchJson("/admin/cloud/instances");

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to load GPU instances."),
        response.status,
      );
    }

    return apiSuccess({
      ...data,
      success: true,
      instances: Array.isArray(data.instances) ? data.instances : [],
    });
  } catch (error) {
    return handleApiError(error);
  }
}
