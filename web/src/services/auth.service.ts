import {
  clearSessionCookie,
  getSessionUser,
  setSessionCookie,
} from "@/lib/auth/session";
import { getDashboardPathForRole } from "@/lib/auth/constants";
import { findUserById } from "@/repositories/user.repository";
import { createUser, getUserByEmail, verifyUser } from "@/services/user.service";
import type { AuthResult, SessionUser } from "@/types/user";

function toSessionUser(user: {
  id: string;
  name: string;
  email: string;
  role: "user" | "admin";
}): SessionUser {
  return {
    id: user.id,
    name: user.name,
    email: user.email,
    role: user.role,
  };
}

export async function signupUser(
  name: string,
  email: string,
  password: string,
): Promise<AuthResult> {
  const existing = await getUserByEmail(email);

  if (existing) {
    return { success: false, error: "An account with this email already exists." };
  }

  const user = await createUser({ name, email, password, role: "user" });
  const sessionUser = toSessionUser(user);
  await setSessionCookie(sessionUser);

  return {
    success: true,
    redirectTo: getDashboardPathForRole(user.role),
  };
}

export async function loginUser(
  email: string,
  password: string,
): Promise<AuthResult> {
  const user = await verifyUser(email, password);

  if (!user) {
    return { success: false, error: "Invalid email or password." };
  }

  const sessionUser = toSessionUser(user);
  await setSessionCookie(sessionUser);

  return {
    success: true,
    redirectTo: getDashboardPathForRole(user.role),
  };
}

export async function logoutUser(): Promise<void> {
  await clearSessionCookie();
}

export async function getCurrentUser(): Promise<SessionUser | null> {
  const session = await getSessionUser();

  if (!session) {
    return null;
  }

  const user = await findUserById(session.id);

  if (!user) {
    await clearSessionCookie();
    return null;
  }

  return toSessionUser(user);
}
