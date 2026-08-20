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

    const raw = await response.text();
    let data: { error?: string; success?: boolean; message?: string };

    try {
      data = raw ? (JSON.parse(raw) as typeof data) : {};
    } catch {
      return apiError(
        raw.trim() || "Upload failed — backend returned an invalid response.",
        response.status >= 400 ? response.status : 502,
      );
    }

    if (!response.ok) {
      return apiError(data.error ?? "Upload failed.", response.status);
    }

    return apiSuccess(data, response.status);
  } catch (error) {
    return handleApiError(error);
  }
}
