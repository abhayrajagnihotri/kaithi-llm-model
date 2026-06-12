import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin, requireAuth } from "@/lib/auth/require-auth";
import { updateDatasetSchema } from "@/lib/validations/dataset.schema";
import {
  deleteDataset,
  getDatasetById,
  updateDatasetStatus,
  updateDatasetTranslation,
} from "@/services/dataset.service";

interface RouteContext {
  params: Promise<{ id: string }>;
}

export async function GET(_request: NextRequest, context: RouteContext) {
  try {
    const user = await requireAuth();
    const { id } = await context.params;
    const dataset = await getDatasetById(id);

    if (!dataset) {
      return apiError("Dataset not found.", 404);
    }

    if (user.role !== "admin" && dataset.userId !== user.id) {
      return apiError("You do not have permission to view this dataset.", 403);
    }

    return apiSuccess({ dataset });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function PATCH(request: NextRequest, context: RouteContext) {
  try {
    await requireAdmin();

    const { id } = await context.params;
    const body = await request.json();
    const parsed = updateDatasetSchema.safeParse(body);

    if (!parsed.success) {
      return apiError(parsed.error.issues[0]?.message ?? "Invalid update data.");
    }

    let dataset = null;

    if (parsed.data.hindiTranslation) {
      dataset = await updateDatasetTranslation(id, parsed.data.hindiTranslation);
    }

    if (parsed.data.status) {
      dataset = await updateDatasetStatus(id, parsed.data.status);
    }

    if (!dataset) {
      return apiError("Dataset not found.", 404);
    }

    return apiSuccess({ dataset });
  } catch (error) {
    return handleApiError(error);
  }
}

export async function DELETE(_request: NextRequest, context: RouteContext) {
  try {
    await requireAdmin();

    const { id } = await context.params;
    const deleted = await deleteDataset(id);

    if (!deleted) {
      return apiError("Dataset not found.", 404);
    }

    return apiSuccess({ success: true });
  } catch (error) {
    return handleApiError(error);
  }
}
