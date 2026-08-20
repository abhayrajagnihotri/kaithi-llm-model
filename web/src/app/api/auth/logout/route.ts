import { NextRequest } from "next/server";

import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import {
  clearSessionCookieFromResponse,
  SESSION_COOKIE_NAME,
} from "@/lib/auth/session";
import { logoutUser } from "@/services/auth.service";

export const dynamic = "force-dynamic";

export async function POST() {
  try {
    await logoutUser();
    const response = apiSuccess({ success: true });
    clearSessionCookieFromResponse(response);

    console.info("[auth/logout] Cleared session cookie", {
      cookieName: SESSION_COOKIE_NAME,
    });

    return response;
  } catch (error) {
    return handleApiError(error);
  }
}
