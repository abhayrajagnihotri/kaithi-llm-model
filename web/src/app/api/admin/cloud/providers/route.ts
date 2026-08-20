import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET() {
  try {
    await requireAdmin();
    const { response, data } = await backendFetchJson("/admin/cloud/providers");

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to load cloud providers."),
        response.status,
      );
    }

    return apiSuccess({
      ...data,
      success: true,
      providers: Array.isArray(data.providers) ? data.providers : [],
    });
  } catch (error) {
    return handleApiError(error);
  }
}
