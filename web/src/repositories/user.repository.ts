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

const publicUserSelect = {
  id: true,
  name: true,
  email: true,
  role: true,
  createdAt: true,
} as const;

export type PublicUserRecord = {
  id: string;
  name: string;
  email: string;
  role: Role;
  createdAt: Date;
};

export async function findAllUsers(): Promise<PublicUserRecord[]> {
  return prisma.user.findMany({
    select: publicUserSelect,
    orderBy: { createdAt: "desc" },
  });
}

export async function findPublicUserById(id: string): Promise<PublicUserRecord | null> {
  return prisma.user.findUnique({
    where: { id },
    select: publicUserSelect,
  });
}

export async function updateUserRole(
  id: string,
  role: Role,
): Promise<PublicUserRecord> {
  return prisma.user.update({
    where: { id },
    data: { role },
    select: publicUserSelect,
  });
}

export async function findUsersByIds(ids: string[]): Promise<User[]> {
  if (ids.length === 0) {
    return [];
  }

  return prisma.user.findMany({
    where: { id: { in: ids } },
  });
}
