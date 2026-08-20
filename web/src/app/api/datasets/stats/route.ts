import { apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAuth } from "@/lib/auth/require-auth";

export async function GET() {
  try {
    await requireAuth();
    const response = await backendFetch("/api/datasets/statistics");
    const data = await response.json();

    if (!response.ok) {
      return handleApiError(new Error(data.error ?? "Failed to load statistics."));
    }

    return apiSuccess({
      stats: {
        total: data.total_uploaded,
        uploaded: Math.max(
          0,
          data.total_uploaded -
            data.processing -
            data.ready_for_training -
            data.failed -
            data.used_for_training,
        ),
        processing: data.processing,
        ready: data.ready_for_training,
        failed: data.failed,
        usedForTraining: data.used_for_training,
      },
    });
  } catch (error) {
    return handleApiError(error);
  }
}
