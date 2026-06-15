import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { backendFetch } from "@/lib/api/backend-proxy";
import { requireAuth } from "@/lib/auth/require-auth";

export async function POST(request: NextRequest) {
  try {
    await requireAuth();
    const formData = await request.formData();

    const response = await backendFetch("/api/datasets/upload", {
      method: "POST",
      body: formData,
    });

    const data = await response.json();

    if (!response.ok) {
      return apiError(data.error ?? "Upload failed.", response.status);
    }

    return apiSuccess(data, response.status);
  } catch (error) {
    return handleApiError(error);
  }
}
