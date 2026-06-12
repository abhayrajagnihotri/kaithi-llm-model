import type { Role, User } from "@prisma/client";

import { prisma } from "@/lib/prisma";

export type UserRecord = User;

export async function findUserByEmail(email: string): Promise<User | null> {
  return prisma.user.findUnique({
    where: { email: email.toLowerCase() },
  });
}

export async function findUserById(id: string): Promise<User | null> {
  return prisma.user.findUnique({ where: { id } });
}

export async function createUser(data: {
  name: string;
  email: string;
  password: string;
  role?: Role;
}): Promise<User> {
  return prisma.user.create({
    data: {
      name: data.name,
      email: data.email.toLowerCase(),
      password: data.password,
      role: data.role ?? "user",
    },
  });
}

export async function countUsers(): Promise<number> {
  return prisma.user.count();
}

export async function findUsersByIds(ids: string[]): Promise<User[]> {
  if (ids.length === 0) {
    return [];
  }

  return prisma.user.findMany({
    where: { id: { in: ids } },
  });
}
