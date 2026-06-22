import { backendFetch } from "@/lib/api/backend-proxy";
import { NextRequest, NextResponse } from "next/server";

export async function GET(request: NextRequest) {
  try {
    const catalogId = request.nextUrl.searchParams.get("catalog_id");
    const epochs = request.nextUrl.searchParams.get("epochs") ?? "3";
    if (!catalogId) {
      return NextResponse.json({ success: false, error: "catalog_id required" }, { status: 400 });
    }
    const data = await backendFetch(
      `/admin/cloud/estimate-cost?catalog_id=${encodeURIComponent(catalogId)}&epochs=${epochs}`,
    );
    return NextResponse.json(data);
  } catch (error) {
    return NextResponse.json(
      { success: false, error: error instanceof Error ? error.message : "Failed." },
      { status: 500 },
    );
  }
}
