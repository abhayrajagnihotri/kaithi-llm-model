import { backendFetch } from "@/lib/api/backend-proxy";
import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET(request: Request) {
  try {
    await requireAdmin();
    const { searchParams } = new URL(request.url);
    const includeTerminated = searchParams.get("include_terminated") === "true";
    const response = await backendFetch(
      `/api/gpu/list?include_terminated=${includeTerminated ? "true" : "false"}`,
    );
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Failed to list GPUs.", response.status);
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
