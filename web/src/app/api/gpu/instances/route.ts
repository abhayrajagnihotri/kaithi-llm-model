import { NextRequest } from "next/server";

import { backendFetch } from "@/lib/api/backend-proxy";
import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";

export async function GET(request: NextRequest) {
  try {
    await requireAdmin();
    const includeTerminated = request.nextUrl.searchParams.get("include_terminated") === "true";
    const path = `/api/gpu/instances?include_terminated=${includeTerminated ? "true" : "false"}`;
    const response = await backendFetch(path);
    const data = await response.json();
    if (!response.ok) {
      return apiError(data.detail ?? data.error ?? "Failed to list GPU instances.", response.status);
    }
    return apiSuccess(data);
  } catch (error) {
    return handleApiError(error);
  }
}
