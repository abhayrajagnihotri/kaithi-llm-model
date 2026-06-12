import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { loginSchema } from "@/lib/validations/dataset.schema";
import { loginUser } from "@/services/auth.service";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const parsed = loginSchema.safeParse(body);

    if (!parsed.success) {
      return apiError(parsed.error.issues[0]?.message ?? "Invalid request");
    }

    const result = await loginUser(parsed.data.email, parsed.data.password);

    if (!result.success) {
      return apiError(result.error ?? "Login failed.", 401);
    }

    return apiSuccess({ redirectTo: result.redirectTo });
  } catch (error) {
    return handleApiError(error);
  }
}
