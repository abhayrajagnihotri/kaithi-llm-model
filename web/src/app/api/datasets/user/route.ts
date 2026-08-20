import { apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAuth } from "@/lib/auth/require-auth";

export async function GET() {
  try {
    await requireAuth();
    const response = await backendFetch("/api/datasets");
    const data = await response.json();

    if (!response.ok) {
      return handleApiError(new Error(data.error ?? "Failed to load datasets."));
    }

    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
