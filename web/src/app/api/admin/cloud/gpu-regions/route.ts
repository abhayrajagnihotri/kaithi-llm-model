import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET(request: NextRequest) {
  try {
    await requireAdmin();
    const provider = request.nextUrl.searchParams.get("provider") ?? "digitalocean";
    const path = `/admin/cloud/gpu-regions?provider=${encodeURIComponent(provider)}`;
    const { response, data } = await backendFetchJson(path);

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to load GPU regions."),
        response.status,
      );
    }

    return apiSuccess({
      ...data,
      success: true,
      regions: Array.isArray(data.regions) ? data.regions : [],
      sizes: Array.isArray(data.sizes) ? data.sizes : [],
    });
  } catch (error) {
    return handleApiError(error);
  }
}
