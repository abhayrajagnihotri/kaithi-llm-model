import { PrismaPg } from "@prisma/adapter-pg";
import { PrismaClient } from "@prisma/client";
import { Pool, type PoolConfig } from "pg";

const globalForPrisma = globalThis as unknown as {
  prisma: PrismaClient | undefined;
  pgPool: Pool | undefined;
};

function pgPoolConfig(connectionString: string): PoolConfig {
  const useSsl =
    connectionString.includes("aivencloud.com") ||
    connectionString.includes("aiven.io") ||
    /sslmode=require/i.test(connectionString);

  if (!useSsl) {
    return { connectionString, max: 10 };
  }

  // pg v8+ treats sslmode=require as verify-full; strip it and use explicit SSL opts.
  const cleaned = connectionString
    .replace(/([?&])sslmode=[^&]*/gi, "$1")
    .replace(/\?&/, "?")
    .replace(/[?&]$/, "");

  return {
    connectionString: cleaned,
    max: 10,
    ssl: { rejectUnauthorized: false },
  };
}

function createPrismaClient(): PrismaClient {
  const connectionString = process.env.DATABASE_URL?.trim();

  if (!connectionString) {
    throw new Error("DATABASE_URL environment variable is not set.");
  }

  const pool =
    globalForPrisma.pgPool ?? new Pool(pgPoolConfig(connectionString));

  if (process.env.NODE_ENV !== "production") {
    globalForPrisma.pgPool = pool;
  }

  const adapter = new PrismaPg(pool);

  return new PrismaClient({
    adapter,
    log: process.env.NODE_ENV === "development" ? ["error", "warn"] : ["error"],
  });
}

export const prisma = globalForPrisma.prisma ?? createPrismaClient();

if (process.env.NODE_ENV !== "production") {
  globalForPrisma.prisma = prisma;
}
