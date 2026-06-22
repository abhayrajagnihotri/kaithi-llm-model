import { backendFetch } from "@/lib/api/backend-proxy";
import { NextResponse } from "next/server";

export async function GET() {
  try {
    const data = await backendFetch("/admin/cloud/providers");
    return NextResponse.json(data);
  } catch (error) {
    return NextResponse.json(
      { success: false, error: error instanceof Error ? error.message : "Failed." },
      { status: 500 },
    );
  }
}
