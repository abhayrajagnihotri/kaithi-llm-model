import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

interface RouteContext {
  params: Promise<{ id: string; action: string }>;
}

const ALLOWED_ACTIONS = new Set(["approve", "deploy", "archive"]);

export async function POST(_request: Request, context: RouteContext) {
  try {
    await requireAdmin();
    const { id, action } = await context.params;

    if (!ALLOWED_ACTIONS.has(action)) {
      return apiError("Invalid lifecycle action.", 400);
    }

    const response = await backendFetch(`/api/models/${id}/${action}`, { method: "POST" });
    const data = await response.json();

    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? `Failed to ${action} model.`, response.status);
    }

    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
