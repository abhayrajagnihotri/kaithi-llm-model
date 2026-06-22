import { NextRequest } from "next/server";
import { Prisma } from "@prisma/client";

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
    if (error instanceof Prisma.PrismaClientKnownRequestError) {
      if (error.code === "P2021") {
        console.error("[auth/signup] Missing database table:", error.meta);
        return apiError(
          "Database is not ready yet. Wait a minute and try again, or contact support.",
          503,
        );
      }
    }
    if (error instanceof Prisma.PrismaClientInitializationError) {
      console.error("[auth/signup] Database connection failed:", error.message);
      return apiError(
        "Database connection failed. Please try again shortly.",
        503,
      );
    }
    if (error instanceof Error && error.message.includes("DATABASE_URL")) {
      console.error("[auth/signup] Missing DATABASE_URL:", error.message);
      return apiError("Server configuration error. Contact support.", 503);
    }
    if (error instanceof Error && error.message.includes("AUTH_SECRET")) {
      console.error("[auth/signup] Missing AUTH_SECRET:", error.message);
      return apiError("Server configuration error. Contact support.", 503);
    }
    return handleApiError(error);
  }
}
