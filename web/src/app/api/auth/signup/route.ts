import { NextRequest } from "next/server";

import { mapDatabaseError } from "@/lib/api/db-errors";
import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import {
  applySessionCookieToResponse,
  SESSION_COOKIE_NAME,
} from "@/lib/auth/session";
import { signupSchema } from "@/lib/validations/dataset.schema";
import { signupUser } from "@/services/auth.service";

export const dynamic = "force-dynamic";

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

    const response = apiSuccess({ redirectTo: result.redirectTo }, 201);

    if (result.user) {
      await applySessionCookieToResponse(response, result.user);
    } else {
      console.warn("[auth/signup] Signup succeeded but no user returned for session");
    }

    console.info("[auth/signup] Response Set-Cookie present:", {
      hasSetCookie: response.headers.has("set-cookie"),
      cookieName: SESSION_COOKIE_NAME,
    });

    return response;
  } catch (error) {
    const dbError = mapDatabaseError(error);
    if (dbError) {
      return dbError;
    }
    return handleApiError(error);
  }
}
