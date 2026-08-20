import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function POST(request: Request) {
  try {
    await requireAdmin();
    const body = await request.json();
    const response = await backendFetch("/admin/gpu/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? "Failed to save GPU config.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
