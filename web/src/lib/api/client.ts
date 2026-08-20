import type { AuthResult, SessionUser } from "@/types/user";

async function parseJson<T>(response: Response): Promise<T> {
  const data = (await response.json()) as T & { error?: string };

  if (!response.ok) {
    throw new Error(data.error ?? "Request failed.");
  }

  return data;
}

export async function fetchSessionUser(): Promise<SessionUser | null> {
  const response = await fetch("/api/auth/session", {
    credentials: "include",
    cache: "no-store",
  });

  if (!response.ok) {
    return null;
  }

  const data = await parseJson<{ user: SessionUser }>(response);
  return data.user;
}

export async function loginApi(
  email: string,
  password: string,
): Promise<AuthResult & { redirectTo?: string }> {
  const response = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    cache: "no-store",
    body: JSON.stringify({ email, password }),
  });

  const data = (await response.json()) as AuthResult & {
    redirectTo?: string;
    error?: string;
  };

  if (!response.ok) {
    return { success: false, error: data.error ?? "Login failed." };
  }

  return { success: true, redirectTo: data.redirectTo };
}

export async function signupApi(
  name: string,
  email: string,
  password: string,
): Promise<AuthResult & { redirectTo?: string }> {
  const response = await fetch("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    cache: "no-store",
    body: JSON.stringify({ name, email, password }),
  });

  const data = (await response.json()) as AuthResult & {
    redirectTo?: string;
    error?: string;
  };

  if (!response.ok) {
    return { success: false, error: data.error ?? "Signup failed." };
  }

  return { success: true, redirectTo: data.redirectTo };
}

export async function logoutApi(): Promise<void> {
  await fetch("/api/auth/logout", {
    method: "POST",
    credentials: "include",
    cache: "no-store",
  });
}

export async function fetchUserCount(): Promise<number> {
  const response = await fetch("/api/users/count", { credentials: "include" });
  const data = await parseJson<{ count: number }>(response);
  return data.count;
}
