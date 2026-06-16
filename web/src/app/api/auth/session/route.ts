import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { SESSION_COOKIE_NAME } from "@/lib/auth/session";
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

    const user = await getCurrentUser();

    if (!user) {
      return apiError("Not authenticated.", 401);
    }

    console.info("[auth/session] Authenticated", { userId: user.id });

    return apiSuccess({ user });
  } catch (error) {
    return handleApiError(error);
  }
}
