import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET(
  _request: Request,
  context: { params: Promise<{ jobId: string }> },
) {
  try {
    await requireAdmin();
    const { jobId } = await context.params;
    const response = await backendFetch(`/admin/training/logs/${encodeURIComponent(jobId)}`);
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? "Failed to load logs.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
