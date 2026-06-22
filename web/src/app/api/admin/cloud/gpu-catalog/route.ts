import { backendFetch } from "@/lib/api/backend-proxy";
import { NextRequest, NextResponse } from "next/server";

export async function GET(request: NextRequest) {
  try {
    const provider = request.nextUrl.searchParams.get("provider");
    const path = provider
      ? `/admin/cloud/gpu-catalog?provider=${encodeURIComponent(provider)}`
      : "/admin/cloud/gpu-catalog";
    const data = await backendFetch(path);
    return NextResponse.json(data);
  } catch (error) {
    return NextResponse.json(
      { success: false, error: error instanceof Error ? error.message : "Failed." },
      { status: 500 },
    );
  }
}
