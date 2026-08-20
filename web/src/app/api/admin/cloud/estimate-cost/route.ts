import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET(request: NextRequest) {
  try {
    await requireAdmin();
    const catalogId = request.nextUrl.searchParams.get("catalog_id");
    const epochs = request.nextUrl.searchParams.get("epochs") ?? "3";
    if (!catalogId) {
      return apiError("catalog_id required", 400);
    }

    const { response, data } = await backendFetchJson(
      `/admin/cloud/estimate-cost?catalog_id=${encodeURIComponent(catalogId)}&epochs=${epochs}`,
    );

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to estimate training cost."),
        response.status,
      );
    }

    return apiSuccess({ ...data, success: true });
  } catch (error) {
    return handleApiError(error);
  }
}
