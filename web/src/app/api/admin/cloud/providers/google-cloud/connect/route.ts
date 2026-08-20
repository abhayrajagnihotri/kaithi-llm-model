import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetchJson } from "@/lib/api/backend-proxy";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function POST(request: NextRequest) {
  try {
    await requireAdmin();
    const body = await request.json();
    const { response, data } = await backendFetchJson("/admin/cloud/providers/google-cloud/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

    if (!response.ok || !data) {
      return apiError(
        String(data?.detail ?? data?.error ?? "Failed to connect Google Cloud provider."),
        response.status,
      );
    }

    return apiSuccess({
      ...data,
      success: true,
      providers: Array.isArray(data.providers) ? data.providers : [],
    });
  } catch (error) {
    return handleApiError(error);
  }
}
