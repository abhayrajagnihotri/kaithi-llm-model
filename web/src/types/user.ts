export type UserRole = "admin" | "user";

export interface StoredUser {
  id: string;
  name: string;
  email: string;
  password: string;
  role: UserRole;
}

export interface SessionUser {
  id: string;
  name: string;
  email: string;
  role: UserRole;
}

export interface AuthResult {
  success: boolean;
  error?: string;
  redirectTo?: string;
  user?: SessionUser;
}
