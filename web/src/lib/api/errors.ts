import { NextResponse } from "next/server";

import { mapDatabaseError } from "@/lib/api/db-errors";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

export function apiError(message: string, status = 400) {
  return NextResponse.json({ error: message }, { status });
}

export function apiSuccess<T>(data: T, status = 200) {
  return NextResponse.json(data, {
    status,
    headers: { "Cache-Control": "no-store, private" },
  });
}

export function handleApiError(error: unknown) {
  if (error instanceof ApiError) {
    return apiError(error.message, error.status);
  }

  const dbError = mapDatabaseError(error);
  if (dbError) {
    return dbError;
  }

  console.error(error);
  return apiError("Internal server error.", 500);
}
