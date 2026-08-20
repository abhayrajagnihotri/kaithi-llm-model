import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function POST() {
  try {
    await requireAdmin();
    const { response, data } = await backendFetchJson(
      "/admin/cloud/providers/digitalocean/validate-ssh-key",
      { method: "POST" },
    );

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "SSH key validation failed."),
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
