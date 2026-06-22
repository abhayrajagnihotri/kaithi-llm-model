import { backendFetch } from "@/lib/api/backend-proxy";
import { NextRequest, NextResponse } from "next/server";

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const data = await backendFetch("/admin/cloud/providers/credentials", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return NextResponse.json(data);
  } catch (error) {
    return NextResponse.json(
      { success: false, error: error instanceof Error ? error.message : "Failed." },
      { status: 500 },
    );
  }
}
