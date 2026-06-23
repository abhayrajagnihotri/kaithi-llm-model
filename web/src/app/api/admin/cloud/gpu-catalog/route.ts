import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET(request: NextRequest) {
  try {
    await requireAdmin();
    const provider = request.nextUrl.searchParams.get("provider");
    const path = provider
      ? `/admin/cloud/gpu-catalog?provider=${encodeURIComponent(provider)}`
      : "/admin/cloud/gpu-catalog";
    const { response, data } = await backendFetchJson(path);

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to load GPU catalog."),
        response.status,
      );
    }

    return apiSuccess({
      ...data,
      success: true,
      gpus: Array.isArray(data.gpus) ? data.gpus : [],
    });
  } catch (error) {
    return handleApiError(error);
  }
}
