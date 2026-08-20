import bcrypt from "bcryptjs";
import type { Role, User } from "@prisma/client";

import {
  createUser as createUserRecord,
  findUserByEmail,
} from "@/repositories/user.repository";

export async function createUser(data: {
  name: string;
  email: string;
  password: string;
  role?: Role;
}): Promise<User> {
  const hashedPassword = await bcrypt.hash(data.password, 10);

  return createUserRecord({
    name: data.name.trim(),
    email: data.email.trim(),
    password: hashedPassword,
    role: data.role ?? "user",
  });
}

export async function getUserByEmail(email: string): Promise<User | null> {
  return findUserByEmail(email);
}

export async function verifyUser(
  email: string,
  password: string,
): Promise<User | null> {
  const user = await getUserByEmail(email);

  if (!user) {
    return null;
  }

  const valid = await bcrypt.compare(password, user.password);

  return valid ? user : null;
}
