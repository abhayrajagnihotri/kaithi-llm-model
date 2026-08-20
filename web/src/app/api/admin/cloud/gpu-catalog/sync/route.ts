import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function POST(request: NextRequest) {
  try {
    await requireAdmin();
    const provider = request.nextUrl.searchParams.get("provider") ?? "digitalocean";
    const path = `/admin/cloud/gpu-catalog/sync?provider=${encodeURIComponent(provider)}`;
    const { response, data } = await backendFetchJson(path, { method: "POST" });

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to sync GPU catalog."),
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
