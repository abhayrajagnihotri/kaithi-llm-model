import { apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { getExportStatistics } from "@/services/export.service";

export async function GET() {
  try {
    await requireAdmin();
    const stats = await getExportStatistics();

    return apiSuccess({ stats });
  } catch (error) {
    return handleApiError(error);
  }
}
