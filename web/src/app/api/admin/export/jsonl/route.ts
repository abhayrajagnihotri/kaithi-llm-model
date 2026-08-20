import { NextResponse } from "next/server";

import { handleApiError } from "@/lib/api/errors";
import { requireAdmin } from "@/lib/auth/require-auth";
import { generateJSONL } from "@/services/export.service";

export async function GET() {
  try {
    await requireAdmin();

    const { content, filename, contentType } = await generateJSONL();

    return new NextResponse(content, {
      status: 200,
      headers: {
        "Content-Type": contentType,
        "Content-Disposition": `attachment; filename="${filename}"`,
        "Cache-Control": "no-store",
      },
    });
  } catch (error) {
    return handleApiError(error);
  }
}
