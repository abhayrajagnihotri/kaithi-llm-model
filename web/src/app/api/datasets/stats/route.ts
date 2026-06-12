import { NextRequest } from "next/server";

import { apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAuth } from "@/lib/auth/require-auth";
import { getDatasetStatistics } from "@/services/dataset.service";

export async function GET(request: NextRequest) {
  try {
    const user = await requireAuth();
    const scope = request.nextUrl.searchParams.get("scope");
    const stats = await getDatasetStatistics(scope === "mine" ? user.id : undefined);

    return apiSuccess({ stats });
  } catch (error) {
    return handleApiError(error);
  }
}
