import { NextRequest } from "next/server";
import { z } from "zod";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { updateAdminUserRole } from "@/services/admin-user.service";

const updateRoleSchema = z.object({
  role: z.enum(["admin", "user"]),
});

export async function PATCH(
  request: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  try {
    const admin = await requireAdmin();
    const { id } = await context.params;
    const body = await request.json();
    const parsed = updateRoleSchema.safeParse(body);

    if (!parsed.success) {
      return apiError(parsed.error.issues[0]?.message ?? "Invalid request.");
    }

    const user = await updateAdminUserRole(admin, id, parsed.data.role);
    return apiSuccess({ user });
  } catch (error) {
    return handleApiError(error);
  }
}
