import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { signupSchema } from "@/lib/validations/dataset.schema";
import { signupUser } from "@/services/auth.service";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const parsed = signupSchema.safeParse(body);

    if (!parsed.success) {
      return apiError(parsed.error.issues[0]?.message ?? "Invalid request");
    }

    const result = await signupUser(
      parsed.data.name,
      parsed.data.email,
      parsed.data.password,
    );

    if (!result.success) {
      return apiError(result.error ?? "Signup failed.", 409);
    }

    return apiSuccess({ redirectTo: result.redirectTo }, 201);
  } catch (error) {
    return handleApiError(error);
  }
}
