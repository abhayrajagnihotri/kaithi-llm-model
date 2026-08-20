import { NextRequest } from "next/server";

import { mapDatabaseError } from "@/lib/api/db-errors";
import { apiSuccess, handleApiError } from "@/lib/api/errors";
import {
  clearSessionCookieFromResponse,
  SESSION_COOKIE_NAME,
} from "@/lib/auth/session";
import { getCurrentUser } from "@/services/auth.service";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  try {
    const cookieHeader = request.headers.get("cookie") ?? "";
    const hasSessionCookie = cookieHeader.includes(SESSION_COOKIE_NAME);

    console.info("[auth/session] Incoming request", {
      origin: request.headers.get("origin"),
      hasSessionCookie,
      forwardedProto: request.headers.get("x-forwarded-proto"),
    });

    const { user, staleSession } = await getCurrentUser();

    if (!user) {
      const response = apiSuccess({ user: null });
      if (staleSession) {
        clearSessionCookieFromResponse(response);
      }
      return response;
    }

    console.info("[auth/session] Authenticated", { userId: user.id });

    return apiSuccess({ user });
  } catch (error) {
    const dbError = mapDatabaseError(error);
    if (dbError) {
      return dbError;
    }
    return handleApiError(error);
  }
}
