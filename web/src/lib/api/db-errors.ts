import { Prisma } from "@prisma/client";

import { apiError } from "@/lib/api/errors";

function collectErrorMessages(error: unknown): string {
  const parts: string[] = [];
  let current: unknown = error;

  for (let depth = 0; depth < 6 && current; depth += 1) {
    if (current instanceof Error) {
      parts.push(current.message);
      current = (current as Error & { cause?: unknown }).cause;
      continue;
    }
    if (typeof current === "string") {
      parts.push(current);
      break;
    }
    break;
  }

  return parts.join(" ");
}

export function isDatabaseAuthError(error: unknown): boolean {
  const message = collectErrorMessages(error);
  return /password authentication failed/i.test(message) || /28P01/.test(message);
}

export function mapDatabaseError(error: unknown) {
  if (error instanceof Prisma.PrismaClientKnownRequestError && error.code === "P2021") {
    console.error("[db] Missing database table:", error.meta);
    return apiError(
      "Database is not ready yet. Wait a minute and try again, or contact support.",
      503,
    );
  }

  if (error instanceof Prisma.PrismaClientInitializationError) {
    console.error("[db] Database connection failed:", error.message);
    return apiError("Database connection failed. Please try again shortly.", 503);
  }

  if (isDatabaseAuthError(error)) {
    console.error("[db] PostgreSQL auth failed:", collectErrorMessages(error));
    return apiError(
      "Database authentication failed. Run ./scripts/update-vps.sh on the server.",
      503,
    );
  }

  if (error instanceof Error && error.message.includes("DATABASE_URL")) {
    console.error("[db] Missing DATABASE_URL:", error.message);
    return apiError("Server configuration error. Contact support.", 503);
  }

  if (
    error instanceof Error &&
    (error.message.includes("AUTH_SECRET") ||
      error.message.includes("environment variable is not set"))
  ) {
    console.error("[db] Missing AUTH_SECRET:", error.message);
    return apiError("Server configuration error. Contact support.", 503);
  }

  return null;
}
