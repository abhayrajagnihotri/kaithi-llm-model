import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET(request: NextRequest) {
  try {
    await requireAdmin();
    const provider = request.nextUrl.searchParams.get("provider");
    const path = provider
      ? `/admin/cloud/gpu-pricing?provider=${encodeURIComponent(provider)}`
      : "/admin/cloud/gpu-pricing";
    const { response, data } = await backendFetchJson(path);

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to load GPU pricing."),
        response.status,
      );
    }

    return apiSuccess({
      ...data,
      success: true,
      pricing: Array.isArray(data.pricing) ? data.pricing : [],
    });
  } catch (error) {
    return handleApiError(error);
  }
}
