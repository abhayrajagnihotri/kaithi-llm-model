import { NextRequest } from "next/server";

import { mapDatabaseError } from "@/lib/api/db-errors";
import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import {
  applySessionCookieToResponse,
  SESSION_COOKIE_NAME,
} from "@/lib/auth/session";
import { loginSchema } from "@/lib/validations/dataset.schema";
import { loginUser } from "@/services/auth.service";

export const dynamic = "force-dynamic";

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

    const response = apiSuccess({ redirectTo: result.redirectTo });

    if (result.user) {
      await applySessionCookieToResponse(response, result.user);
    } else {
      console.warn("[auth/login] Login succeeded but no user returned for session");
    }

    console.info("[auth/login] Response Set-Cookie present:", {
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
