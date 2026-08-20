import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAuth } from "@/lib/auth/require-auth";

export async function POST(request: Request) {
  try {
    await requireAuth();
    const body = await request.json();
    const response = await backendFetch("/api/translate/text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.error ?? "Translation failed.", response.status);
    }
    return apiSuccess(data, response.status);
  } catch (error) {
    return handleApiError(error);
  }
}
