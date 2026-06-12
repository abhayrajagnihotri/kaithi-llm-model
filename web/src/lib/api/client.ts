import type {
  BulkDatasetAction,
  DatasetEntry,
  DatasetStats,
  UpdateDatasetInput,
} from "@/types/dataset";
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
  });
}

export async function fetchUserDatasets(): Promise<DatasetEntry[]> {
  const response = await fetch("/api/datasets/user", {
    credentials: "include",
  });

  const data = await parseJson<{ datasets: DatasetEntry[] }>(response);
  return data.datasets;
}

export async function fetchAllDatasets(): Promise<DatasetEntry[]> {
  const response = await fetch("/api/datasets?scope=all", {
    credentials: "include",
  });

  const data = await parseJson<{ datasets: DatasetEntry[] }>(response);
  return data.datasets;
}

export async function fetchDatasets(scope: "mine" | "all"): Promise<DatasetEntry[]> {
  return scope === "mine" ? fetchUserDatasets() : fetchAllDatasets();
}

export async function fetchDatasetStats(scope?: "mine"): Promise<DatasetStats> {
  const query = scope ? "?scope=mine" : "";
  const response = await fetch(`/api/datasets/stats${query}`, {
    credentials: "include",
  });

  const data = await parseJson<{ stats: DatasetStats }>(response);
  return data.stats;
}

export async function createDatasetApi(formData: FormData): Promise<DatasetEntry> {
  const response = await fetch("/api/datasets", {
    method: "POST",
    credentials: "include",
    body: formData,
  });

  const data = await parseJson<{ dataset: DatasetEntry }>(response);
  return data.dataset;
}

export async function updateDatasetApi(
  id: string,
  updates: UpdateDatasetInput,
): Promise<DatasetEntry> {
  const response = await fetch(`/api/datasets/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(updates),
  });

  const data = await parseJson<{ dataset: DatasetEntry }>(response);
  return data.dataset;
}

export async function approveDatasetApi(id: string): Promise<DatasetEntry> {
  const response = await fetch(`/api/admin/datasets/${id}/approve`, {
    method: "PATCH",
    credentials: "include",
  });

  const data = await parseJson<{ dataset: DatasetEntry }>(response);
  return data.dataset;
}

export async function rejectDatasetApi(id: string): Promise<DatasetEntry> {
  const response = await fetch(`/api/admin/datasets/${id}/reject`, {
    method: "PATCH",
    credentials: "include",
  });

  const data = await parseJson<{ dataset: DatasetEntry }>(response);
  return data.dataset;
}

export async function deleteDatasetApi(id: string): Promise<void> {
  const response = await fetch(`/api/admin/datasets/${id}`, {
    method: "DELETE",
    credentials: "include",
  });

  await parseJson<{ success: boolean }>(response);
}

export async function bulkDatasetActionApi(
  payload: BulkDatasetAction,
): Promise<number> {
  const response = await fetch("/api/datasets/bulk", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify(payload),
  });

  const data = await parseJson<{ count: number }>(response);
  return data.count;
}

export async function fetchUserCount(): Promise<number> {
  const response = await fetch("/api/users/count", { credentials: "include" });
  const data = await parseJson<{ count: number }>(response);
  return data.count;
}
