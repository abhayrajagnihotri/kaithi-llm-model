import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET() {
  try {
    await requireAdmin();
    const { response, data } = await backendFetchJson("/admin/cloud/providers/google-cloud/status");

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to load Google Cloud provider status."),
        response.status,
      );
    }

    return apiSuccess({
      ...data,
      success: true,
    });
  } catch (error) {
    return handleApiError(error);
  }
}
