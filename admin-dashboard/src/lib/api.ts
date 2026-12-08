export const API_BASE_URL =
  (process.env.NEXT_PUBLIC_API_BASE_URL || "https://testing-cljx.onrender.com").replace(/\/+$/, "");

const TOKEN_KEY = "fk_admin_token";
const EMAIL_KEY = "fk_admin_email";

export interface AdminUser {
  id: string;
  shop_id: string;
  shop_name: string;
  name: string;
  email: string;
  phone: string | null;
  role: string;
  is_active: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface UsersSummary {
  total: number;
  active: number;
  blocked: number;
}

export interface ListUsersResponse {
  items: AdminUser[];
  summary: UsersSummary;
}

export interface CreateUserPayload {
  name: string;
  email: string;
  password: string;
  shop_name: string;
  phone?: string;
}

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getAdminToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function getAdminEmail(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(EMAIL_KEY);
}

export function setAdminSession(token: string, email: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
  window.localStorage.setItem(EMAIL_KEY, email);
}

export function clearAdminSession(): void {
  window.localStorage.removeItem(TOKEN_KEY);
  window.localStorage.removeItem(EMAIL_KEY);
}

async function request<T>(path: string, init: RequestInit = {}, auth = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) {
    const token = getAdminToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
    });
  } catch {
    throw new ApiError(
      `Unable to reach API at ${API_BASE_URL}. Check CORS or server status.`,
      0
    );
  }

  const json = await res.json().catch(() => null);

  if (!res.ok) {
    const msg =
      json?.error?.message ||
      json?.detail ||
      (res.status === 404
        ? "Admin endpoints not found on the hosted API yet. Deploy the updated backend."
        : `Request failed (${res.status})`);
    throw new ApiError(msg, res.status, json?.error?.code);
  }

  return (json?.data ?? json) as T;
}

export async function adminLogin(
  email: string,
  password: string
): Promise<{ access_token: string; email: string }> {
  return request<{ access_token: string; email: string }>(
    "/api/v1/admin/login",
    {
      method: "POST",
      body: JSON.stringify({ email, password }),
    },
    false
  );
}

export async function listUsers(params?: {
  search?: string;
  status?: "all" | "active" | "blocked";
}): Promise<ListUsersResponse> {
  const qs = new URLSearchParams();
  if (params?.search?.trim()) qs.set("search", params.search.trim());
  if (params?.status && params.status !== "all") qs.set("status", params.status);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request<ListUsersResponse>(`/api/v1/admin/users${suffix}`);
}

export async function createUser(payload: CreateUserPayload): Promise<AdminUser> {
  return request<AdminUser>("/api/v1/admin/users", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateUserStatus(
  userId: string,
  isActive: boolean
): Promise<AdminUser> {
  return request<AdminUser>(`/api/v1/admin/users/${userId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ is_active: isActive }),
  });
}

export async function resetUserPassword(
  userId: string,
  newPassword: string
): Promise<{ reset: boolean; user_id: string }> {
  return request<{ reset: boolean; user_id: string }>(
    `/api/v1/admin/users/${userId}/reset-password`,
    {
      method: "POST",
      body: JSON.stringify({ new_password: newPassword }),
    }
  );
}
