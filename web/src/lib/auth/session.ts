import { SignJWT, jwtVerify } from "jose";
import { cookies } from "next/headers";
import type { NextResponse } from "next/server";

import type { SessionUser } from "@/types/user";

export const SESSION_COOKIE_NAME = "kaithi_session";
const SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 7;

function getAuthSecret(): Uint8Array {
  const secret = process.env.AUTH_SECRET;

  if (!secret) {
    throw new Error("AUTH_SECRET environment variable is not set.");
  }

  return new TextEncoder().encode(secret);
}

/** Resolve cookie flags for VPS/http vs HTTPS production deployments. */
export function getSessionCookieOptions(): {
  httpOnly: boolean;
  secure: boolean;
  sameSite: "lax" | "none" | "strict";
  path: string;
  maxAge: number;
} {
  const appUrl = (
    process.env.NEXT_PUBLIC_APP_URL ??
    process.env.APP_URL ??
    ""
  ).trim();

  const cookieSecureEnv = process.env.COOKIE_SECURE?.trim().toLowerCase();
  let secure: boolean;

  if (cookieSecureEnv === "true") {
    secure = true;
  } else if (cookieSecureEnv === "false") {
    secure = false;
  } else {
    // Default: Secure only when the public app URL uses HTTPS.
    // NODE_ENV=production on an HTTP VPS must NOT force Secure cookies.
    secure = appUrl.startsWith("https://");
  }

  const sameSiteEnv = process.env.COOKIE_SAMESITE?.trim().toLowerCase();
  let sameSite: "lax" | "none" | "strict" = "lax";

  if (sameSiteEnv === "none" && secure) {
    sameSite = "none";
  } else if (sameSiteEnv === "strict") {
    sameSite = "strict";
  }

  return {
    httpOnly: true,
    secure,
    sameSite,
    path: "/",
    maxAge: SESSION_MAX_AGE_SECONDS,
  };
}

export async function createSessionToken(user: SessionUser): Promise<string> {
  return new SignJWT({
    sub: user.id,
    name: user.name,
    email: user.email,
    role: user.role,
  })
    .setProtectedHeader({ alg: "HS256" })
    .setIssuedAt()
    .setExpirationTime(`${SESSION_MAX_AGE_SECONDS}s`)
    .sign(getAuthSecret());
}

export async function verifySessionToken(
  token: string,
): Promise<SessionUser | null> {
  try {
    const { payload } = await jwtVerify(token, getAuthSecret());
    const id = payload.sub;
    const name = payload.name;
    const email = payload.email;
    const role = payload.role;

    if (
      typeof id !== "string" ||
      typeof name !== "string" ||
      typeof email !== "string" ||
      (role !== "admin" && role !== "user")
    ) {
      return null;
    }

    return { id, name, email, role };
  } catch {
    return null;
  }
}

/** Attach session cookie directly to a route handler response (reliable on VPS). */
export async function applySessionCookieToResponse(
  response: NextResponse,
  user: SessionUser,
): Promise<NextResponse> {
  const token = await createSessionToken(user);
  const options = getSessionCookieOptions();
  response.cookies.set(SESSION_COOKIE_NAME, token, options);

  console.info("[auth] Set kaithi_session cookie", {
    secure: options.secure,
    sameSite: options.sameSite,
    userId: user.id,
  });

  return response;
}

export function clearSessionCookieFromResponse(
  response: NextResponse,
): NextResponse {
  const options = getSessionCookieOptions();
  response.cookies.set(SESSION_COOKIE_NAME, "", {
    ...options,
    maxAge: 0,
  });
  return response;
}

export async function setSessionCookie(user: SessionUser): Promise<void> {
  const token = await createSessionToken(user);
  const cookieStore = await cookies();
  cookieStore.set(SESSION_COOKIE_NAME, token, getSessionCookieOptions());
}

export async function clearSessionCookie(): Promise<void> {
  const cookieStore = await cookies();
  cookieStore.set(SESSION_COOKIE_NAME, "", {
    ...getSessionCookieOptions(),
    maxAge: 0,
  });
}

export async function getSessionUser(): Promise<SessionUser | null> {
  const cookieStore = await cookies();
  const token = cookieStore.get(SESSION_COOKIE_NAME)?.value;

  if (!token) {
    return null;
  }

  return verifySessionToken(token);
}
