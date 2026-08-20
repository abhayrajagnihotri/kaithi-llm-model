import { apiError, apiSuccess } from "@/lib/api/errors";
import { prisma } from "@/lib/prisma";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    await prisma.$queryRaw`SELECT 1`;
    return apiSuccess({ ok: true, database: "connected" });
  } catch (error) {
    const message =
      error instanceof Error ? error.message : "Database connection failed.";
    console.error("[health/db] Prisma connection failed:", message);
    return apiError(message, 503);
  }
}
