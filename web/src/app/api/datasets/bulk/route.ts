import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { bulkDatasetSchema } from "@/lib/validations/dataset.schema";
import { bulkDatasetAction } from "@/services/dataset.service";

export async function PATCH(request: NextRequest) {
  try {
    await requireAdmin();

    const body = await request.json();
    const parsed = bulkDatasetSchema.safeParse(body);

    if (!parsed.success) {
      return apiError(parsed.error.issues[0]?.message ?? "Invalid bulk request.");
    }

    const count = await bulkDatasetAction(parsed.data.ids, parsed.data.action);

    return apiSuccess({ count });
  } catch (error) {
    return handleApiError(error);
  }
}
