import { apiError, apiSuccess, handleApiError } from "@/lib/api/errors";
import { prisma } from "@/lib/prisma";

export async function GET() {
  try {
    const users = await prisma.user.findMany({
      select: {
        id: true,
        name: true,
        email: true,
        role: true,
        createdAt: true,
      },
      orderBy: { createdAt: "desc" },
    });

    return apiSuccess({
      success: true,
      users,
    });
  } catch (error) {
    console.error("Database connection test failed:", error);
    return handleApiError(error);
  }
}
