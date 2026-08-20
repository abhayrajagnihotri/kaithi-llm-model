import { cookies } from "next/headers";

const FALLBACK_BACKEND_URL = "http://localhost:8000";

/** Server-side FastAPI base URL (not exposed to browser). */
export function getBackendBaseUrl(): string {
  return (
    process.env.AI_API_URL ??
    process.env.NEXT_PUBLIC_AI_API_URL ??
    FALLBACK_BACKEND_URL
  ).replace(/\/+$/, "");
}

/** Forward authenticated requests to the FastAPI backend using the session cookie. */
export async function backendFetch(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  const cookieStore = await cookies();
  const token = cookieStore.get("kaithi_session")?.value;
  const headers = new Headers(init.headers);

  if (token) {
    headers.set("Cookie", `kaithi_session=${token}`);
  }

  return fetch(`${getBackendBaseUrl()}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
}

/** Parse a backend response body — never pass a raw `Response` to `NextResponse.json`. */
export async function backendFetchJson(
  path: string,
  init: RequestInit = {},
): Promise<{ response: Response; data: Record<string, unknown> | null }> {
  const response = await backendFetch(path, init);
  const data = (await response.json().catch(() => null)) as Record<string, unknown> | null;
  return { response, data };
}
