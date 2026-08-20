import { backendFetch } from "@/lib/api/backend-proxy";
import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function POST(request: Request) {
  try {
    await requireAdmin();
    const body = await request.json();
    const response = await backendFetch("/api/gpu/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Failed to create GPU.", response.status);
    }
    return apiSuccess(data, 201);
  } catch (error) {
    return handleApiError(error);
  }
}
